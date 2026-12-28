# research/oi: OI and participant positioning

Asked 2026-12-17 by Smit: watch OI and volume, which participants (FII, DII, Pro, Client)
are positioned where, new positions built up and trapped traders, to see which way the
market may move.

| File | What |
|---|---|
| `positioning.py` | The maths, shared by the monitor and the study: participant views, build-up classes, PCR, max pain, OI walls, trapped book |
| `fetch_nse.py` | NSE participant-wise OI and index F&O end-of-day files (allowed "if needed" since 2026-12-10), cached and tagged apart from FYERS |
| `../../ops/linux/nse_eod.py` | Keeps the NSE end-of-day cache filled (nightly step 6d). Fetch only: LIVE OI starts each day from the book built from it |
| `HYPOTHESES.md` | The test, committed before it ran |
| `HYPOTHESES_EVENTS.md`, `study_events.py` -> `RESULTS_EVENTS.md` | Event study: the move after each condition |
| `HYPOTHESES_FLOWS.md`, `study_flows.py` -> `RESULTS_FLOWS.md` | Inferred participants and abnormality flags, and their test |
| `study.py` -> `RESULTS.md`, `results/` | The test |
| `sim_legs.py` -> `results/legs_daily.csv.gz` | The next session's prices behind every study day, for the Simulator's `oi_*` rules |
| `option_paths.py` -> `results/paths_daily.csv.gz` | Option prices for 1-5 sessions and to expiry (NIFTY weekly, BANKNIFTY monthly), strikes at the close of t and at the open of t+1 |
| `timeframes.py` | The option-selling trade by holding period, shared by the study and the Simulator's `oi_options` |
| `HYPOTHESES_TIMEFRAMES.md`, `study_timeframes.py` -> `RESULTS_TIMEFRAMES.md`, `results/timeframes_trials.csv` | Option selling across holding periods, with and without OI: gross, net, every trade |
| `live.py`, `../../ops/linux/oi_live.py` | The monitor LIVE: every minute in market hours from the recorder's tape, every group marked to market (user timer: `ops/linux/oi_live_setup.sh`) |
| `../../desktop/oi_live_panel.hpp`, `oi_trade_card.hpp`, `oi_engine_view.hpp` | Market > **OI Live** screen: one page, tick by tick between the monitor's passes |
| `trades.py`, `trade_idea.py` | The option-selling trade ideas: the rules' maths, and today's idea per index with its live result (run by `oi_live.py`) |
| `HYPOTHESES_TRADES.md`, `study_trades.py` -> `RESULTS_TRADES.md`, `results/trades_trials.csv` | 64 option-selling rules on 2019-26, real fills on FYERS minutes, and whether the EMA pays |
| `study_trades_left.py` -> `RESULTS_TRADES_LEFT.md`, `results/trades_left.csv`, `results/trade_fills.csv`, `results/trade_picks.json` | The same rules by days to expiry: which one each index shows, and on which days |
| `first_quotes.py`, `study_trades_first.py` -> `RESULTS_TRADES_FIRST.md` (after 2026-12-29) | HYPOTHESES_TRADES.md, addendum 4: does a sale 5 seconds after the open get the rich price near expiry |
| `itm_orders.py` | Big new positions in an in-the-money option and the 30-minute paper sale after one: shared by the study and `oi_live.py`, which alerts on every page (`../../desktop/alert_box.hpp`) |
| `HYPOTHESES_ITM.md`, `study_itm.py` -> `RESULTS_ITM.md`, `results/itm_events.csv` | What the index did after each such order on the recorded sessions, and the live log's own test |
| `engine.py`, `../../config/market_engine.json` | The unified market engine inside each live pass: integrity, trend per timeframe, dynamic levels, OI classes with evidence and confidence, ITM/ATM/OTM buckets, delta-weighted OI, PCR family, parity check, order flow, weighted score (descriptive) |
| `HYPOTHESES_ENGINE.md`, `study_engine.py` -> `RESULTS_ENGINE.md`, `results/engine_replay.csv`, `results/engine_tests.csv` | The engine's score as a direction call, replayed every 15 minutes on the recorded sessions with no look-ahead (re-run to add new sessions) |
| `study_engine.py --flow` -> `RESULTS_ENGINE_FLOW.md`, `results/engine_flow_*.csv` | Order flow's own test (HYPOTHESES_ENGINE.md, addendum): only counts its sessions until the 40th, then runs once (17 on 2026-12-22) |
| `HYPOTHESES_LIVE.md`, `study_live.py` -> `RESULTS_LIVE.md`, `results/live_forecast*.csv` | The 30-minute NIFTY/BANKNIFTY direction call and its test on the recorded sessions |
| `HYPOTHESES_LIVE.md` (addendum of 2026-12-22), `study_live_fyers.py` -> `RESULTS_LIVE_FYERS.md`, `results/live_fyers_*` | The same call on FYERS's own open-interest history: a year of futures, the options still listed (needs altair-data `fyers_oi/`) |
| `HYPOTHESES_HIT80.md`, `study_hit80.py` -> `RESULTS_HIT80.md`, `results/hit80_trials.csv` | Is any direction call right 80% of the time: 1-60 minutes on the recorded sessions, then 1-20 sessions on 2019-26 |
| `HYPOTHESES_FRESH.md`, `study_hit80.py --fresh` -> `RESULTS_FRESH.md`, `results/fresh_trials.csv` | Do fresh vs squared positions (volume and OI change) sharpen the direction call |

