# US index options short premium (London Strategic Edge data)

Pre-registered test of ALTAIR's one lead (selling index option premium) on
SPY, SPX (SPXW) and QQQ, 2016-12-27 .. 2026-12-23. Rules: HYPOTHESES.md
(locked before any option data was read). Data source tag: "lse", kept apart
from FYERS.

    export LSE_KEY_FILE=~/.config/lse_key   # free key, never committed
    python study.py collect SPY SPX QQQ    # resumable; free plan = 60 calls/min
    python study.py report                 # results/RESULTS.md

The data has 1-minute trade bars per contract but no quotes, so every leg pays
1 tick + 0.5% of premium per side on top of commissions (pre-registered fallback).
