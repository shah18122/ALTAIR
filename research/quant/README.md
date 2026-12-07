# `research/quant/`: Smit's 42-item model list, tested

Pre-registered in [HYPOTHESES.md](HYPOTHESES.md); results in [RESULTS.md](RESULTS.md).
Nothing here sends an order. FYERS rows only (`docs/DATA_POLICY.md`).

| File | What |
|---|---|
| `common.py` | FYERS loaders (altair-data `merged/`), RV/bipower/jump stats, QLIKE, Newey-West, Holm, deflated Sharpe, PBO (CSCV) |
| `models_vol.py` | GARCH / GJR / GJR-t (MLE), Merton jump diffusion (MLE), Kalman, Baum-Welch HMM, DFA Hurst, numpy attention model |
| `vol_study.py`, `score_vol.py` | Family A: next-day volatility, walk-forward, vs HAR |
| `signal_study.py` | Family B: 12 direction signals x 2 indices, deflated Sharpe, PBO |
| `option_proxy.py` | Family C: straddle proxy, Kelly sizing, stress tests, crash probability, Bachelier, carry curve |
| `portfolio.py` | Family D: efficient frontier, min variance, Black-Litterman, PCA, Carhart-style |
| `hawkes_study.py` | Hawkes process on big 5-minute moves: self-excitation test, daily and next-hour vol vs HAR |
| `descriptive.py` | Family E: bell curve, variance ratio, Ito drag, fractals, Poisson, Fourier, BDS/Lyapunov, topology, optimisers |

Run (about 25 minutes on 4 cores; needs `scipy scikit-learn xgboost catboost statsmodels ripser matplotlib`):

    ALTAIR_DATA=/path/to/altair-data python3 vol_study.py && python3 score_vol.py
    python3 signal_study.py; python3 portfolio.py; python3 descriptive.py; python3 option_proxy.py

`ALTAIR_DATA` defaults to `../../../altair-data`. Per-day outputs
(`vol_forecasts_*.csv.gz`, `signal_daily_pnl.csv.gz`, `tda_norm.csv`) are
git-ignored here and kept in the private altair-data repo.