## LIVE OI is the only OI system (2026-12-22)

The nightly OI monitor (`ops/linux/oi_monitor.py`) and its desktop "OI" tab were removed on
2026-12-22: two OI pipelines gave two answers. LIVE OI (`live.py`, `ops/linux/oi_live.py`, the
"OI live" tab) is the only OI view. What stays from the nightly side is research data only: the
NSE cache (kept current by `ops/linux/nse_eod.py`), the studies below and their results, and
the old daily JSON/findings already in altair-data (`research/oi/daily/`, history, not written
any more). The sections below describe what the removed monitor showed and what was tested.

## The unified engine (2026-12-22, `engine.py`)

Each live pass also runs `engine.reading()` per index on the same minutes, plus the decoder's
order book (`depth_1m.csv`, resting liquidity), trade side (`flow_1m.csv`, buyer- vs
seller-initiated volume by Lee-Ready against the book BEFORE each print) and vol (`vol_1m.csv`),
and prior sessions' candles. The result is each index's `engine` key in `live.json`. Every
threshold and weight is in `config/market_engine.json`; `ops/linux/tests/test_engine.py` has
one test per formula.

| Part | Formula (observed / inferred) |
|---|---|
| Snapshots | value at t = the last bar that started before t; changes are snapshot differences (previous minute, 5m, 15m, the open = yesterday's close), never sums, so a repeated row or pass counts nothing twice. No update = stale with its age, never 0. The open is the tape's pre-open row; a contract without one (about half the NIFTY strikes on 12-21) takes yesterday's NSE end-of-day OI, marked * in the tab (on 12-21 the NSE close equalled the tape's pre-open OI on 64 of 72 contracts that had both, the rest within 1%) |
| OI class | `z` = dOI over the contract's robust 1-minute sd today x sqrt(minutes); \|z\| < 2 = uncertain. Who pushed (inferred): the aggressor imbalance, else (options) the IV change, else the premium. New OI + buyers = long build-up, + sellers = short build-up; OI down + buyers = short covering, + sellers = long unwinding. The price x OI quadrant is kept as evidence. Direction: call buyers and put writers bullish. Confidence 0.4 when certain, +0.2 per other piece of evidence that agrees (book OBI, aggressor, IV, premium), -0.1 per one that disagrees |
| Buckets | ATM = within 1 strike step of the strike nearest the parity forward; ITM/OTM by right |
| PCR | over strikes with BOTH sides known (a side not subscribed is unknown, not 0): OI, ITM/ATM/OTM, volume; 60-session percentile from `engine_history.csv` |
| Accumulation | near ATM (+-5 steps), 15m: sum(direction x confidence x \|dOI\|) / sum(\|dOI\|) over all near-ATM contracts; a state needs 2 confident contracts and 60 % of the confident change |
| DWOI | OI x Black-76 delta (calls +, puts -), and the change split into positions vs delta drift |
| Parity | (C - P) - e^{-rT}(F - K) on the median parity forward; flagged after 3 minutes outside half-spreads + Rs 0.5 |
| Levels | 5m/15m fractal swings, yesterday's H/L/C, the future's VWAP less basis, OI walls; zones of 0.25 x ATR(15m); break = 2 5m closes beyond by 0.1 x ATR; flip = a later retest that closes on the new side; failed break = 2 closes back |
| Trend | the research/mtf classifier per timeframe on completed bars (1-60m, 1d); lower timeframes against the 60m trend = pullback while its last swing low/high holds, structure break once taken (a vote, never an average) |
| Score | sum of weight x part score / sum of weights of the parts that have data: structure 20, OI 20, flow 20, delta 15, premium behaviour (25-delta risk reversal change) 10, levels 10, PCR 5; OI + PCR <= 25; OI, delta and PCR halved within 2 days of expiry; "high volatility: uncertain" when RV(15m) >= the 60-session mean p90; "conflicting" when both sides add > 0.3 |

