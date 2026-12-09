#!/usr/bin/env bash
# Open the ALTAIR desktop terminal from the DCV desktop icon.
#
# If altair_desktop is already running for this user, bring its window to the
# front instead of starting a second copy (a second copy would open a second
# feed). Otherwise start it with the same env the autostart entry uses.
#
#   ops/linux/altair_launch.sh             open or raise
#   ops/linux/altair_launch.sh --install   put the icon on ~/Desktop and in the app menu
set -u

root="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
bin="$root/build/linux/desktop/altair_desktop"
qt_root="${ALTAIR_QT_ROOT:-/opt/altair/qt/6.8.3/gcc_64}"
log="${XDG_STATE_HOME:-$HOME/.local/state}/altair/desktop-launch.log"

if [ "${1:-}" = "--install" ]; then
    apps="$HOME/.local/share/applications"
    mkdir -p "$apps" "$HOME/Desktop"
    entry="$apps/altair.desktop"
    cat > "$entry" <<EOD
[Desktop Entry]
Type=Application
Name=ALTAIR
Comment=Open ALTAIR, or bring it to the front if it is already open
Exec=$root/ops/linux/altair_launch.sh
Icon=utilities-system-monitor
Path=$root
Terminal=false
StartupNotify=false
Categories=Office;Finance;
EOD
    install -m 0755 "$entry" "$HOME/Desktop/altair.desktop"
    # The desktop-icons extension only launches trusted entries.
    gio set "$HOME/Desktop/altair.desktop" metadata::trusted true 2>/dev/null || true
    echo "installed $entry and $HOME/Desktop/altair.desktop"
    exit 0
fi

mkdir -p "$(dirname "$log")"
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/altair-launch.lock"
flock -n 9 || exit 0   # a double-click already being handled

raise() {
    # Activate any top-level window owned by the running altair_desktop.
    python3 - "$@" <<'PY' 2>>"$log"
import sys, time, gi
gi.require_version("Wnck", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Wnck, Gtk
pids = {int(p) for p in sys.argv[1:]}
scr = Wnck.Screen.get_default()
scr.force_update()
wins = [w for w in scr.get_windows() if w.get_pid() in pids]
if not wins:
    sys.exit(1)
w = max(wins, key=lambda w: w.get_geometry()[2] * w.get_geometry()[3])
ts = int(time.time())
if w.is_minimized():
    w.unminimize(ts)
w.activate(ts)
PY
}

pids=$(pgrep -u "$(id -u)" -x altair_desktop)
if [ -n "$pids" ]; then
    # shellcheck disable=SC2086
    raise $pids || echo "$(date -Is) running (pid $pids) but no window found to raise" >>"$log"
    exit 0
fi

if [ ! -x "$bin" ]; then
    echo "$(date -Is) $bin missing; run Update ALTAIR" >>"$log"
    exit 1
fi
cd "$root" || exit 1
echo "$(date -Is) starting altair_desktop" >>"$log"
ALTAIR_QT_ROOT="$qt_root" setsid "$bin" >>"$log" 2>&1 9>&- &
disown
