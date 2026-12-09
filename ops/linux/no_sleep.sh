#!/usr/bin/env bash
# Keep the ALTAIR server awake: never suspend, hibernate, blank or lock.
#
# GNOME's default on Ubuntu suspends after 15-20 idle minutes on AC and locks
# the DCV desktop after 5; on a trading server that would stop the recorder
# and the engine. This makes it permanent at three levels:
#   1. systemd sleep/suspend/hibernate targets masked (nothing can suspend)
#   2. logind ignores idle and lid/suspend keys
#   3. GNOME defaults (dconf system db, for the user and the gdm greeter)
#      plus the running DCV session's own settings: no idle, no dim, no lock
#
#   sudo ops/linux/no_sleep.sh           apply (idempotent; safe in market hours)
#   ops/linux/no_sleep.sh --check        show the current state
set -euo pipefail

user="${ALTAIR_USER:-ubuntu}"
targets="sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target"
gkeys=(
    "org.gnome.desktop.session idle-delay"
    "org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type"
    "org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type"
    "org.gnome.settings-daemon.plugins.power idle-dim"
    "org.gnome.desktop.screensaver lock-enabled"
    "org.gnome.desktop.screensaver idle-activation-enabled"
    "org.gnome.desktop.lockdown disable-lock-screen"
)

uid="$(id -u "$user")"
as_user() {
    sudo -u "$user" env DISPLAY=:0 DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"
}

check() {
    for t in $targets; do printf '%-32s %s\n' "$t" "$(systemctl is-enabled "$t" 2>/dev/null || true)"; done
    for k in "${gkeys[@]}"; do
        # shellcheck disable=SC2086
        printf '%-70s %s\n' "$k" "$(as_user gsettings get $k 2>/dev/null || echo '?')"
    done
}

if [ "${1:-}" = "--check" ]; then check; exit 0; fi
[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }

# 1. nothing can suspend the machine
# shellcheck disable=SC2086
systemctl mask --quiet $targets

# 2. logind: no idle action, ignore suspend/hibernate keys and lid
install -d /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/10-altair-no-sleep.conf <<'EOF'
[Login]
IdleAction=ignore
HandleSuspendKey=ignore
HandleHibernateKey=ignore
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
EOF
# logind reads it on its next start (a reload is not reliable on every
# systemd version, and restarting logind would kill the DCV session).

# 3. GNOME defaults for every new session and the login screen
keyfile='[org/gnome/desktop/session]
idle-delay=uint32 0

[org/gnome/settings-daemon/plugins/power]
sleep-inactive-ac-type='"'"'nothing'"'"'
sleep-inactive-battery-type='"'"'nothing'"'"'
idle-dim=false

[org/gnome/desktop/screensaver]
lock-enabled=false
idle-activation-enabled=false

[org/gnome/desktop/lockdown]
disable-lock-screen=true
'
install -d /etc/dconf/profile /etc/dconf/db/local.d /etc/dconf/db/gdm.d
if [ ! -f /etc/dconf/profile/user ]; then
    printf 'user-db:user\nsystem-db:local\n' > /etc/dconf/profile/user
elif ! grep -q '^system-db:local' /etc/dconf/profile/user; then
    echo 'system-db:local' >> /etc/dconf/profile/user
fi
if [ ! -f /etc/dconf/profile/gdm ]; then
    printf 'user-db:user\nsystem-db:gdm\nfile-db:/var/lib/gdm3/greeter-dconf-defaults\n' > /etc/dconf/profile/gdm
fi
printf '%s' "$keyfile" > /etc/dconf/db/local.d/10-altair-no-sleep
printf '%s' "$keyfile" > /etc/dconf/db/gdm.d/10-altair-no-sleep
dconf update

# ... and the user's own settings (they win over system defaults), applied
# live to the running DCV desktop when there is one.
as_user gsettings set org.gnome.desktop.session idle-delay 0
as_user gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type nothing
as_user gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type nothing
as_user gsettings set org.gnome.settings-daemon.plugins.power idle-dim false
as_user gsettings set org.gnome.desktop.screensaver lock-enabled false
as_user gsettings set org.gnome.desktop.screensaver idle-activation-enabled false
as_user gsettings set org.gnome.desktop.lockdown disable-lock-screen true
as_user xset s off s noblank 2>/dev/null || true

check
