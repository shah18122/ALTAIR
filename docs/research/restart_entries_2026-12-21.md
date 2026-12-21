# Paper entries made because the engine restarted (2026-12-21)

Question: did the 12-21 10:45 IST restart of `altair_live_engine` make the
paper models open positions twice?

## Answer

No position was opened twice. The journal resume works: every model that held
a position kept it (Strangle 80% "Resumed at 10:46", every straddle
"Resumed at 15:02" after the second restart).

The restart did cause **new entries that the rules would not have made**:

1. **IV >= RV straddles and strangles.** Minute bars live only in memory. A
   restarted engine has bars from the restart on, so "realised vol so far"
   reads near zero and the RV forecast collapses to HAR for the rest of the day.
   At 10:45 BANKNIFTY's intraday vol read **0.00**: RV forecast 13.33 vs IV
   15.76, so all six BANKNIFTY IV >= RV models sold at once. With the full
   day's bars (09:15 on) the forecast is **18.4**: no sale. At 12:02 NIFTY read
   10.19 vs IV 10.20 and sold; from the full day it is **13.7**: no sale.
2. **OHL** ran its 09:15 open check at 10:45 and sold NIFTY on a move made
   90 minutes earlier (same thing on 12-08 at 10:10).
3. **Desk trader** had already decided "no trade" at 10:30; the restart made the
   10:30 call again at 10:46 and sold, on OHL's late vote.

## Fix (live engine)

- `bars_cover_open()` (live/models.hpp): an IV >= RV model sells only when
  today's index bars reach back to 09:20. A run started later says
  "this run started mid-session ... no sale" and sells nothing that day.
- OHL enters only up to 09:20; a later check still reads the open and resumes
  (stop + trail) a position it already holds.
- Desk trader makes no call when it starts after 10:35.
- Strangle 80%: a restart after its legs were bought back (stop) does not sell again.

Tests: straddle started at 10:45 sells nothing; OHL started at 10:45 enters
nothing; desk started at 10:45 makes no call. All 262 non-desktop tests pass.

## Ledger impact (raw data untouched)

Every round trip opened by such an entry, from `altair-data/paper` 11-01..12-21
(NIFTY and BANKNIFTY only): `restart_entries_2026-12-21.csv`.

| Day | Legs | Gross | Net | Engine runs started |
|---|---|---|---|---|
| 12-07 | 20 | -3,668 | -5,357 | 11:49 (feed fixed that day) |
| 12-08 | 9 opened, never closed | -6,417 marked at 15:19 | n/a | 10:10, stopped 14:00 |
| 12-09 | 20 | +9,508 | +7,786 | 10:23, 12:51 |
| 12-21 | 22 | +7,081 | +3,751 | 09:15, 10:45, 15:02 |
| **Total (closed)** | **62** | **+12,921** | **+6,180** | |

Ledger net with and without these trades:

| Day | All models | Without | Option sellers + OHL + Desk | Without |
|---|---|---|---|---|
| 12-07 | -11,789 | -6,433 | -7,647 | -2,290 |
| 12-09 | -2,835 | -10,620 | +12,106 | +4,320 |
| 12-21 | +2,839 | -912 | +9,042 | +5,290 |

The restart entries happened to make money overall (+6.2k net, mostly 12-09),
but they are not the rules' trades: they must not count toward judging the
IV >= RV models (the S1 forward test included).
