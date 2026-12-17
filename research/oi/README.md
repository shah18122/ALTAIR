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
| `study.py` -> `RESULTS.md`, `results/` | The test |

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
