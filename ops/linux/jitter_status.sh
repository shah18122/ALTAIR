#!/usr/bin/env bash
# ops/linux/jitter_status.sh -- what this box does about jitter, right now. Read-only, no root.
#
# Hyper-threading, C-states, isolated cores, where the interrupts land, the
# clock, and every ALTAIR thread's core and policy. Then measure with
#   build/linux/app/altair_latency_probe --no-network --spin-ms 10000
# (after hours: the spin test takes the trading cores for 10 s).
set -u
echo "== CPU: $(lscpu 2>/dev/null | awk -F: '/Model name/{gsub(/^ +/,"",$2);print $2}'), $(nproc --all) cpus"
echo "SMT (hyper-threading): $(cat /sys/devices/system/cpu/smt/control 2>/dev/null || echo unknown), active=$(cat /sys/devices/system/cpu/smt/active 2>/dev/null || echo ?)"
echo "thread twins: $(for c in /sys/devices/system/cpu/cpu[0-9]*; do cat "$c/topology/thread_siblings_list" 2>/dev/null; done | sort -u | tr '\n' ' ')"
echo "isolated: $(cat /sys/devices/system/cpu/isolated 2>/dev/null)  nohz_full: $(cat /sys/devices/system/cpu/nohz_full 2>/dev/null)"
echo "kernel cmdline: $(tr ' ' '\n' < /proc/cmdline | grep -E 'isolcpus|nohz|rcu_nocb|idle=|max_cstate|irqaffinity|nosmt|mitigations|skew_tick|nowatchdog' | tr '\n' ' ')"
echo
echo "== C-states (per cpu: idle states the governor may use, resume-latency limit)"
for c in /sys/devices/system/cpu/cpu[0-9]*; do
    n="${c##*cpu}"; st=""
    for s in "$c"/cpuidle/state*; do [ -e "$s" ] || continue
        st="$st $(cat "$s/name")$( [ "$(cat "$s/disable")" = 1 ] && echo '(off)')/$(cat "$s/latency")us"; done
    echo "  cpu$n: ${st:- no cpuidle (idle=poll or none exposed)}  qos=$(cat "$c/power/pm_qos_resume_latency_us" 2>/dev/null)"
done
echo "idle driver: $(cat /sys/devices/system/cpu/cpuidle/current_driver 2>/dev/null) governor: $(cat /sys/devices/system/cpu/cpuidle/current_governor_ro 2>/dev/null || cat /sys/devices/system/cpu/cpuidle/current_governor 2>/dev/null)"
echo
echo "== interrupts by cpu (device IRQs only)"
awk 'NR==1{n=NF; for(i=1;i<=n;i++) h[i]=$i; next} $1 ~ /^[0-9]+:$/ {for(i=2;i<=n+1;i++) s[i-1]+=$i} END{for(i=1;i<=n;i++) printf "  %s=%d", h[i], s[i]; print ""}' /proc/interrupts
echo "local timer interrupts: $(awk '/LOC:/{for(i=2;i<=NF && $i ~ /^[0-9]+$/;i++) printf "%s ", $i}' /proc/interrupts)"
echo
echo "== clock"
echo "clocksource: $(cat /sys/devices/system/clocksource/clocksource0/current_clocksource 2>/dev/null)  PTP clocks: $(ls /sys/class/ptp 2>/dev/null | tr '\n' ' ')"
chronyc -n tracking 2>/dev/null | grep -E "Reference ID|System time|RMS offset|Root dispersion" | sed 's/^/  /'
echo
echo "== ALTAIR threads (cpu now, allowed cpus, policy, priority)"
for p in $(pgrep -f 'altair_(price_service|live_engine|feed_recorder|order_router)' 2>/dev/null); do
    ps -L -o tid=,psr=,cls=,rtprio=,comm= -p "$p" 2>/dev/null | while read -r tid psr cls prio comm; do
        echo "  $comm tid $tid on cpu $psr, allowed $(taskset -cp "$tid" 2>/dev/null | awk -F': ' '{print $2}'), $cls $prio"
    done
done
exit 0
