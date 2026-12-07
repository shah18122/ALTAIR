# Quant model study: pre-registration

Asked 2026-12-04 (Smit's 42-item list; this study covers items 1, 2, 4, 6-12,
14-21, 23, 24, 31, 36-42 and checks 22). Written and committed **before the
first run**. Nothing here is changed after a result is seen; any change goes in
a dated section at the bottom and applies only to new data.

Nothing in this study sends an order or joins paper trading. A model can be
proposed for the scoreboard (`research/scoreboard/RULES.md`) only if it passes
the rules below.

## Data (FYERS only, docs/DATA_POLICY.md)

From the altair-data repo `merged/` tree, **rows with `source == fyers` only**
(the TradingView and Drive rows are dropped):

- NIFTY, BANKNIFTY spot daily (2005+), 5-minute (2018+); INDIA VIX daily (2010+).
- 34 NSE stocks daily (`research/flows/fyers_daily`).
- Recorded FYERS option chains `chain_iv/` (7 sessions, Nov 2026): descriptive only.

**Dev** = everything up to 2022-12-31. **Holdout** = 2023-01-01 to the last
FYERS day (2026-11-11). Holdout is scored once, after the dev run is final.
All fits are walk-forward (only data before the forecast day).

## Family A: volatility forecasts (the one thing that has shown skill)

Target: next session's variance = sum of squared 5-minute log returns
(09:15-15:30) + squared overnight return. NIFTY and BANKNIFTY, forecasts from
2018-07 (dev) and 2023-01 (holdout). Refit every 21 sessions, expanding window.

Baseline: **HAR-RV** (log, daily/weekly/monthly RV), the current champion.

| Id | Model | List item |
|---|---|---|
| A1 | GARCH(1,1), Gaussian MLE by BFGS | 24, 40 |
| A2 | GJR-GARCH(1,1), Gaussian MLE by BFGS | 10, 24, 40 |
| A3 | GJR-GARCH(1,1) with Student-t errors (fat tails vs the bell curve) | 4, 10 |
| A4 | HAR + log VIX | |
| A5 | HAR-J: HAR + bipower variation and jump part (BNS jumps; Poisson jump count) | 20, 21 |
| A6 | Merton jump-diffusion fitted by MLE on 500 days: sigma^2 + lambda(mu_j^2 + delta^2) | 21, 18, 17 |
| A7 | Kalman filter, local level on log RV (noise variances by MLE) | 31 |
| A8 | 2-state Gaussian HMM on daily returns (Baum-Welch), regime-weighted variance | 14 |
| A9 | HAR + Hurst exponent (DFA, 250 days) | 19 |
| A10 | XGBoost on the HAR features + VIX + jumps + Hurst (log target) | 36 |
| A11 | CatBoost, same features | 36 |
| A12 | Random forest, same features | 36 |
| A13 | Attention model (one-head transformer over the last 22 days of features), trained by mini-batch SGD/Adam | 38, 41 |

Loss: **QLIKE** (primary). Test: Diebold-Mariano on the QLIKE difference vs
HAR, Newey-West 5 lags. 13 models x 2 indices = 26 tests, **Holm** corrected.

**PASS** (all): dev mean QLIKE < HAR; holdout mean QLIKE < HAR; holdout Holm
p < 0.05; holdout better than HAR in each half of the holdout.

## Family B: daily direction signals (expected to fail; the audit found no price edge)

NIFTY and BANKNIFTY. Signal known at close t; trade the next session open to
close (no overnight); cost 4 bp round trip. Walk-forward, yearly refit,
first train 2006-2009, so dev trades 2010-2022.

| Id | Signal | List item |
|---|---|---|
| B1 | Logistic regression (gradient descent) on returns 1/5/20 d, RV, VIX change, weekday | 36, 41 |
| B2 | Random forest | 36 |
| B3 | XGBoost | 36 |
| B4 | CatBoost | 36 |
| B5 | XGBoost, flat on days an isolation forest calls anomalous | 36 |
| B6 | Kalman local-linear-trend slope sign | 31 |
| B7 | HMM regime: long in the high-mean state, short in the low | 14 |
| B8 | Hurst switch: momentum if H > 0.55, reversal if H < 0.45, else flat | 19 |
| B9 | **Convergence** trade: fade the 20-day z-score (|z| > 1) | 2 |
| B10 | **Non-convergence** trade: follow a 20-day breakout | 2 |
| B11 | Fourier: extrapolate the dominant cycle of the last 128 days | 23 |
| B12 | Attention model sign | 38 |

24 trials. **PASS** (all): dev net Sharpe > 0; holdout net Sharpe > 0;
**Deflated Sharpe** (Bailey and Lopez de Prado, N = 24 trials, holdout) > 0.95;
Holm-corrected holdout t-test p < 0.05. Also reported: **PBO** by CSCV
(16 blocks) on the dev matrix; above 0.5 means the in-sample winner is
more likely than not to be below median out of sample (item 12).

