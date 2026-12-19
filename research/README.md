# `research/`

Ideas get tested here before they go anywhere near the trade handler. Nothing
in this folder sends an order.

| Folder | What |
|---|---|
| `papers/` | Paper intake: drop a PDF in `papers/inbox/`, it becomes a feature card ([papers/README.md](papers/README.md)) |
| `feature_card.hpp`, `replication.hpp` | The card format and the replication / promotion gate |
| `models/` | Paper replications that showed **no tradable edge** on NIFTY / BANKNIFTY: ANFIS, Manhire's action principle, Orrell's quantum oscillator and quantum walk, conditional stochastic dominance, Parabolic SAR, gamma scalping |
| `execution/` | Execution papers, checked against their own examples but not yet against our fills: Forsyth HJB, Lai alpha-signal execution, Verma VRC execution state |
| `tests/` | One test per replication; `ctest -R` by its name |
| `tools/` | Python helpers (bar ingest, feature cards, threshold workbook extract) |
| `equity/` | Pre-registered stock-data study (cross-sectional reversal and momentum, basket lead and mispricing vs BANKNIFTY/NIFTY futures, stocks in the vol forecast): all fail dev and 2023 holdout ([equity/RESULTS.md](equity/RESULTS.md)) |
| `pairs_stats/` | Pre-registered bank pairs upgrade (Engle-Granger, Ornstein-Uhlenbeck, Kalman hedge, z entry) on FYERS daily: fails vs the live z rule, runs as a no-order shadow; live rule lost money 2024-26 ([pairs_stats/RESULTS.md](pairs_stats/RESULTS.md)) |
| `quant/` | Smit's 42-item list (GARCH/GJR, HAR-J, Merton, Kalman, HMM, Hurst, XGBoost/CatBoost/RF, attention, frontier, Black-Litterman, Kelly, stress, deflated Sharpe, PBO, ...): pre-registered, nothing passes; HAR+VIX closest ([quant/RESULTS.md](quant/RESULTS.md)) |
| `s1_straddle/` | Pre-registered S1 short straddle (IV >= HAR/GARCH RV) on NSE daily F&O 2019-2026, NIFTY weekly + BANKNIFTY monthly: nothing passes; NIFTY weekly hold-to-expiry +Rs 3.5 L/lot holdout but DSR 0.51, BANKNIFTY loses ([s1_straddle/RESULTS.md](s1_straddle/RESULTS.md)) |
| `strategy/` | Pre-registered futures rules (intraday momentum, shock reversal, opening range breakout, gap fade, overnight drift) on the Drive ticks: all fail dev and 2023 holdout; S1 straddle forward-test plan ([strategy/README.md](strategy/README.md)) |

Each replication's result, and why it is here and not in production, is in
[../docs/research/research-ideas.md](../docs/research/research-ideas.md).
Paper credits are in [../docs/research/references.md](../docs/research/references.md).

The Model Atlas in the desktop still lists every one of them, with its path.
`altair_quantum_smile` and `altair_optimal_exec` are the CLIs that run the
quantum oscillator and the HJB solver on data.

To promote one: show an out-of-sample edge after costs, then move it back to
`analytics/`, `models/` or `oms/` in its own pull request.
