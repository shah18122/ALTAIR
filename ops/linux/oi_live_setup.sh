#!/usr/bin/env bash
# ops/linux/oi_live_setup.sh -- run ops/linux/oi_live.py every weekday 09:14-15:31 IST as a
# systemd USER timer (no sudo: user linger is already on for the claude-rc service).
#
#   bash ops/linux/oi_live_setup.sh     # install, enable the timer, start now if the market is open
#
# The service reads the recorder's tape (altair_store decode into /dev/shm, nice 19) and writes
# data/live/oi_monitor/live.json for the desktop's OI live tab: today's trade ideas already at 09:14, the
# rest from 09:15. Outside the recorder's symbols it asks FYERS: minute history for a trade idea's strike
# (altair_fyers_history, one request a minute per strike) and the option chain for the other strikes' OI
# (altair_fyers_quotes, one an index and minute). It never touches the feed and orders nothing.
# Undo:  systemctl --user disable --now altair-oi-live.timer altair-oi-live.service
#        rm ~/.config/systemd/user/altair-oi-live.{service,timer}
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$(command -v python3)"
UNITS="$HOME/.config/systemd/user"
mkdir -p "$UNITS"
cat > "$UNITS/altair-oi-live.service" <<UNIT
[Unit]
Description=ALTAIR: OI monitor live, every minute in market hours
[Service]
Type=simple
WorkingDirectory=$ROOT
Environment=PYTHONUNBUFFERED=1
ExecStart=$PY $ROOT/ops/linux/oi_live.py --go
Nice=10
RuntimeMaxSec=7h
UNIT
cat > "$UNITS/altair-oi-live.timer" <<UNIT
[Unit]
Description=ALTAIR: OI monitor live from the open
[Timer]
OnCalendar=Mon..Fri 09:14 Asia/Kolkata
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now altair-oi-live.timer
now=$((10#$(TZ=Asia/Kolkata date +%H%M)))
dow=$(TZ=Asia/Kolkata date +%u)
if [ "$dow" -le 5 ] && [ "$now" -ge 914 ] && [ "$now" -lt 1531 ]; then
    systemctl --user start altair-oi-live.service
fi
systemctl --user --no-pager list-timers altair-oi-live.timer | head -3