## Family C: option selling, sizing and tails (proxy, cannot be validated)

FYERS serves no expired option contracts, so this uses a **proxy**: sell a
1-day NIFTY ATM straddle at close priced at INDIA VIX
(premium = 0.8 S sigma sqrt(1/252)), bought back at the next close, cost 3 % of
premium. Labelled PROXY everywhere; it is not a backtest of real fills.

- C0 sell every day. C1 sell when VIX >= HAR forecast (the S1 rule). C2-Cn the
  same rule with each Family A model that PASSES (none -> none run).
- Sizing (item 6): fixed 1 unit vs **half Kelly** (walk-forward mean/variance)
  vs vol target; report growth, max drawdown, CVaR 99 %.
- **Stress test** (item 8): the worst FYERS days (2008-10, 2016-11-09,
  2020-03, 2024-06-04) and synthetic gaps of -10/-7/-5/+5 % with VIX x2,
  on the sized position.
- Bell curve (item 4): tail probabilities under normal, Student-t (MLE) and
  the empirical distribution.
- **Risk-neutral vs real-world crash probability** (item 39): P(5-day drop
  > 5 %) from VIX (lognormal), from the recorded chain (Breeden-Litzenberger),
  and from GJR-t; descriptive.

## Family D: portfolios on the 34 FYERS stocks (descriptive, outside the option mandate)

Monthly rebalance, long only, 20 bp per unit turnover, walk-forward on 252-day
covariance (Ledoit-Wolf shrinkage). Baseline: equal weight.
D1 minimum variance, D2 **efficient frontier** max-Sharpe (tangency), D3
**Black-Litterman** (equal-weight prior, 12-1 momentum views), D4 PCA:
equal risk across the first 3 components. Each portfolio's monthly return
regressed on a **Carhart-style** model: market (NIFTY), size proxy (traded
value, no market cap in FYERS), value (**not available**: no book values in
FYERS), momentum (12-1). PASS: holdout Sharpe > equal weight with
Ledoit-Wolf Sharpe-difference test p < 0.05 (Holm over 4). Survivorship bias
(today's stocks) is stated, not fixed.

## Family E: tests of the maths behind the models (descriptive, no trading)

- Bell curve: Jarque-Bera, kurtosis by timeframe (1m to 1d).
- Brownian motion / random walk: Lo-MacKinlay variance ratio (2, 5, 10, 20).
- Ito's lemma: E[log return] vs E[simple return] - sigma^2/2 (volatility drag).
- Mandelbrot: Hurst by R/S and DFA, multifractal width (MF-DFA q in -4..4).
- Poisson: BNS jump counts per month, dispersion test (Poisson vs clustered).
- Fourier: periodogram, Fisher g-test for a hidden cycle.
- Chaos: BDS test on GJR-standardised residuals; largest Lyapunov exponent (Rosenstein).
- Topology: persistent homology (H1 L1 norm, Gidea-Katz) of NIFTY/BANKNIFTY/VIX
  returns before the 2020 crash.
- Optimisation (items 40-42): the GJR likelihood by BFGS, Nelder-Mead,
  gradient descent and SGD: log-likelihood, iterations, converged or not.
- Bachelier vs Black-76 (item 38): how flat each model's implied vol is
  across strikes on the recorded chains.
- Yield curve (item 16): FYERS has no government bond curve; the
  option-parity carry by expiry is computed where the chain has spot.

Items with no sensible use here are stated as such in the results (knot
theory, category theory, group theory, hyperbolic and differential geometry).

Seeds: 20261204. Code: `research/quant/`. Results: `research/quant/RESULTS.md`.

## Addendum 2026-12-07: Hawkes process (Smit, "and hawkes process?")

Written before the first Hawkes run. Same data, dev/holdout split and FYERS-only rule.
(`models/hawkes.hpp` exists and feeds the forecast curriculum; it was never tested alone.)

**Events.** A 5-minute bar is a "big move" when |r| > 4 x the median |r| of the
same time-of-day slot over the previous 40 sessions (causal). Clock = trading
minutes, overnight gaps removed. NIFTY and BANKNIFTY spot, 2018+.

- **H1 (is it self-exciting?)** Exponential Hawkes, MLE by BFGS, fitted on dev
  events. Compared with a constant-rate Poisson and a time-of-day Poisson on the
  **holdout log-likelihood** of the events. Descriptive: reported, not traded.
- **H2 (daily vol).** HAR + log Hawkes intensity at the close (params refit
  every 21 sessions on data before), next-session variance, the Family A
  procedure: QLIKE vs HAR, Diebold-Mariano, the Family A pass rule.
- **H3 (next hour).** Variance of the next 12 bars, forecast at each bar from
  10:15 to 14:25. Baseline: log-linear on the last 12 bars' RV, today's RV so
  far and yesterday's RV. Candidate: baseline + log Hawkes intensity. Same
  pass rule (DM on QLIKE with Newey-West 12 lags).

Holm over the 4 forecasting tests (H2, H3 x 2 indices).
