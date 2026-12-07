# Quant model study: results (2026-12-04)

Pre-registration: [HYPOTHESES.md](HYPOTHESES.md) (committed before the first
run). FYERS rows only. Dev up to 2022, holdout 2023-01-01 to 2026-11-11,
scored once. Numbers: `results/`. Per-day series (forecasts, P&L) are in the
private altair-data repo under `research/quant/`, not here.

**Verdict: nothing passes.** No new model beats the current baselines after
costs and multiple-testing correction, so nothing goes to paper or live
trading and the scoreboard is unchanged. The one near miss is HAR + INDIA VIX
for next-day volatility (7-8 % better QLIKE than HAR on both indices in
holdout, but Holm p = 0.6-0.7); that model already exists in
`altair_vol_forecast` (HAR-seasonal ridge with VIX), so nothing new to add.

## Family A: next-day volatility (QLIKE vs HAR; negative = better)

| Model | NIFTY dev | NIFTY holdout | BANKNIFTY dev | BANKNIFTY holdout | Pass |
|---|---|---|---|---|---|
| A1 GARCH(1,1), MLE by BFGS | -7.0 % | +8.3 % | -11.8 % | +7.6 % | No |
| A2 GJR-GARCH | -6.4 % | +4.1 % | -11.7 % | +7.5 % | No |
| A3 GJR-GARCH, Student-t | -5.9 % | +5.9 % | -9.7 % | +8.9 % | No |
| A4 HAR + log VIX | **-11.9 %** | **-7.6 %** | **-12.9 %** | **-7.9 %** | No (Holm p 0.72 / 0.62) |
| A5 HAR-J (jumps, Poisson count) | +3.2 % | +2.8 % | +7.2 % | +0.3 % | No |
| A6 Merton jump diffusion (MLE) | +57 % | +56 % | +70 % | +51 % | No |
| A7 Kalman local level | -12.3 % | -0.7 % | -17.4 % | -0.3 % | No |
| A8 HMM 2-state | +24 % | +14 % | +20 % | +10 % | No |
| A9 HAR + Hurst | -6.2 % | -0.2 % | -9.5 % | -0.1 % | No |
| A10 XGBoost | +25 % | -10.8 % | +38 % | -6.7 % | No (worse in dev) |
| A11 CatBoost | +28 % | -9.0 % | +41 % | -6.3 % | No (worse in dev) |
| A12 Random forest | +43 % | -8.3 % | +50 % | -4.4 % | No (worse in dev) |
| A13 Attention (1-head transformer, SGD/Adam) | unstable | +3.0 % | unstable | -1.2 % | No |

Read: GARCH-family models win the calm 2020-22 dev years and lose the
holdout; the tree models do the opposite. Neither is stable, which is what
the pass rule screens out. Merton's constant variance is just a long average.
GARCH BFGS fits flagged "not converged" in 10-25 % of refits although
Nelder-Mead reaches the same optimum (precision loss near the stationarity
edge); counts in `results/vol_fit_convergence_*.csv`.

## Family B: daily direction signals (next-session open to close, 4 bp)

All 24 trials fail (`results/signal_verdict.csv`). Best holdout Sharpe +0.05
(NIFTY random forest); best deflated Sharpe 0.017 (needs 0.95). Kalman
trend and HMM regime lose significantly after costs. **PBO = 0.49**: the
in-sample winner is a coin flip out of sample, which is what overfitting
looks like (item 12).

Convergence vs non-convergence (item 2): fading a 20-day z-score (B9) and
following a 20-day breakout (B10) both lose in holdout on both indices
(Sharpe -0.17 to -0.92). The daily index is close to a random walk, matching
the variance-ratio test below.

## Family C: option selling (PROXY, not validated: FYERS has no expired options)

1-day NIFTY ATM straddle priced at INDIA VIX, 3 % cost:

| Rule | Holdout days sold | Mean / day | Sharpe | Worst day |
|---|---|---|---|---|
| C0 sell every day | 100 % | 8.8 bp | 2.65 | -491 bp |
| C1 S1 rule (VIX^2 >= HAR forecast) | 87 % | 8.9 bp | 3.08 | -276 bp |

The S1 gate keeps the premium and halves the worst day. This only says VIX
has been above realised vol; real fills on real chains (the recorder's
60-session S1 test) decide.

**Kelly (item 6):** half Kelly on the proxy wants the 5x cap every day: 40 %
max drawdown and 10.6 % CVaR99 a day in holdout, against 9 % / 2.1 % at 1x.
Do not size by Kelly here: the proxy understates tails, and Kelly on an
understated tail is ruin. Keep 1 lot.

