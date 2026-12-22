# Black-Scholes vs Black-76 on recorded NIFTY / BANKNIFTY chains (2026-12-22)

Code model_choice.py; data altair-data chain_iv + bars, 26 sessions 2026-11-04 .. 12-21, bid/ask
MIDS only (rows priced from a last trade dropped). Strikes within 4% of the forward. Rate 5.57%
(analytics/inr_rate.hpp). Black-Scholes on spot = Black-76 on S e^{(r-q)T}, so the test is which
forward prices the chain: spot with q = 0 ("spot0", plain Black-Scholes), the future (same expiry,
or the next one carried back), or the put-call-parity forward (ALTAIR today).

## A. Put-call parity residual on the strikes NOT used to fit the forward (rupees, median |res|)
| | spot0 (BSM) | future | parity forward |
|---|---|---|---|
| NIFTY weekly (no future of that expiry), 18 days | 16.9 | 13.8 | **1.0** |
| NIFTY monthly (future of same expiry), 7 days | 24.1 | 7.4 | **1.6** |
| BANKNIFTY monthly (same-expiry future), 18 days | 126.5 | 19.8 | **4.9** |
| BANKNIFTY next monthly (no future recorded) | 84.4 | n/a | 128.9 |

## B. Next-minute repricing error (IV from t, forward at t+1), rupees RMSE / MAE
| | no change | spot0 | future | parity |
|---|---|---|---|---|
| NIFTY weekly | 5.30 / 3.42 | 2.51 / 1.53 | 3.70 / 2.39 | **1.81 / 0.83** |
| NIFTY monthly | 5.37 / 3.65 | 2.37 / 1.58 | 3.30 / 2.20 | **1.59 / 0.87** |
| BANKNIFTY monthly | 15.25 / 9.78 | 10.29 / 5.62 | 12.87 / 8.03 | **9.36 / 3.98** |
Parity forward wins on every one of the 18 + 7 + 18 days. Caveat: the parity forward at t+1 comes
from option mids at t+1, so part of its win in B is mechanical; test A (other strikes) is the fair one.
The future loses to spot in B because the bars carry the future's LAST TRADE (bid/ask bounce), not
its mid: a futures mid would close most of that gap.

## C. Carry
Implied r - q from parity is 2.8% .. 8.5% (q from -3% to +2.8%): dividends, carry and the futures
basis are NOT zero and are not constant. The future sits 6-10 points above the parity forward.
Black-Scholes with q = 0 misplaces the forward by 3-65 points, i.e. 0.5-3 vol points of IV skew
error and a systematic delta bias (median 0.002-0.009).

## Decision
**Black-76 for both indices** (European, cash-settled on the index, settled at the expiry close),
priced on the **put-call-parity forward of the same expiry**. Reason first, evidence second: the
option settles on the index value AT ITS OWN EXPIRY, which is exactly what the forward of that expiry
is, and the market sets it through C - P (NSE's own VIX uses the parity forward the same way).
Black-Scholes on spot needs a dividend yield ALTAIR cannot observe intraday; the future exists only
for monthly expiries and its last trade is noisy. Fallbacks, in order: same-expiry futures MID,
then the last good parity carry applied to spot. Not chosen because it scored best: chosen because
it is the convention, and the data agrees.

Fix needed: the parity forward from ONE strike breaks on illiquid expiries (BANKNIFTY next month,
129-rupee residual). Use the median of the 3-5 nearest strikes with both mids and a spread filter.
