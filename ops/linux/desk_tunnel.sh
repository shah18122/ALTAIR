#!/usr/bin/env bash
# ops/linux/desk_tunnel.sh -- reach the DCV desktop at a Cloudflare hostname
# (desk.thesmitshah.com) instead of the SSH -L 8443 tunnel, and bring back the
# connector for altair.thesmitshah.com/fyers/* at the same time.
#
#   sudo ops/linux/desk_tunnel.sh [hostname]
#
# What it does (idempotent, safe in market hours):
#   1. installs cloudflared from Cloudflare's apt repo if it is missing;
#   2. if no connector runs yet, asks for the tunnel token (hidden input) and
#      installs the cloudflared systemd service with it;
#   3. pins cloudflared to the housekeeping cores (0,4 on the c7i) with Nice=10,
#      so it never runs on the isolated trading cores 1-3 and 5-7;
#   4. checks DCV answers on https://localhost:8443 and, with a hostname, that
#      Cloudflare Access guards it (HTTP 302 to *.cloudflareaccess.com).
#
# cloudflared only dials OUT to Cloudflare: no inbound port opens, and SSH on
# 22/443 and DCV on 8443 stay as they are (the pem + ssh -L path still works).
# It only carries the desktop picture and the FYERS callback page: the feed,
# the recorder and the order router keep their direct path (AF_XDP / DPDK).
#
# The hostname, its origin (https://localhost:8443, No TLS Verify) and the
# Access policy (only Smit's email) live in the Cloudflare dashboard: see
# ops/desk-tunnel.md. The token is never written to git or printed.
#
# Undo the pin:   sudo rm -r /etc/systemd/system/cloudflared.service.d/10-altair-cores.conf && sudo systemctl daemon-reload && sudo systemctl restart cloudflared
# Stop it all:    sudo systemctl disable --now cloudflared

set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run it with sudo" >&2; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
host="${1:-}"
hk="$("$here/housekeeping.sh")"          # e.g. 0,4

if ! command -v cloudflared >/dev/null; then
    mkdir -p --mode=0755 /usr/share/keyrings
    curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg
    echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' \
        > /etc/apt/sources.list.d/cloudflared.list
    nice -n 19 apt-get update -qq
    nice -n 19 apt-get install -y -qq cloudflared
fi
echo "cloudflared: $(cloudflared --version 2>/dev/null | head -n1)"

if [ ! -f /etc/systemd/system/cloudflared.service ] && ! systemctl cat cloudflared >/dev/null 2>&1; then
    echo "Paste the tunnel token: Cloudflare dashboard -> Zero Trust -> Networks -> Tunnels ->"
    echo "the tunnel for altair.thesmitshah.com -> Configure -> the long string after 'service install'."
    read -rsp "Tunnel token (hidden): " token; echo
    [ -n "$token" ] || { echo "no token given" >&2; exit 2; }
    cloudflared service install "$token" >/dev/null
    unset token
fi

dropin=/etc/systemd/system/cloudflared.service.d
mkdir -p "$dropin"
cat > "$dropin/10-altair-cores.conf" <<EOF
# ops/linux/desk_tunnel.sh: keep the tunnel off the isolated trading cores.
[Service]
CPUAffinity=${hk//,/ }
AllowedCPUs=$hk
Nice=10
EOF
systemctl daemon-reload
systemctl enable cloudflared >/dev/null 2>&1 || true
systemctl restart cloudflared
sleep 4

pid="$(systemctl show -p MainPID --value cloudflared)"
if [ "${pid:-0}" != 0 ]; then
    echo "cloudflared: $(systemctl is-active cloudflared), pid $pid, cores $(taskset -cp "$pid" | awk -F': ' '{print $2}') (want $hk)"
else
    echo "cloudflared is not running: sudo journalctl -u cloudflared -n 30" >&2; exit 4
fi

dcv="$(curl -sk -o /dev/null -w '%{http_code}' https://localhost:8443/ || true)"
echo "DCV on https://localhost:8443 -> HTTP ${dcv:-none} (200 = up)"
fyers="$(curl -s -o /dev/null -w '%{http_code}' https://altair.thesmitshah.com/healthz || true)"
echo "https://altair.thesmitshah.com/healthz -> HTTP ${fyers:-none} (200 = the FYERS callback is back)"
if [ -n "$host" ]; then
    loc="$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "https://$host/" || true)"
    echo "https://$host/ -> $loc"
    case "$loc" in
        30?\ *cloudflareaccess.com*) echo "OK: Cloudflare Access guards $host. Open it in your browser." ;;
        200*) echo "WARNING: $host answers WITHOUT an Access login. Add the Access application before using it." >&2; exit 5 ;;
        *) echo "not reachable yet: check the public hostname in the tunnel (ops/desk-tunnel.md)" >&2 ;;
    esac
fi
