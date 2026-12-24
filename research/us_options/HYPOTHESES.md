# US index options short-premium test: pre-registration (locked 2026-12-24 IST, before any data is seen)

Data: London Strategic Edge free key (US options, OPRA-derived, IV + Greeks; underlying candles).
Underlyings: SPX (if present), SPY, QQQ. Period: whatever the free key gives (target 2016-01 .. 2026-12).
Split: dev = first 70% of trading days, holdout = last 30%. Rules chosen on dev only; holdout run ONCE.

Sell-only (Smit's rule: never buy options; stop-outs are buy-to-close, allowed).

Strategies (the only trials; total trial count N is reported and used in DSR):
A. Same-day (0DTE) ATM straddle: sell at 10:00 ET at strike nearest spot, close at 15:55 ET. Days with a same-day expiry only.
B. A gated by forecast IV >= forecast RV: ATM straddle IV at entry vs HAR-RV forecast of the remaining session (fit on dev).
C. Same-day 1-sd strangle (strikes at +-1 sd of expected move from ATM IV), entry/exit as A.
D. Weekly/next-expiry ATM straddle with HAR gate (as NSE S1): sell at 10:00 ET when IV >= HAR RV forecast, hold to expiry close.
Stop variants for A-C: none, 2x premium stop (buy to close). => trials: A x2, B x2, C x2, D x1 = 7 per underlying.

Fills: sell at bid / buy at ask when quotes exist; if only trades, trade price with half the median quoted spread of that strike bucket as penalty; if no spread info, 1 tick + 0.5% of premium penalty (flagged).
Costs: IBKR-like USD 0.65/contract commission + exchange/regulatory fees ~USD 0.10/contract; SPX index fees included where known.
Size: 1 contract (x100). P&L in USD.

Pass rule (all must hold, holdout only): net P&L > 0; DSR >= 0.95 with N trials; at least 100 holdout trades; worst holdout month reported; max drawdown < 50% of total net.
Report: every trade (date, strikes, entry/exit prices, gross, costs, net), by-year table, dev vs holdout.
Nothing is traded live from this; a pass only earns a paper node.
