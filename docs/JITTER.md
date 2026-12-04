# Jitter: hyper-threading, C-states, pinning, clock (2026-12-05)

Asked for: hyper-threading off, C-states off, every thread pinned to a core,
jitter = 0, microwave + PTP. What each one means on our EC2 box, what is built,
and what is measured. Measure with:

    ops/linux/jitter_status.sh                                     # what is in effect (read-only)
    build/linux/app/altair_latency_probe --no-network --spin-ms 10000   # after hours: spin jitter per core

The spin test pins one thread per trading core and reads the clock in a tight
loop; every gap over 1 us is time the core was taken away (tick, interrupt,
kernel thread, hypervisor). That is the jitter a busy-polling feed or engine
thread sees. Results land in `data/verified/latency/probe-<day>.json`.

| Ask | On c7i.2xlarge (EC2, Nitro) | Status |
|---|---|---|
| Thread to core pinned | `config/latency.toml`: feed 2, bus 6, reader 3, engine 7, router 1, tbt 5, SCHED_FIFO, mlock. Cores 1-3,5-7 isolated (isolcpus, nohz_full, rcu_nocbs), IRQs on 0,4. | Built (Nov). `jitter_status.sh` shows every thread's core. |
| C-states off | Isolated cores sat in C6 (190 us to wake). Runtime: `core_qos.sh` (only POLL/C1 on trading cores). Full: `tune_host.sh --deep` = `idle=poll intel_idle.max_cstate=0 processor.max_cstate=1`, no watchdogs, timers and kthreads on housekeeping. | Runtime part needs `sudo ops/install.sh --go`; `--deep` needs a reboot. |
| Hyper-threading off | A c7i.2xlarge is 4 physical cores x 2 threads. Turning SMT off leaves 4 cpus, and ALTAIR's 6 pinned threads (3 of them spinning) no longer fit. Today each core's two threads are both ALTAIR's (feed+bus, reader+engine, router+tbt), so no outside thread shares a core. Real HT off = **c7i.4xlarge with 1 thread per core** (8 real cores, about twice the hourly price), set while the instance is stopped. | Not done: Smit's choice (cost). |
| Jitter = 0 | Not reachable on any VM, or any OS with a timer tick: the hypervisor and the kernel always take some microseconds. The target is a worst gap of a few us on the trading cores with no gaps over 100 us. | Measured below. |
| PTP | Amazon Time Sync has a PTP hardware clock on the ENA NIC: `ops/linux/ptp_clock.sh` finds it, switches it on (NIC reset, after hours) and makes chrony prefer it. Needs a kernel/ENA driver that has the PHC (6.16+ or ENA 2.10+). It makes OUR timestamps exact to ~1 us; it does not make anything faster (FYERS stamps to 1 second). | Built; runs when the driver has it. |
| Microwave | Microwave links are private radio towers between exchange colocations (Chicago-NJ, London-Frankfurt). There is none from AWS Mumbai to NSE, and FYERS is reached over the internet through Cloudflare (1.4-1.55 ms, docs/LATENCY.md). It needs NSE colocation and a different broker. | Not possible here. |

## Measured

| When | Kernel / tuning | Worst gap (any core) | Gaps >10 us / s | Gaps >100 us / s | Time lost |
|---|---|---|---|---|---|
| before | (filled from the server run) | | | | |
| after `--deep` | | | | | |
