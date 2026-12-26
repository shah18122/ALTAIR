# US-listed ETF options short premium: results

Trials N = 32 (pre-registered 33). USD per 1 contract, net of costs and fill penalty. E = gated straddle to expiry, F = gated 1-sd strangle, G = ungated straddle (baseline).

| Underlying | Strategy | Dev trades | Dev net | Hold trades | Hold gross | Hold net | Hold Sharpe/trade | DSR | Hold max DD | Pass |
|---|---|---|---|---|---|---|---|---|---|---|
| DIA | E | 321 | 7,649 | 139 | 180 | -937 | -0.013 | 0.01 | 7,928 | fail |
| DIA | F | 232 | 4,540 | 116 | 1,235 | 586 | 0.015 | 0.05 | 2,902 | fail |
| DIA | G | 365 | 12,645 | 156 | 3,040 | 1,773 | 0.022 | 0.03 | 7,726 | fail |
| EEM | E | 240 | 228 | 55 | 441 | 132 | 0.030 | 0.14 | 397 | fail |
| EEM | F | 61 | 86 | 11 | 15 | -41 | -0.073 | 0.20 | 177 | fail |
| EEM | G | 325 | 830 | 85 | 583 | 112 | 0.017 | 0.07 | 485 | fail |
| EWG | E | 28 | 316 | 17 | -386 | -483 | -0.183 | 0.04 | 849 | fail |
| EWG | G | 34 | 311 | 23 | -221 | -352 | -0.111 | 0.06 | 809 | fail |
| EWJ | E | 46 | 178 | 21 | 452 | 322 | 0.093 | 0.36 | 451 | fail |
| EWJ | F | 1 | 10 | 2 | 70 | 60 | 1.325 | nan | 0 | fail |
| EWJ | G | 68 | 199 | 23 | 671 | 529 | 0.141 | 0.44 | 451 | fail |
| EWZ | E | 252 | 776 | 102 | 1,436 | 885 | 0.159 | 0.43 | 281 | fail |
| EWZ | F | 69 | 213 | 29 | 14 | -133 | -0.168 | 0.02 | 243 | fail |
| EWZ | G | 324 | 1,462 | 126 | 1,061 | 380 | 0.047 | 0.08 | 596 | fail |
| FXI | E | 210 | -1,198 | 102 | -253 | -804 | -0.115 | 0.00 | 1,110 | fail |
| FXI | F | 66 | 15 | 31 | 28 | -129 | -0.099 | 0.04 | 271 | fail |
| FXI | G | 320 | -574 | 127 | 75 | -611 | -0.072 | 0.00 | 1,299 | fail |
| GLD | E | 309 | 4,391 | 145 | -1,072 | -2,256 | -0.026 | 0.01 | 5,440 | fail |
| GLD | F | 270 | 2,947 | 137 | 699 | -73 | -0.001 | 0.02 | 3,792 | fail |
| GLD | G | 364 | 2,159 | 156 | -512 | -1,784 | -0.019 | 0.01 | 7,072 | fail |
| IWM | E | 317 | 11,259 | 145 | 3,056 | 1,971 | 0.036 | 0.05 | 4,649 | fail |
| IWM | F | 302 | 3,162 | 141 | 1,759 | 989 | 0.038 | 0.06 | 2,262 | fail |
| IWM | G | 365 | 9,404 | 156 | 7,774 | 6,593 | 0.113 | 0.23 | 4,800 | fail |
| SLV | E | 283 | -704 | 137 | -262 | -1,069 | -0.035 | 0.01 | 2,129 | fail |
| SLV | F | 191 | -689 | 128 | -659 | -1,321 | -0.076 | 0.00 | 1,596 | fail |
| SLV | G | 363 | -1,004 | 156 | -1,654 | -2,569 | -0.074 | 0.00 | 2,990 | fail |
| TLT | E | 287 | 4,711 | 133 | 399 | -339 | -0.030 | 0.01 | 983 | fail |
| TLT | F | 205 | 2,625 | 124 | 664 | 35 | 0.009 | 0.03 | 341 | fail |
| TLT | G | 361 | 2,260 | 156 | 955 | 87 | 0.007 | 0.02 | 965 | fail |
| USO | E | 299 | 300 | 113 | 2,016 | 1,229 | 0.032 | 0.06 | 2,716 | fail |
| USO | F | 186 | 34 | 84 | 2,713 | 2,256 | 0.131 | 0.37 | 1,766 | fail |
| USO | G | 365 | -489 | 154 | 2,018 | 977 | 0.021 | 0.03 | 3,049 | fail |

## Notes
- 0 of 32 pass. EWG F never traded (its 1-sd strikes never printed on entry days), so 32 rows instead of the pre-registered 33; counting it would only lower every DSR.
- Underlying uses 5-minute bars (not 1-minute) to stay inside the free plan's daily row cap. Entry spot is the 10:00 ET bar; HAR uses 5-minute realized variance.
- The price feed is split-adjusted but option strikes are not: USO's 1-for-8 reverse split (2020-04-29) is undone for strike choice and settlement. No other ETF shows a split jump in 2017-2026.
- EWJ, EWG and EEM fall short of 60 holdout trades on most setups (thin option trading), so they fail on count as well.
