# OBI option-sell: which stop-loss? (pre-registered 2026-12-07, before any result)

Asked by Smit, 2026-12-07: re-run the OBI option-selling backtest and check whether a
fixed Rs 1,000 stop a trade, or some other stop, is best.

## What is replayed

`altair_tune --strategy obistop --dry-run` on every FYERS session tape the recorder
holds (`data/store/tapes`, `data/live/tapes`): the live engine's own code, tick by tick,
5-level books, the paper book's queue model for the resting sale, expenses from
`config/charges.toml`. Rules are today's main (5ed57a8+): option-sell only (never buys an
option), naked single leg, a same-strike signal continues the trade, the strike chosen by
bid IV >= RV forecast up to 3 strikes further out where the vol surface is available, and
the option premium cost gate. Trade types A, B, C, D; one lot.

Primary: BANKNIFTY (the main OBI subscription). Secondary, reported only, never used to
choose: NIFTY. SIM tapes are left out. Days whose fills cannot be priced are left out.

## The candidates (7, fixed now; nothing is added after the results)

| id | exit on top of the time stop, reversal (A/B), 15:20 square-off, Rs 5,000/day limit |
|---|---|
| S0 | today: premium up 25% or Rs 2,000 loss a trade (after expenses) |
| S1 | Smit's: Rs 1,000 loss a trade (after expenses), no premium stop |
| S2 | no price stop at all |
| S3 | premium up 50% (1.5x the sale price) |
| S4 | premium up 100% (2x) |
| S5 | volatility-scaled: the future moves against the view by 2 x its 5-minute sigma (the day's 1-minute moves, from the 10th minute) |
| S6 | time stop 2 minutes instead of 5, no price stop |

## How the winner is chosen (fixed now)

Pool the four trade types: one daily net series per candidate (BANKNIFTY).

1. Report per candidate: trades, pooled net, net a trade, hit rate, worst trade, worst
   day, max drawdown of the daily net.
2. A candidate BEATS S0 only if all hold: pooled net above S0's; better than S0 on more
   than half the days; a paired bootstrap of daily differences gives P(diff > 0) >= 0.90;
   and the PBO (CSCV over days, all 7 candidates) is below 0.5.
3. If none beats S0: recommend the candidate with the smallest worst trade among those
   whose pooled net is within one bootstrap standard error of the best. (Risk first: with
   no proven edge, cap the tail.)
4. OBI option selling is called PROFITABLE only if the chosen candidate's daily Sharpe
   has a Deflated Sharpe Ratio >= 0.95 with N = 7 trials. Otherwise it stays paper.

## Known limits, stated before

* Few days. Complete FYERS sessions are roughly 4-13 Nov 2026 (feed dead 16 Nov-4 Dec),
  plus 7 Dec onward on the 100-symbol cap. Fewer than 10 days cannot prove a stop; the
  result says which stop did least damage on these days, not which will.
* All of those days were range-bound; stops matter most on trend days, which are missing.
* Queue fills of the resting sale are modelled, not observed.