The score is DESCRIPTIVE: no trend configuration beat always-up/down out of sample
(research/mtf/RESULTS.md), and the score's own pre-registered replay (HYPOTHESES_ENGINE.md,
RESULTS_ENGINE.md, 2026-12-22) found no edge: on 16 recorded sessions its calls were right
52 % at 15 minutes for both indices against 53 % for the better of always-up/down, and below
it at 30 and 60 minutes. Since 2026-12-22 the tab does not show the trend, the levels or the
score: the trend and the score are built on EMA 9/21, and no EMA rule paid after costs
(RESULTS_TRADES.md). They stay in `live.json` because the order-flow test below is locked on
this code. The score is never traded. The replay had no order-flow files, so it scored
without that part; the live score has it, and that version has its own pre-registered test
(`study_engine.py --data D --flow`), which runs once at 40 sessions. To add new sessions to the
first test, re-run `study_engine.py --data /srv/altair-data` (same code, same frozen config).

## What the monitor showed (removed 2026-12-22)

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

## Option selling by holding period (2026-12-19, RESULTS_TIMEFRAMES.md)

Smit: "I mainly want option trading ... take multiple timeframes and see what is profitable", gross
(no costs) and net, with every trade. Sell NIFTY weekly / BANKNIFTY monthly options at the next open,
hold 1, 2, 3 or 5 sessions or to expiry; straddle, 1-sd strangle, put, call, or the OI signal's leg;
with and without the OI conditions. 290 trials, twice:

- Run A (pre-registered), strikes fixed the evening before: 0 of 290 pass. After an overnight gap
  the position starts off-centre (NIFTY same-day straddle: gross +3.7 lakh, net +0.1 lakh per lot).
- Variant B (added after A), strikes picked at the open, as live: 0 of 290 pass the full bar, but NIFTY
  same-day selling is the lead: straddle gross +11.7 / net +8.2 lakh per lot 2019-26 (2023 on +5.5),
  1-sd strangle +8.4 / +6.2 (2023 on +3.1, Holm p < 0.01, Deflated Sharpe 0.88 of the 0.95 needed).
  Holding longer earns less; BANKNIFTY monthly to expiry loses (-6.0 lakh net).
- OI conditions add value in 0 of 250 comparisons, in A and in B.

Simulator > Backtest > `oi_options` runs any of these rules (`structure`, `hold`, `strikes=open|close`,
`when`/`cond`, `signal`, `slip`), from the same code. Every trade: altair-data
research/oi/study/timeframes_trades.csv.gz.

    research/oi/option_paths.py          # NSE cache + FYERS index daily -> results/paths_daily.csv.gz
    research/oi/study_timeframes.py      # -> RESULTS_TIMEFRAMES.md, results/timeframes_trials.csv

## Live, marked to market (2026-12-21, RESULTS_LIVE.md)

`ops/linux/oi_live.py` decodes the day's tape every minute (it reads the file; the feed is not
touched) and runs `live.py` on the 100 recorded contracts (NIFTY weekly and BANKNIFTY monthly
strikes near ATM, the futures, the indices), with yesterday's book from the NSE files for the
entry price of the OI open before today. Every group is inferred: OI is anonymous.

The OI live tab is one page: today's option trade idea for NIFTY and for BANKNIFTY (next
section), what the OI is used for (the section after it), the market in three lines with the
30-minute call and its record, who holds what with its mark to market, and OI by strike.
"Details" adds the other columns and the engine's OI analysis, order flow and options analytics.

Between passes the OI live tab moves by itself on every tick of the Terminal's price stream:
each strike's price, OI, OI change and fresh/squared units, the fresh/squared line, the spot,
each group's "now" and MTM, and the sellers' profit or loss of each use (`live.json` gives each
contract's feed symbol, the prices of the pass and each row's MTM per rupee of each leg, `d`). The
base is the feed as it stood when the pass read the tape (`as_of`), so the next pass lands where
the ticks already were. Units, entries and closed positions move with the passes: about a minute
late in the day, when the whole day's tape (~2 GB) takes that long to read.