**Stress test (item 8)**, short ATM straddle, 1 lot, mark-to-market next day
(`results/stress_short_straddle.csv`):

| Scenario | NIFTY weekly (6 DTE) | BANKNIFTY (48 DTE) |
|---|---|---|
| 2020-03-23 (-13 %), IV x1.6 | -Rs 1.83 lakh | -Rs 1.64 lakh |
| 2008-10-24 (-12.2 %), IV x1.6 | -Rs 1.70 lakh | -Rs 1.52 lakh |
| Gap -10 %, IV x2 | -Rs 1.34 lakh | -Rs 1.37 lakh |
| Gap -5 %, IV x1.5 | -Rs 54 k | -Rs 59 k |
| IV x1.5, no move | -Rs 11 k | -Rs 40 k |

Any day of -5 % or worse breaks the Rs 50k per-model daily loss cap: the cap
cannot stop a gap, only a hedge or a wing can. That is the open decision in
the roadmap (wings vs sell-only).

**Crash probability (item 39)**, 5-day NIFTY drop > 5 %, 2026-11-11, VIX 17.6:
risk-neutral from the chain (Breeden-Litzenberger) 1.7 %, lognormal at VIX
2.0 %, real-world GJR-t simulation 0.85 %, historical frequency since 2005
3.8 % (includes 2008 and 2020). The market prices a crash at about twice what
the current-volatility model expects: that gap is the premium a seller earns.

**Bell curve (item 4):** a daily fall of 5 % or more happened on 0.44 % of
days; the normal curve says 0.0035 % (126x too rare); Student-t (MLE, 2.9
degrees of freedom) says 0.39 %. Excess kurtosis is 9-37 at every timeframe.
Use Student-t or the empirical tail, never the bell curve, for risk.

## Family D: portfolios on 33 FYERS stocks (monthly, 20 bp)

| Portfolio | Holdout Sharpe | vs equal weight | Holm p | Pass |
|---|---|---|---|---|
| Equal weight (baseline) | 0.83 | | | |
| D1 Minimum variance | 0.54 | -0.29 | 0.23 | No |
| D2 Max Sharpe (efficient frontier) | 0.44 | -0.39 | 0.12 | No |
| D3 Black-Litterman (momentum views) | 0.47 | -0.36 | 0.12 | No |
| D4 PCA, 3 components | 0.65 | -0.18 | 0.11 | No |

The Markowitz frontier (item 1) is drawn in `results/efficient_frontier.png`:
it is the hindsight frontier of the last 252 days; built forward each month
the max-Sharpe portfolio does worst, the usual estimation-error result.
Carhart-style regression (item 9): max Sharpe has alpha -6.9 % a year
(t -2.4) and loads on momentum (0.51); others have no alpha. Value (HML)
cannot be built: FYERS has no book values; size is a traded-value proxy.
Today's 33 stocks only, so survivorship bias flatters every row equally.

## Family E: tests of the maths (descriptive)

| Item | Test | Result |
|---|---|---|
| 18 Brownian motion | Lo-MacKinlay variance ratio, q = 2-20 | Random walk not rejected for NIFTY in either period or BANKNIFTY in 2023+; BANKNIFTY 2005-22 had small positive autocorrelation (VR(2) 1.10, p < 0.001) that is gone now |
| 17 Ito's lemma | log drift vs simple drift - sigma^2/2 | Matches to 0.01 % a year: drag 2.1 % (NIFTY), 3.7 % (BANKNIFTY) a year |
| 19 Mandelbrot | Hurst (DFA) of returns / of absolute returns | 0.50 / 0.81-0.90: no memory in direction, long memory in volatility; multifractal width no different from shuffled data |
| 20 Poisson | Jump days per month, dispersion | NIFTY jumps cluster (dispersion 1.86, p < 0.001), BANKNIFTY consistent with Poisson (0.99) |
| 23 Fourier | Periodogram, Fisher g | No significant cycle (p 0.13 / 0.50) |
| 23 Chaos | BDS on GJR residuals; Lyapunov exponent | Raw returns non-IID (p ~ 1e-30), GJR residuals IID (p 0.38-0.84): GARCH explains the nonlinearity, no chaos left; Lyapunov equals shuffled data |
| 23 Topology | Persistent homology (Gidea-Katz) | Correlation with next 20-day vol 0.11 vs VIX 0.61, adds nothing beyond VIX (partial -0.05); no warning before Feb 2020 |
| 40-42 Optimisers | GJR likelihood | BFGS 14 iterations, Nelder-Mead 128, same optimum; gradient descent and SGD not converged after 3000 steps. Keep BFGS (Nelder-Mead as a check) |
| 38 Bachelier | Smile flatness, NIFTY weekly | Black-76 IV is flatter across strikes than Bachelier normal vol (CV 6.2 % vs 7.0 %): Bachelier fits no better |
| 16 Yield curve | Option-parity carry by expiry | NIFTY 8.2 / 6.5 / 6.2 % at 6 / 12 / 20 days; a government bond curve is not in FYERS data |

