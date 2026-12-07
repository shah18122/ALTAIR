#!/usr/bin/env bash
# ops/linux/claude_rc_setup.sh -- keep `claude remote-control` running on the server.
#
# Run as ubuntu (not root), once:   bash ops/linux/claude_rc_setup.sh
# It installs a systemd USER unit (~/.config/systemd/user/claude-rc.service:
# Restart=always, 10 s back-off) so Remote Control survives SSH drops and
# reboots, turns on user linger (asks for sudo once if it is off), stops a
# remote-control started from an SSH shell, and starts the unit.
# Undo:  systemctl --user disable --now claude-rc && rm ~/.config/systemd/user/claude-rc.service
set -euo pipefail
CLAUDE="$(command -v claude || true)"
[ -n "$CLAUDE" ] || { echo "claude is not on PATH"; exit 1; }
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
    sudo loginctl enable-linger "$USER"
fi
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/claude-rc.service" <<UNIT
[Unit]
Description=Claude Remote Control for ALTAIR (restarts on any drop)
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$ROOT
ExecStart=$CLAUDE remote-control
Restart=always
RestartSec=10
Environment=PATH=$(dirname "$CLAUDE"):/usr/local/bin:/usr/bin:/bin

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
pkill -f "^claude remote-control" || true
systemctl --user enable --now claude-rc.service
systemctl --user --no-pager status claude-rc.service | head -5