| Group | How it is spotted |
|---|---|
| Call/put writers, buyers today | New OI shared as the trades that made it went: sold into the bid (writers), bought at the ask (buyers). Until 2026-12-24 by the option's IV, which names the traded side only half the time (RESULTS_USES.md) |
| Writers before today | OI open at yesterday's close, at the writers' average from the NSE book |
| Futures longs/shorts | New OI by the traded side too; before today from the NSE book |
| Straddle centre and rolls | Both legs of a strike within a step of ATM gain OI in the same 15 minutes while IV falls; they leave one strike and gain another in the same 15 minutes (spot moved) |
| Intraday | Volume that did not change OI, today and the last 15 minutes |
| Fresh / squared | Exact from volume and OI change: fresh = (volume + OI change) / 2 units opened, squared = (volume - OI change) / 2 units closed, per strike, calls, puts and the future, today and the last 15 minutes |
| Closed, realized | Units each group closed today (OI that fell, taken from that side's book, today's first) and the profit or loss they booked against the group's average entry |
| Trapped | Any group whose mark to market is below zero |

The 30-minute direction call D = sign(futures build-up + near-ATM put minus call OI change) was
fixed before it was tested (`HYPOTHESES_LIVE.md`):

| Test | Sessions | NIFTY right | BANKNIFTY right |
|---|---|---|---|
| The recorder's tape | 17 | 52% | 56% |
| FYERS history, Aug-Dec 2026 (`RESULTS_LIVE_FYERS.md`) | 78 | 49% | 52% |
| Its futures half alone, FYERS, a year | 228 | 48% | 49% |

None of it beats chance: **it does not pass**. Selling the option it points to for the 30 minutes
loses after costs (NIFTY -62,360, BANKNIFTY -16,153 a lot over Aug-Dec), so it is no trade. The tab
shows it with the longer test's numbers and keeps a live record of every call
(`data/research/oi/live/forecasts.csv`, pushed to altair-data).

## Trade ideas: what to sell today (RESULTS_TRADES_LEFT.md)

Smit: "can you suggest trade too, only option trading, do backtest also", and "use this ema only
if its profitable". Sell only. The rules (straddle, 1-sd strangle, OI walls, EMA side, put, call,
IV >= RV; with and without a stop; same day or to expiry) are pre-registered in
`HYPOTHESES_TRADES.md`, picked on 2019-22 and judged on 2023-26.

The daily files sell at the official open, the first print. On expiry day and the day before, that
print is far above what a sale at 09:16 gets (NIFTY: ATM straddle 7 %, 1-sd strangle 25 %); with 2 or
more sessions left it is not. So since 2026-12-28 every rule is charged twice its own first-minute
loss, spread and stop slip, measured on FYERS one-minute prices apart for the two groups:

| Index | On the tab | 2023-26 net for one lot at the measured fills | Days won | Worst day |
|---|---|---|---|---|
| NIFTY weekly | 1-sd strangle, same day, each leg bought back at 2x its price; not on expiry day or the day before | +1.1 lakh (563 trades) | 65 % | -13,826 |
| BANKNIFTY monthly | no trade: the best rule on 2019-22 fails on 2023-26 | | | |

- It is a small edge: entries 5 % lower than measured take all of it, and the first minute's mean is
  only known to about 3.5 % (16 days). The live log decides.
- Until 2026-12-28 the tab showed NIFTY's ATM straddle and BANKNIFTY's 1-sd strangle every day, on
  one slip for all days (`study_trades.py`, RESULTS_TRADES.md). By days to expiry they make +2.0 and
  -0.5 lakh, and -2.2 and -3.8 at twice the slips.
- The EMA side beat plain selling in 0 of 8 comparisons: no EMA in any idea or on the screen. OI walls
  and IV >= RV add nothing that holds either.

Live, `trade_idea.py` picks the strikes from the index's official open (the tape's last pre-open
price, equal to it on 28 of 28 recorded index-days), so they show from 09:14, prices the sale at
09:16, watches the stops every minute and closes at 15:25. Strikes outside the recorder's 100
symbols are priced from FYERS minute history, once a pass. On the saved FYERS sessions it picks the
same strikes as the backtest every day and gives the same net on every finished trade. Each
finished day goes to `data/research/oi/live/trade_ideas.csv` (pushed to altair-data), the only
evidence the years above have not already seen; the card counts the days of the rule it shows.
Paper only: nothing is ordered.

    python3 research/oi/study_trades.py        # needs the NSE cache; -> RESULTS_TRADES.md and results/
    python3 research/oi/study_trades_left.py   # by days to expiry; -> RESULTS_TRADES_LEFT.md, results/trade_picks.json

## Big orders in in-the-money options (2026-12-28, RESULTS_ITM.md)

