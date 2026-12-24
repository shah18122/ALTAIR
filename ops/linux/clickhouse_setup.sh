#!/usr/bin/env bash
# ops/linux/clickhouse_setup.sh -- install ClickHouse for ALTAIR's market data (or take it off).
#
# ClickHouse holds a COPY of the data for fast SQL (ops/linux/tsdb.py loads it).
# The files (tapes, data/store, altair-data, S3) stay the source and the backup;
# the recorder, feed and engine never talk to it. Refuses 09:00-15:35 IST on weekdays.
#
#   sudo ops/linux/clickhouse_setup.sh            # dry run
#   sudo ops/linux/clickhouse_setup.sh --go       # install, configure, start, first load (history + last 30 days)
#   sudo ops/linux/clickhouse_setup.sh --undo --go  # stop and disable it; the data in /var/lib/clickhouse is kept
#
# What it sets: the official ClickHouse apt repository (packages.clickhouse.com,
# signed key in /usr/share/keyrings), clickhouse-server + clickhouse-client,
# /etc/clickhouse-server/config.d/altair.xml (localhost only, 25 % of RAM, two
# merge threads, no profiling logs), and a systemd drop-in that nices it (10),
# lowers its CPU and I/O weight, and caps its memory at 4 G. In market hours
# ops/linux/cpuset.sh keeps it (system.slice) on the housekeeping cores 0,4.
# And /etc/default/clickhouse: its updates ask no password.
set -euo pipefail
go=0; undo=0; user="${SUDO_USER:-ubuntu}"
for a in "$@"; do case "$a" in --go) go=1 ;; --undo) undo=1 ;; -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;; esac; done
here="$(cd "$(dirname "$0")/.." && pwd)"; root="$(cd "$here/.." && pwd)"
dropin=/etc/systemd/system/clickhouse-server.service.d/altair.conf
conf=/etc/clickhouse-server/config.d/altair.xml
run() { if [ "$go" = 1 ]; then "$@"; else echo "would run: $*"; fi; }

[ "$go" = 0 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo" >&2; exit 2; }
h=$(TZ=Asia/Kolkata date +%H%M); dow=$(TZ=Asia/Kolkata date +%u)
if [ "$go" = 1 ] && [ "$dow" -le 5 ] && [ "$h" -ge 900 ] && [ "$h" -lt 1535 ]; then
    echo "market hours (09:00-15:35 IST): not now. Run it after 15:50." >&2; exit 2
fi

if [ "$undo" = 1 ]; then
    run systemctl disable --now clickhouse-server
    run rm -f "$conf" "$dropin"
    run systemctl daemon-reload
    echo "ClickHouse stopped. Its data stays in /var/lib/clickhouse (apt purge clickhouse-server to remove the program)."
    exit 0
fi

if ! command -v clickhouse-server >/dev/null; then
    run apt-get install -y apt-transport-https ca-certificates curl gnupg
    if [ "$go" = 1 ]; then
        curl -fsSL 'https://packages.clickhouse.com/rpm/lts/repodata/repomd.xml.key' | gpg --dearmor -o /usr/share/keyrings/clickhouse-keyring.gpg
        echo "deb [signed-by=/usr/share/keyrings/clickhouse-keyring.gpg arch=$(dpkg --print-architecture)] https://packages.clickhouse.com/deb stable main" \
            > /etc/apt/sources.list.d/clickhouse.list
        apt-get update -q
        # No password prompt: the default user listens on 127.0.0.1 only (altair.xml).
        DEBIAN_FRONTEND=noninteractive apt-get install -y clickhouse-server clickhouse-client
    else
        echo "would add the ClickHouse apt repository and install clickhouse-server clickhouse-client"
    fi
else
    echo "ClickHouse already installed: $(clickhouse-server --version 2>/dev/null | head -1)"
fi

run install -D -m 0644 "$here/clickhouse/altair.xml" "$conf"
# ch_backup.py's archives: written by clickhouse, readable by the ALTAIR user (setgid group).
run install -d -m 2770 -o clickhouse -g "${SUDO_USER:-ubuntu}" /srv/altair-chbackup
if [ "$go" = 1 ]; then
    install -d -m 0755 "$(dirname "$dropin")"
    cat > "$dropin" <<'UNIT'
# ALTAIR (ops/linux/clickhouse_setup.sh): a background guest next to the trading threads.
[Service]
Nice=10
CPUWeight=20
IOWeight=20
MemoryHigh=3G
MemoryMax=4G
UNIT
    # Every update asks for the default user's password again and hangs the Software Updater (2026-12-21,
    # three days): the package script reads this file first. The user listens on 127.0.0.1 only.
    printf 'DEBIAN_FRONTEND=noninteractive\nexport DEBIAN_FRONTEND\n' > /etc/default/clickhouse
    systemctl daemon-reload
    systemctl enable clickhouse-server
    systemctl restart clickhouse-server
    for _ in $(seq 30); do clickhouse-client -q 'SELECT 1' >/dev/null 2>&1 && break; sleep 1; done
    clickhouse-client -q 'CREATE DATABASE IF NOT EXISTS altair'
    # The daily timer (16:20 IST) comes with ops/install.sh; the first load now, as the ALTAIR user.
    sudo -u "$user" nice -n 19 ionice -c3 python3 "$root/ops/linux/tsdb.py" history --go || true
    sudo -u "$user" nice -n 19 ionice -c3 python3 "$root/ops/linux/tsdb.py" load --days 30 --go || true
    sudo -u "$user" python3 "$root/ops/linux/tsdb.py" status || true
else
    echo "would write $dropin (nice 10, low CPU/IO weight, 4 G cap), start clickhouse-server, load history + last 30 days"
fi
