# Scoreboard promotion rules (pre-registered)

Committed 2026-12-04, before the first scoreboard run. Roadmap Phase 2
(`docs/ROADMAP.md`). Changing a number here needs a new dated section below,
never an edit, and it applies only to data recorded after that date.

## Statuses

| Status | Meaning | Can trade |
|---|---|---|
| FAILED | Failed its pre-registered test after costs | Paper only |
| TESTING | Test running or not enough data yet | Paper only |
| PAPER-PASS | Passed the forward paper test below | Paper; LIVE on Smit's switch |
| LIVE | Smit switched it LIVE (on in `data/live_trading.json`), 1 lot | Yes |

Each model starts at the status in `models.csv` (from the studies, roadmap
section 6). A model that starts FAILED stays FAILED until a new,
pre-registered version passes; its paper trades are still scored and shown.

## Forward paper test (TESTING -> PAPER-PASS or FAILED)

Scored on the live engine's paper ledger (`data/live/paper/trades.csv`),
real-market rows only (`source` LIVE; simulator rows are left out).

1. **Enough data:** at least 100 round trips **or** at least 40 sessions with
   a trade. Before that the model stays TESTING ("too few to judge").
2. **Costs:** the ledger's net (charges from `config/charges.toml`) minus a
   brokerage estimate of Rs 20 per executed order (two a round trip; for
   futures the lower of Rs 20 and 0.03 % of the order value). The brokerage
   estimate goes away once a FYERS contract note fills `[broker.fyers]`.
3. **Pass**, all of:
   - net per round trip > 0;
   - session-level t >= 2 (mean of daily net / its standard error);
   - the net of each third of the trades (in time order) > 0;
   - the mean net per trade is above the 95th percentile of 2,000 random-sign
     placebos (each trade's net with a random sign; seed 20261204).
4. **Fail:** enough data and any of 3 not met -> FAILED.

Sessions, not trades, are the sample for t: trades in one session are
correlated.

## What the scoreboard writes

`data/live/scoreboard.csv` (the desktop reads it) and
`data/store/runs/<day>/scoreboard.csv` (pushed to altair-data as
`scoreboard/<day>.csv`), one row per model, every night after the trades step
of `ops/linux/nightly.py`.
