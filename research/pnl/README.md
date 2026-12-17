# Note (2026-12-17): NYKAA rows were removed from results/ (no longer traded). Figures below that mention NYKAA predate that.

# Paper P&L breakdown, 2026-11-27

Smit: "hit rate is the same but PnL is dipping; break it down before changing
models." `paper_breakdown.py` reads the engine's paper round trips from the
daily logs in altair-data. **The newest pushed log is 2026-11-12**: the server
has been offline and the 15:47 push has not run since, so anything after 12 Nov
is not in this table.

Run: `python research/pnl/paper_breakdown.py ../altair-data/logs --bars ../altair-data/merged/spot/banknifty/5m/clean.csv.gz`

## 4-12 Nov 2026 (5 sessions, 2,779 round trips, net Rs -1,65,706)

| Group | Trades | Hit | Avg win | Avg loss | Gross | Costs | Net |
|---|---|---|---|---|---|---|---|
| OBI A-D futures, NYKAA | 68 | 7-18% | 656-1,667 | -1,436 to -3,146 | -71,563 | 51,605 | **-1,23,168** |
| OBI option-sell + quoter + diffusion, NYKAA/BNF | 105 | 0-50% | | | -36,660 | 10,348 | -47,008 |
| OHL (stock futures) | 33 | 39% | 6,336 | -4,304 | +11,506 | 15,209 | -3,703 |
| Strangle 80% stop2x (NIFTY, BNF) | 8 | | | | -11,348 | 594 | -11,941 |
| Straddles / strangles without stops (9 models) | 34 | 33-75% | | | +17,689 | 2,708 | +14,981 |
| Cross-exchange arbitrage | 2,531 | 93% | 10 | -95 | +45,958 | 40,826 | +5,132 |

What it says:

1. **The loss is one family, not a slow payoff decay.** OBI (futures and
   options) loses Rs 1.70 lakh, more than the whole Rs 1.66 lakh; OBI futures
   on NYKAA alone is 74%. Its gross is already negative (hit 7-18%, losses
   twice the wins), and costs of about Rs 760 a trade (6 bp of a Rs 12.6 lakh
   lot) nearly double it.
   NYKAA was dropped from OBI on 12 Nov (UI reorg), so this should stop.
2. **Stops on short options lose.** "Premium doubled" stop: 2 exits, Rs -15,937;
   the same strangles without the stop made money. Matches the 2026-10-25 study
   (stops hurt every variant).
3. **Cross-exchange arbitrage is a cost artefact.** Rs 2 a trade net, and
   brokerage is not priced (`[broker.fyers] configured = false` in
   config/charges.toml). At FYERS's published Rs 20 or 0.03% an order it is
   **Rs -16,953**. Same direction for every model, small for the rest.
4. **Long vs short:** OHL longs +21,795 (9), shorts -25,497 (24). Too few to
   call a short bias, but OHL mostly shorted.
5. **Trending vs ranging:** all 4 sessions with bars were ranging (efficiency
   ratio < 0.35), so there is no trending day to compare yet.
6. **Feature drift:** OBI thresholds were never fitted on a training period
   (docs/MODEL_AUDIT.md: "thresholds unswept"), so there is no training
   distribution to drift from.

## Assumption checks

| Item | Finding |
|---|---|
| Lot sizes | From the instrument master each day (NIFTY 65, BANKNIFTY 30, NYKAA 3,125 in the trades). No literals. |
| Expiry days | From the master (NIFTY weekly 9 Nov moved to Monday for the 10 Nov holiday, read correctly). No weekday hard-coded. |
| STT | Post-Budget-2026 schedule from 2026-04-01: futures 0.05% sell, options 0.15% of premium sell. `last_verified` is the owner's instruction, not a circular check. |
| Brokerage | **Missing** (see 3). Set `[broker.fyers]` to the real plan. |
| Timestamps | Live paper fills act on ticks in **receive** order, which is right: a fill can only use what has arrived. The recorder keeps the exchange time on prints (`exch_time`, flag `exch_time_is_recv` when FYERS sends none); books/quotes carry receive time. `research/signals/obi_study.py` grids on receive time, so no cross-symbol lookahead. Sorting several symbols by exchange time would be the lookahead. |
| Paper vs tape fills | Checked for 13 Nov, see below. Fills are at the touch and the timing order is clean, apart from 3 passive OBI NIFTY fills that are timed before their decision. |

