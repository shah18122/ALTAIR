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
| 2026-12-07 19:11 IST, before | 7.0.0-1014-aws, isolcpus/nohz_full/rcu_nocbs 2-7, C-state limit 2 us on 2-7 (core_qos), SMT on | 35.1 us (core 4); cores 6/7 under 8 us | 0 to 3.4 | 0 | 0.08-0.16 % |
| after `--deep` | | | | | |

Same run: timer wake-up p50 4.2 / p99 10.8 / max 62 us on core 2 (SCHED_FIFO 20).

Notes from the server (2026-12-07):
- The 2.1 M device interrupts on core 7 (the engine's) are the NVMe disk queue
  `nvme0q2`: a kernel-managed IRQ whose cpu mask (2,3,6,7) has no housekeeping
  core, so `isolcpus=managed_irq` cannot move it. Over 25 days of uptime that is
  about one a second, and core 7 is the cleanest core in the spin test (7.3 us
  worst), so it costs nothing measurable. The kernel option that would move it
  (`isolcpus=io_queue`) is not in mainline yet (patch series still in review, 2026).
- The ENA NIC has the PTP clock (`devlink ... enable_phc`, off). Chrony on the
  NTP source already holds 0.8 us RMS, so the PHC is optional:
  `sudo ops/linux/ptp_clock.sh --go --enable-phc` after hours with the recorder stopped.
- `tune_host.sh --go` moves the boot layout from isolated 2-7 to 1-3,5-7
  (housekeeping 0,4, matching config/latency.toml) at the next reboot.