## Items with no sensible use here

Knot theory, category theory, group theory, hyperbolic geometry and
differential geometry have no published, testable trading use on index
options that fits this data; adding them would only add trials and raise the
overfitting risk (item 12). Set theory, combinatorics and vector calculus are
already in use (the CSCV split count is combinatorial; every gradient here is
vector calculus). Complex analysis is used where it belongs: Fourier
transforms above.

## Other items

- **22 averaging down:** none. The paper book (`live/paper.hpp`
  `open_impl`) refuses a second position per model and instrument
  ("already in a position"), the straddle sells once a session, and the OBI
  trader holds one option at a time. No live code adds to a losing position.
- **37 janestreet/agent_skills:** one skill, a Socratic tutor prompt. Nothing
  for trading or this code; not used.
- **36 XGBoost etc. already in repo:** `models/gbdt.hpp`, `models/classical.hpp`
  (random forest, logistic, PCA), `models/transformer.hpp`, `analytics/garch.hpp`
  (GJR), `analytics/hmm.hpp`, `analytics/kalman.hpp`, `analytics/hurst.hpp`,
  `backtest/montecarlo.hpp` (Merton, Poisson), `risk/sizing.hpp` (Kelly),
  `risk/optimise.hpp` (frontier, Black-Litterman), `risk/stress.hpp`. This
  study scored them (Python re-implementations) on FYERS data with the same
  pass rules; CatBoost, isolation forest, Bachelier, BFGS, BDS, Lyapunov,
  persistent homology, deflated Sharpe and PBO are new here.

## Deviations from the pre-registration (stated, not hidden)

1. Volatility forecasts start when 500 training sessions exist (2020-09),
   not 2018-07: FYERS 5-minute bars begin 2018-01. Dev is 661 sessions.
2. Every volatility model's level is calibrated on its last 250 (log
   models) or 500 (GARCH/HMM/Merton) training sessions, because RV and
   close-to-close variance differ in scale. Same rule for all models.
3. VIX change is 0 before 2010 in Family B (FYERS VIX starts 2010).
4. Portfolio Sharpe difference is tested by a circular block bootstrap
   (6 months, 5000 draws), not the Ledoit-Wolf HAC formula.
5. The BANKNIFTY stress uses the 48-day expiry recorded on 11-11.

## Addendum 2026-12-07: Hawkes process

Pre-registered in the HYPOTHESES.md addendum; code `hawkes_study.py`; numbers
`results/hawkes_*.{csv,json}`. Events: 5-minute bars with |r| > 4x the slot's
40-session median (about 4.7 % of bars).

**H1, is it self-exciting? Yes, clearly.** Branching ratio 0.79 on both
indices (about 4 in 5 big moves are triggered by an earlier one), excitement
half-life about 100 minutes (NIFTY) and 120 minutes (BANKNIFTY). On the
2023-26 holdout, with parameters fitted on 2018-22, Hawkes scores -5.27 /
-5.29 log-likelihood per event against -5.58 / -5.57 for a constant-rate
Poisson and -5.59 for a time-of-day Poisson: a large gain, out of sample.
(Conservative: the Hawkes compensator counts the 3 % of clock minutes with
no valid bar. BFGS flagged "not converged" from precision loss, as with GARCH.)

**H2 / H3, does it forecast volatility beyond HAR? No.**

| Test | NIFTY dev | NIFTY holdout | BANKNIFTY dev | BANKNIFTY holdout | Pass |
|---|---|---|---|---|---|
| H2 next-day vol, HAR + Hawkes intensity | -10.5 % | -1.1 % (Holm p 0.42) | -8.1 % | -1.8 % (Holm p 0.38) | No |
| H3 next-hour vol, baseline + Hawkes intensity | +1.6 % | +0.1 % | +1.1 % | +0.3 % | No |

Read: the clustering is real, but the recent realised variance HAR and the
hourly baseline already use carries the same information, so the intensity
adds nothing to the forecast. `models/hawkes.hpp` can stay in the curriculum
as a feature; it does not earn a trading model. Trade-arrival Hawkes on ticks
(order flow) needs the recorder's tapes, which are too few sessions so far.
Deviation: H2's dev window starts 2021 (Hawkes parameters need 500 sessions
of events, then 250 rows of training).