Smit: "I saw large order in ITM ce option that was I guess 62400ce. After that market gave a rally. I wanted to
capture one such moment also." An order counts when the OI of a call at least one strike in the money, or of a
put, grows by 700 lots in three minutes (NIFTY 15,000). When more of it was bought at the ask than sold at the
bid, a call says up and a put down; with more sold it says nothing.

| 21 sessions to 2026-12-24 | Orders | Right after 30 min | Selling the other side for 30 min, one lot after costs |
|---|---|---|---|
| BANKNIFTY | 19 | 13 | +16,233 |
| NIFTY | 15 | 11 | +14,311 |

A lead, not proof: few days, gone by 60 minutes, and it fades when the order is counted over 2 or 5 minutes. On
28 December itself the same rule fired 9 times and 5 were right; the 62400 CE at 09:20 was followed by +138
points in half an hour. So: an alert in the app bar of every page while the half hour runs, a line on OI Live, the
sale on paper, and a log that decides (HYPOTHESES_ITM.md, last part).

    ALTAIR_DATA=<altair-data> python3 research/oi/study_itm.py                          # -> RESULTS_ITM.md
    ALTAIR_DATA=<altair-data> python3 research/oi/study_itm.py --example 2026-12-28     # one day's orders, outside the test

## What the OI is used for (2026-12-23, RESULTS_USES.md)

Smit: "how much OI is used for hedging, straddle and strangle shorters (intraday and above), and
naked new build-up". The tab's table splits every open unit once, NIFTY next to BANKNIFTY: opened
today and still open, carried from earlier days, and the sellers' mark to market.

| Use | What counts |
|---|---|
| Short straddles | A call and a put of one strike, within a step of ATM, whose OI rose in the same 15 minutes |
| Short strangles | What is left: calls at or above ATM with puts at or below it |
| Hedged with futures | What is left of that against the future's new OI, in delta units |
| Naked calls, puts, futures | What rose alone, also spreads and hedges of shares |

**A definition, not a detection.** On the recorded days no straddle seller, spread or hedger can be
told from the trades, so straddles, strangles and hedges are the most they can be and naked the
least.

`uses.py` keeps the split at each close: `oi_live.py` replays FYERS's saved minutes
(`data/store/fyers_chain`, `fyers_oi/chain`) into `data/research/oi/live/uses.json`, all of them the
first time (30 s), one session a morning after that. The strikes beyond the recorder's 100 symbols
(half of BANKNIFTY's new OI) come from FYERS's option chain, one request an index and minute
(`altair_fyers_quotes --option-chain`); without it the title says that "opened today" has only the
strikes near the money.

## Any call right 80% of the time? (2026-12-21, RESULTS_HIT80.md)

Searched step by step, intraday first (1, 5, 15, 30, 60 minutes on the 17 recorded sessions, right
or wrong on the future), then 1, 2, 3, 5, 10, 20 sessions on 2019-26: 1,746 setups (every OI,
futures, IV, VIX, price and calendar condition, follow or fade), the way round picked on the first
half, tested on the second with Holm. **None was even 80% right in the first half on 20 (intraday)
or 30 (daily) calls.** The 33 setups that were 80%+ on fewer calls were right 52% of the time
afterwards. The only call that beats chance at all: after the future jumps away from the index in
one minute, the next minute goes back 66-68% of the time, worth 4 NIFTY or 10 BANKNIFTY points a
call against a round trip of at least 13 or 32 points in STT alone.

    python3 research/oi/study_hit80.py --minutes DIR   # DIR/bars, DIR/chain_iv from altair-data

## Fresh vs squared positions (2026-12-21, RESULTS_FRESH.md)

Every traded unit has a buyer and a seller, each opening or closing, so volume V and OI change
split exactly: fresh = (V + OI change) / 2 units opened, squared = (V - OI change) / 2 units
closed. The OI live tab shows the split per strike (last 15 minutes), for calls, puts and the
future (15 minutes and today), and each group's closed units and realized profit or loss. On the
recorded sessions the day's OI change is only about 1-2% of the day's option volume (4-8% for
the futures): nearly everything traded opens and closes the same day. Which side opened is not
in the volume, so the groups still follow the net OI change by IV.

Does it sharpen the direction call? Pre-registered (`HYPOTHESES_FRESH.md`), 500 setups
(volume-checked build-ups, fresh put vs call building, the live rule with volume checks) at
1-60 minutes: none holds 80%, none beats chance on its own, and against their twins without
volume they were right 50% of the time against 50%. The sign test across the pairs scrapes
under 0.05 (99 ahead, 72 behind), but the pairs share the same minutes and the gain is about 0.2
points, so it is not usable.