## Update 2026-12-07: 13 Nov to 4 Dec (server logs, read-only pull)

The engine traded on only 5 days after 12 Nov; the recorder has no tapes for
24-30 Nov or 2-7 Dec, and the feed had no ticks after 16 Nov (another thread
is fixing that). The server still runs b42703d (18 Nov main).

| Day | Round trips | Net Rs | What drove it |
|---|---|---|---|
| 13 Nov | 112-124 | +42,951 | Option sellers +43k (every straddle/strangle green), stat-arb EICHERMOT +15.9k; OBI quoter NIFTY/BNF -6.8k, OHL -5.6k, diffusion -1.4k |
| 18 Nov | 6 | -10,965 | NIFTY "straddle" sold the **23300** strike with NIFTY near 25,100: a deep in-the-money call at 1,901 plus a 2.15 put. That is not an ATM straddle; the ATM pick used a stale or wrong spot (the feed broke on 16 Nov). |
| 23 Nov | 1 | -39,488 | Pairs BANKNIFTY/NIFTY short BNF future closed on the **expiry roll** at 62,680 vs 61,400 entry. One leg only in the log. |
| 1 Dec | 5 | +3,518 | OHL: two trailing-stop wins (+25.5k), three stops/square-off (-22k) |

Read with the 4-12 Nov table: the dips are **specific failures, not a falling
edge**. OBI on NYKAA (fixed by dropping NYKAA), a strike chosen off a broken
feed, and a pairs roll booked as a loss. The no-stop option sellers stayed
positive except on the bad-strike day.

To fix (not done here, they touch live models):
1. Straddle/strangle sellers: refuse to sell when the spot is stale (no tick
   in N seconds) or when the chosen strike is more than ~1% from spot.
2. Pairs BANKNIFTY/NIFTY: roll both legs together and book the roll as a
   transfer, not a realised P&L, or check why only one leg was closed.
3. Price brokerage in `config/charges.toml` (`[broker.fyers]`).

## Paper fills against the recorded tape, 13 Nov 2026

This was run on the server under nice/ionice. The decoded tape had 5.3M trades,
19.9M quotes and 5.7M books, with no gaps by sequence. All 227 paper fills
(fills.csv, matched one to one to journal.csv) were compared with the
recorder's best bid/ask at the fill time and 1 s later.
Summary CSV: `results/fill_check_2026-11-13.csv`.

| Check | Result |
|---|---|
| Price vs touch | 104 of 227 at the touch they cross. 34 at the far touch, 30 of them resting quotes at their own touch (as designed). Of the 89 inside, through or better than far, 77 equal the crossed touch within a median ~2 ms, so it is a clock offset between engine and recorder, not an off-market price. About 8 match no touch within ±2 s. |
| Slippage vs mid | All fills: +0.34 Rs a unit, +0.6 bp. Option sellers pay 11-26 bp (half the spread on cheap options); Strangle 16d NIFTY pays 70 bp on a Rs 37 option. OBI NIFTY (-8 bp) and Diffusion (-17 bp) come in below mid because their passive sells fill at the ask. |
| Resting (passive) fills | 47 in all (OBI NIFTY 41, OBI BNF 4, Straddle timed BNF 2), with a mean wait of 1.9 s. 22 had a print trading through the price while the order rested and 9 had a print at the price; the rest filled on the quote crossing (the queue model), with no print through. That is optimistic. |
| Lookahead (book) | 0 fills used a book whose feed time is after the fill. |
| Lookahead (decision) | **3 OBI quoter NIFTY passive fills are timed 0.2-0.5 s before their decision** (11:38:45 25050PE, 11:49:19 25250CE, 12:09:48 25000PE). There is an ordering bug in the passive fill path. |

What it means: the paper P&L is not inflated by off-market prices or by
book lookahead. The two soft spots are the passive OBI fills (half have no
print through, plus the 3 timing errors) and the option sellers' spread
cost, which is real and already in the P&L.
