# US-listed ETF options short premium: pre-registration 2 (locked 2026-12-24 IST, before any of this data is read)

Separate from PREREG.md (SPY/SPX/QQQ), which is unchanged.

Underlyings (11): IWM, DIA (US indices); GLD, SLV, USO, TLT (commodities, bonds);
EWJ (Japan), EWG (Germany), FXI (China), EEM (emerging), EWZ (Brazil).
Data: London Strategic Edge free key, 2016-12-27 .. 2026-12-23. Split: same dev/holdout date as PREREG.md
(70% of SPY trading days). Parameters fit on dev only; holdout run once.

Sell-only. Expiry used: the nearest listed expiry strictly after the entry day (weekly where listed, else monthly).
Strike: nearest listed strike to spot at 10:00 ET.
Strategies (3 per underlying, N = 33 trials):
E. Next-expiry ATM straddle, sold 10:00 ET when implied variance to expiry (straddle/0.8/S)^2 >= HAR forecast
   (rest-of-day + daily-variance HAR x sessions to expiry, fit on dev), held to expiry close (intrinsic). One position at a time.
F. Same gate and holding, 1-sd strangle (strikes outside spot +- straddle/0.8, nearest listed).
G. E without the gate (sell every time flat): the baseline.

Fills/costs: no quotes in the data, so each leg pays 1 tick (0.01) + 0.5% of premium per side; USD 0.75/contract/side.
Pass (holdout only): net > 0, Deflated Sharpe >= 0.95 with N = 33, >= 60 holdout trades, max drawdown < 50% of holdout net.
Report every trade, by-year, dev vs holdout. A pass earns paper trading only.
