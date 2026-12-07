#!/usr/bin/env bash
# ops/linux/ptp_clock.sh -- discipline the clock from the ENA PTP hardware clock (or say why not).
#
# AWS exposes the Amazon Time Sync Service two ways on Nitro instances:
#   * NTP at 169.254.169.123 (what chrony uses today, host_trim.sh): tens of us.
#   * a PTP hardware clock (PHC) on the ENA NIC: chrony reads it over PCIe,
#     single-digit us or better, no network round trip.
# The PHC needs an ENA driver that has it (in-tree from kernel 6.16, or the
# out-of-tree amzn-drivers ENA 2.10+), switched on (devlink "enable_phc" or the
# older sysfs "phc_enable"); switching it on resets the NIC for a second or two.
#
# What this does NOT change: trading latency. FYERS stamps exchange times to the
# second; the PHC only makes OUR per-hop timestamps (feed_status.json, latency.json)
# trustworthy to microseconds.
#
#   ops/linux/ptp_clock.sh                       # status (no root needed)
#   sudo ops/linux/ptp_clock.sh --go             # use the PHC if it is there; NTP stays as a fallback source
#   sudo ops/linux/ptp_clock.sh --go --enable-phc  # also switch the PHC on (NIC reset: after hours,
#                                                 # recorder stopped; refused otherwise)
#   sudo ops/linux/ptp_clock.sh --undo --go      # back to NTP only
#
# Files (ALTAIR's own): /etc/udev/rules.d/53-altair-ptp-ena.rules (/dev/ptp_ena -> the ENA PHC,
# whatever its index), /etc/chrony/conf.d/altair-phc.conf (refclock PHC, preferred).
set -euo pipefail
go=0; undo=0; enable=0; iface="${ALTAIR_IFACE:-}"
for a in "$@"; do case "$a" in --go) go=1 ;; --undo) undo=1 ;; --enable-phc) enable=1 ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;; *) echo "unknown option: $a" >&2; exit 2 ;; esac; done
rules=/etc/udev/rules.d/53-altair-ptp-ena.rules
conf=/etc/chrony/conf.d/altair-phc.conf
[ "$go" = 0 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo" >&2; exit 2; }
[ -n "$iface" ] || iface="$(ip -o route show default 2>/dev/null | awk '{print $5; exit}' || true)"
bdf="$(basename "$(readlink -f "/sys/class/net/$iface/device" 2>/dev/null)" 2>/dev/null || true)"

if [ "$undo" = 1 ]; then
    if [ "$go" = 1 ]; then rm -f "$rules" "$conf"; udevadm control --reload 2>/dev/null || true; systemctl try-restart chrony
        echo "PHC source removed; chrony is on NTP (169.254.169.123) only."
    else echo "would remove $rules $conf and restart chrony"; fi
    exit 0
fi

# The ENA PHC: a ptp clock whose device is the NIC's PCI function, or named ena-ptp-*.
phc=""
for p in /sys/class/ptp/ptp*; do
    [ -e "$p" ] || continue
    name="$(cat "$p/clock_name" 2>/dev/null || true)"
    dev="$(basename "$(readlink -f "$p/device" 2>/dev/null)" 2>/dev/null || true)"
    if [[ "$name" == ena* ]] || { [ -n "$bdf" ] && [ "$dev" = "$bdf" ]; }; then phc="/dev/$(basename "$p")"; break; fi
done
drv_ver="$(modinfo -F version ena 2>/dev/null || true)"; drv_ver="${drv_ver:-in-tree}"
echo "NIC $iface ($bdf), ENA driver $drv_ver, kernel $(uname -r)"
echo "PTP clocks: $(ls /sys/class/ptp 2>/dev/null | tr '\n' ' ' || echo none)"
echo "ENA PHC: ${phc:-not present}"
chronyc -n sources 2>/dev/null | sed 's/^/  /' || true

can_devlink=0; can_sysfs=0
command -v devlink >/dev/null && [ -n "$bdf" ] && devlink dev param show "pci/$bdf" name enable_phc >/dev/null 2>&1 && can_devlink=1
[ -n "$bdf" ] && [ -e "/sys/bus/pci/devices/$bdf/phc_enable" ] && can_sysfs=1

if [ -z "$phc" ]; then
    if [ "$can_devlink" = 0 ] && [ "$can_sysfs" = 0 ]; then
        echo
        echo "This ENA driver has no PHC switch. It needs kernel 6.16+ (or the HWE/aws kernel"
        echo "that carries it) or the amzn-drivers ENA 2.10+ module. Not installed by this script:"
        echo "an out-of-tree NIC driver on the trading box is a change to make deliberately."
        echo "chrony stays on the Amazon Time Sync NTP source, which is already the same clock."
        exit 0
    fi
    if [ "$enable" = 0 ]; then
        echo; echo "The driver can switch the PHC on (it resets the NIC): run again with --go --enable-phc after hours."
        exit 0
    fi
    h=$(TZ=Asia/Kolkata date +%H%M); dow=$(TZ=Asia/Kolkata date +%u)
    if [ "$dow" -le 5 ] && [ "$h" -ge 845 ] && [ "$h" -lt 1550 ]; then echo "market hours: no NIC reset now" >&2; exit 2; fi
    if systemctl is-active -q altair-recorder.service 2>/dev/null; then echo "the recorder is running: no NIC reset now" >&2; exit 2; fi
    if [ "$go" = 1 ]; then
        if [ "$can_devlink" = 1 ]; then
            devlink dev param set "pci/$bdf" name enable_phc value true cmode driverinit
            devlink dev reload "pci/$bdf"
        else
            echo 1 > "/sys/bus/pci/devices/$bdf/phc_enable"
        fi
        sleep 3
        for p in /sys/class/ptp/ptp*; do
            [ "$(basename "$(readlink -f "$p/device")")" = "$bdf" ] && phc="/dev/$(basename "$p")"
        done
        [ -n "$phc" ] || { echo "PHC still not present after the switch; leaving chrony on NTP" >&2; exit 1; }
        echo "ENA PHC on: $phc"
    else
        echo "would switch the PHC on (NIC reset) and then add it to chrony"; exit 0
    fi
fi

if [ "$go" = 1 ]; then
    printf '# ALTAIR (ops/linux/ptp_clock.sh): a stable name for the ENA PTP hardware clock.\nSUBSYSTEM=="ptp", ATTR{clock_name}=="ena-ptp-*", SYMLINK+="ptp_ena"\n' > "$rules"
    udevadm control --reload 2>/dev/null || true; udevadm trigger -s ptp 2>/dev/null || true; sleep 1
    dev=/dev/ptp_ena; [ -e "$dev" ] || dev="$phc"
    install -d -m 0755 "$(dirname "$conf")"
    printf '# ALTAIR (ops/linux/ptp_clock.sh): the Amazon Time Sync PHC on the ENA NIC, preferred over NTP.\nrefclock PHC %s poll 0 delay 0.000010 prefer\n' "$dev" > "$conf"
    systemctl restart chrony
    sleep 5
    chronyc -n sources; chronyc -n tracking | grep -E "Reference|System time|RMS offset"
else
    echo "would write $rules and $conf (refclock PHC ${phc}) and restart chrony"
fi
