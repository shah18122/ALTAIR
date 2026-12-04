# Results: statistical upgrade of the bank pairs model

Pre-registration: [HYPOTHESES.md](HYPOTHESES.md) (commit 737f82b, before any run). Script:
`pairs_stats.py --daily <altair-data>/research/flows/fyers_daily` (FYERS daily candles,
2015-01-01 .. 2026-11-12). Net of 10 bp a trade. Monthly t uses entry-month averages.

| Rule | Split | Trades | Net bp/trade | Win | Monthly t |
|---|---|---|---|---|---|
| O (live, z on log ratio) | dev 2016-22 | 730 | **+30.4** | 65 % | 2.51 |
| O | holdout 2023 | 113 | **+53.1** | 75 % | 3.11 |
| O | post 2024-26 | 290 | **-62.7** | 56 % | -2.25 |
| N (EG + Kalman + OU + z) | dev | 41 | +22.5 | 56 % | 0.31 |
| N | holdout 2023 | 1 | -24.7 | 0 % | - |
| N | post | 8 | -16.0 | 50 % | -0.13 |
| N one day late | dev | 41 | -5.7 | | |

## Decision: KEEP O as the paper model

N fails every part of the bar: 2023 net and t below O's, dev net below O's, and entering a day
late turns it negative. The gates are the reason: on 250 daily closes the five banks almost never
pass Engle-Granger at 10 % together with an OU half-life of 1-20 days, so N trades about six
times a year across all ten pairs (1 trade in 2023). Leak check: caught.

N still runs in the live engine as a **shadow** (no orders): each morning a row "A/B N" with
action `SHADOW ...` in `data/live/pair_trading/decisions.csv`, and every live decision's reason
now carries N's statistics (EG t vs critical, Kalman beta, OU half-life, N's z).

## Exploratory (not part of the decision)

| Piece added to O alone | dev bp (t) | 2023 bp (t) | post bp (t) |
|---|---|---|---|
| + Engle-Granger gate | +58.9 (1.44), 164 trades | +115 (1.50), 6 | -15.6 (-1.10), 36 |
| + Kalman hedge ratio | +38.5 (2.25), 649 | +40.4 (2.36), 101 | -24.4 (-0.99), 293 |
| + OU mean/sd for z | +14.9 (0.17), 156 | +113 (7.81), 21 | -65.1 (-1.96), 56 |

## The warning in this study: O has lost money since 2024

O by entry year (bp/trade): 2016 +25, 2017 +121, 2018 +17, 2019 +5, 2020 +65, 2021 -3,
2022 -15, 2023 +53, **2024 -48, 2025 -89, 2026 -52**. The pairs with INDUSINDBK lose
-118 to -158 bp a trade since 2024 (its 2025 accounting shock); the other six pairs are about
-10 bp. The Kalman and EG versions lose less after 2024 but are not positive either.

This was not visible in the earlier Drive study (2020, 2022, 2023 only). The live paper model is
unchanged (the pre-registered bar decides only O vs N), but a forward test that judges O after
~30 paper trades should expect it to fail, and removing INDUSINDBK would be a new, separately
pre-registered study, not a tweak to this one.
