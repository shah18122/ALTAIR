# research/oi: OI and participant positioning

Asked 2026-12-17 by Smit: watch OI and volume, which participants (FII, DII, Pro, Client)
are positioned where, new positions built up and trapped traders, to see which way the
market may move.

| File | What |
|---|---|
| `positioning.py` | The maths, shared by the monitor and the study: participant views, build-up classes, PCR, max pain, OI walls, trapped book |
| `fetch_nse.py` | NSE participant-wise OI and index F&O end-of-day files (allowed "if needed" since 2026-12-10), cached and tagged apart from FYERS |
| `../../ops/linux/oi_monitor.py` | The daily monitor, run by the nightly at 15:47 (FYERS bars, near ATM) and 20:00 (NSE, full chain) |
| `../../desktop/oi_positioning_panel.hpp` | Options > Volatility > **OI** tab |
| `HYPOTHESES.md` | The test, committed before it ran |
| `HYPOTHESES_EVENTS.md`, `study_events.py` -> `RESULTS_EVENTS.md` | Event study: the move after each condition |
| `HYPOTHESES_FLOWS.md`, `study_flows.py` -> `RESULTS_FLOWS.md` | Inferred participants and abnormality flags, and their test |
| `study.py` -> `RESULTS.md`, `results/` | The test |
| `sim_legs.py` -> `results/legs_daily.csv.gz` | The next session's prices behind every study day, for the Simulator's `oi_*` rules |

## What the monitor shows

- **Participants**: index futures long/short, net and change; index options net
  (calls long - short - puts long + short) and change, per FII / DII / Pro / Client.
- **Build-up**: near future and every strike within 5 % of spot. Price up + OI up = long
  build-up, price down + OI up = short build-up, price up + OI down = short covering,
  price down + OI down = long unwinding. On an option the class is of that option's own
  price (a call "short build-up" is call writing).
- **PCR, max pain, OI walls** (most put OI = support, most call OI = resistance).
- **Trapped**: every contract's open interest carries an OI-weighted entry price (new
  OI booked at that day's settle). Option writers are trapped when today's premium is above
  their average; futures OI added on up days counts as longs, on down days as shorts, and
  each side is trapped when price has moved past its average. In rupees, near expiry.

## Result (2026-12-17, RESULTS.md)

**Nothing passed: 0 of 52 trials.** 2019-2026, 1,960 sessions per index, real NSE option
prices for the side test.

- **Direction** (next session open to close, 4 bp cost): no signal is positive in both dev
  and holdout. Several that looked good in 2019-2022 (FII futures change, futures build-up,
  PCR change, the composite) lost 6-16 bp per trade in 2023-2026 (t about -3). Turning them
  round is a post-hoc idea: it would need its own pre-registration and new data.
- **Which side to sell** (ATM, open to close): best holdout edge is BANKNIFTY PCR vs its
  60-day median (+12 points/day, t 1.8, DSR 0.26), far from the bar after 52 trials; PBO
  0.64 (the in-sample winner is more likely than not below median out of sample).
- Selling both ATM legs intraday was itself positive after costs (NIFTY +2.1, BANKNIFTY +3.2
  points per leg per day), which is the S1 vol-selling idea, not an OI edge.

This matches the 2026-11-11 signals study (futures OI build-up: zero edge on Drive ticks)
and research/quant (no direction model passes). So the monitor is **information only**: it
tells you who is positioned where; it is not allowed to pick a trade or a side. The
intraday version (FYERS 15:15 snapshot) is scored once after 60 complete recorded sessions.

## Inferred participants and abnormality flags (2026-12-17, RESULTS_FLOWS.md)

NSE reports only Client, DII, FII, Pro. From NSE participant **trading volume** against
their OI the monitor now **estimates**:

- **Intraday share** (OI tab "Intraday est."): volume that did not change OI. Index options
  are ~97-99 % intraday for Client, FII and Pro (DII trades almost no options). On expiry
  days OI falls without trading, so the share is left blank.
- **Hedged share** ("Hedged est."): futures net offset by options net on the other side
  (long futures + long puts). Pro ~56 %, FII and Client ~26 %.
- **Straddle pairs**: new OI on both the call and the put of one strike.
- **Abnormal** (red line on the tab): any of churn, intraday share, FII futures change, FII
  hedged share, fresh OI, straddle pairs more than 2 sd from its last 60 days.

**Test: 0 of 28 passed.** Neither "skip selling the straddle after an abnormal day" nor
"sell only after one" holds up: most flags flip sign between 2019-22 and 2023-26 (BANKNIFTY
any-flag: after-flag straddle +15.8 points in dev, -16.1 in holdout); best NIFTY fresh-OI
"only" t 2.2, Holm p 0.38, DSR 0.57; PBO 0.77. Abnormality is shown, not traded.

## Event study: the move after each condition (2026-12-17, RESULTS_EVENTS.md)

33 conditions (each build-up type, each side of every participant/PCR/max pain/wall/trapped
signal, every abnormal flag) x 2 indices x 1, 3, 5 sessions, from the next open, 2019-2026.
Direction against other days; size against VIX's expected move, controlling for recent
volatility.

**Direction: 0 of 198 real. Size: 0 of 198 real** (same sign in 2019-22 and 2023-26 and Holm
p < 0.05). The next-day open-to-close move is negative on average on most days (the index
tends to give back its opening gap), so every condition shows a small negative mean; none
differs from other days by more than noise. Closest to real: NIFTY moves are bigger the day
after **trapped futures longs dominate** (|move| 71 bp vs 51 bp, 1.27x VIX; t 4.0 in dev, 2.2 in
holdout, Holm p 1.0 after 198 tests). Worth a forward check, not a trade.

The OI tab's third table shows, for today's conditions, what followed them in 2019-2026
(days, average next-day move, other days, share up, size vs VIX).

## Run the rules yourself: Simulator > Backtest (2026-12-18)

Smit asked to run a sim on it. Simulator > Backtest has three OI rules (ops/linux/chsim.py),
priced from the same NSE daily files as the study, 2019-02 to the last study day, one lot of
today's size, the study's costs:

| Strategy | Trade |
|---|---|
| `oi_direction` | Next session open to close, long or short as one signal says (`signal=P1..C1`, `on=spot` the study's measure or `on=fut` the near future) |
| `oi_option_side` | Sell the next session's ATM put when the signal points up, the call when it points down |
| `oi_straddle` | Sell the next session's ATM straddle every day (`when=all`), only after a condition (`only`) or skipping it (`skip`); `cond` = A0-A6, long_build, short_build, short_cover, long_unwind, or a signal and a sign (F1+, O2-) |

The summary shows the study's split (2019-22, 2023 on), so a rule that only worked before
2023 is easy to see. The legs match the study's to 0.005 points (sim_legs.py check). These are
the same rules that failed the pre-registered tests above: trying many settings here and
keeping the best one is exactly what the PBO figures warn about.

