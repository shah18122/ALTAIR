# Option-selling trade ideas for the OI live tab: results

Pre-registered in HYPOTHESES_TRADES.md (pushed before the first run). NIFTY weekly, BANKNIFTY monthly, decided on the evening of t, sold at the open of t+1 with strikes picked at that open, one lot (NIFTY 65, BANKNIFTY 30); evenings 2019-02-01 .. 2026-12-18 (files to 2026-12-22); dev to 2022-12-31, holdout after. Rs lakh per lot unless said; gross = before costs, net = after costs. Hold 1 = out at the same day's close, E = to expiry; 2x = each leg bought back at twice its entry price.

**Read RESULTS_TRADES_LEFT.md first.** Near expiry the official open cannot be sold at 09:16; this page charges one slip over all days and so shows too much for every rule that trades then.

PBO (64 trials) 0.00.

## The pick per index (chosen on 2019-22 only)

- **NIFTY: PASS** · Sell the 1-sd strangle at the open, buy back at the close; stop each leg at 2x its price. Dev net +3.15 L (Sharpe 3.11); **holdout net +2.89 L** (gross +4.08, costs -1.19) over 975 trades, 63% won, Rs 296 a trade, worst -13,680, max drawdown -18,538, NW t 6.31 (Holm p 0.0000); at 2x slippage +2.63 L; Deflated Sharpe 1.00.
- **BANKNIFTY: PASS** · Sell the 1-sd strangle at the open, buy back at the close; stop each leg at 2x its price. Dev net +1.19 L (Sharpe 0.99); **holdout net +2.52 L** (gross +3.99, costs -1.46) over 952 trades, 64% won, Rs 265 a trade, worst -9,518, max drawdown -27,686, NW t 4.92 (Holm p 0.0000); at 2x slippage +2.13 L; Deflated Sharpe 0.39.

### Worse fills (added after the run; not part of the pass rule)

Holdout net, Rs lakh per lot. Entry lower = every leg sold that much below the official open (the first print); stops worse = every stop bought back that much above its price.

| index | entry -0%, stops +0% | entry -2%, stops +0% | entry -5%, stops +0% | entry -0%, stops +5% | entry -0%, stops +10% | entry -5%, stops +5% | entry -10%, stops +10% |
|---|---|---|---|---|---|---|---|
| NIFTY | +2.89 (63% won) | +2.30 (61% won) | +1.29 (57% won) | +2.16 (61% won) | +1.44 (60% won) | +0.53 (56% won) | -2.26 (49% won) |
| BANKNIFTY | +2.52 (64% won) | +0.88 (60% won) | -1.45 (51% won) | +1.96 (63% won) | +1.40 (62% won) | -2.12 (50% won) | -7.25 (36% won) |

## Real fills: the FYERS one-minute chains (addenda 1 and 2)

Each pick on every full session whose chain was saved with both of its legs: sold at the 09:16 price, the stop watched every minute, out at 15:25. *Late* = a stopped leg bought back at the close of the minute that touched its stop. Rs per lot, after costs.

| index | rule | FYERS days | net, stop filled at its price | net, late | same days, daily files | days won (late) |
|---|---|---|---|---|---|---|
| NIFTY | Sell the 1-sd strangle at the open, buy back at the close; stop each leg at 2x its price | 20 of 35 | 15,247 | 13,505 | 15,237 | 13 |
| NIFTY | Sell the ATM straddle at the open, buy back at the close; stop each leg at 2x its price | 20 of 35 | 29,476 | 27,895 | 26,019 | 12 |
| BANKNIFTY | Sell the 1-sd strangle at the open, buy back at the close; stop each leg at 2x its price | 26 of 35 | 14,772 | 14,435 | 16,759 | 18 |

Measured slips of the picks (mean over legs) and the bar: the holdout at twice them.

| index | entry slip | spread over the costs | stop slip (stops) | holdout net at 2x | clears |
|---|---|---|---|---|---|
| NIFTY | 1.95% | 0.00% | 8.95% (8) | -0.88 L | no |
| BANKNIFTY | 0.89% | 0.24% | 1.00% (4) | +0.43 L | yes |

### NIFTY picked again (addendum 2): every rule charged twice its own measured slips

The EMA rules are in the table but cannot be picked: the EMA test below takes the EMA out of every trade idea (that was decided before this step). The first table of this step still had one on top on dev; it does not hold after 2022 either.

- **Shown: Sell the ATM straddle at the open, buy back at the close; stop each leg at 2x its price.** Dev net +2.54 L (Sharpe 1.01), holdout net +4.81 L over 975 trades, 60% won, worst -26,887, max drawdown -50,067, NW t 3.87 (one-sided p 0.0001); all after an entry cut of 0.00% and stops 3.11% above their price.

| rule | stop | hold | entry cut | stop slip | dev net | dev Sharpe | holdout net | won | t |
|---|---|---|---|---|---|---|---|---|---|
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | E | 0.00% | 4.98% | +3.08 | 1.06 | +1.88 | 55% | 1.18 |
| ATM straddle | 2x | 1 | 0.00% | 3.11% | +2.54 | 1.01 | +4.81 | 60% | 3.87 |
| ATM straddle | none | 1 | 0.00% | 0.00% | +2.74 | 0.92 | +5.57 | 66% | 4.00 |
| ATM put | none | E | 0.00% | 0.00% | +3.04 | 0.84 | +0.31 | 65% | 0.26 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | E | 0.00% | 0.00% | +2.48 | 0.59 | -0.50 | 64% | -0.25 |
| strangle at the biggest OI walls | none | E | 0.00% | 0.00% | +1.63 | 0.57 | +0.84 | 85% | 0.71 |
| strangle at the biggest OI walls | 2x | E | 0.00% | 19.83% | +0.62 | 0.43 | -1.18 | 57% | -1.62 |
| strangle at the biggest OI walls | none | 1 | 0.00% | 0.00% | +0.73 | 0.41 | +0.90 | 64% | 1.52 |
| ATM straddle | none | E | 0.00% | 0.00% | +2.00 | 0.41 | +1.65 | 61% | 0.62 |
| ATM straddle | 2x | E | 0.00% | 3.11% | +1.17 | 0.40 | +3.30 | 57% | 2.23 |
| ATM put | none | 1 | 0.00% | 0.00% | +1.05 | 0.35 | +1.15 | 62% | 0.73 |
| 1-sd strangle | none | 1 | 8.57% | 0.00% | +0.73 | 0.26 | +0.26 | 69% | 0.38 |
| ATM put | 2x | E | 0.00% | 4.98% | +0.78 | 0.26 | -0.33 | 52% | -0.00 |
| ATM straddle, only when IV >= RV | none | 1 | 0.00% | 0.00% | +0.56 | 0.25 | +4.08 | 71% | 3.44 |
| ATM straddle, only when IV >= RV | 2x | E | 0.00% | 3.54% | +0.81 | 0.21 | +2.65 | 61% | 2.16 |
| 1-sd strangle | none | E | 8.57% | 0.00% | +0.80 | 0.21 | +0.13 | 75% | 0.03 |
| ATM straddle, only when IV >= RV | 2x | 1 | 0.00% | 3.54% | +0.45 | 0.17 | +4.03 | 65% | 4.36 |
| ATM straddle, only when IV >= RV | none | E | 0.00% | 0.00% | +0.64 | 0.17 | +4.35 | 65% | 2.43 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | 1 | 0.00% | 0.00% | +0.86 | 0.16 | +3.25 | 62% | 2.31 |
| 1-sd strangle, only when IV >= RV | none | E | 14.42% | 0.00% | +0.30 | 0.13 | +1.05 | 86% | 1.11 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | 1 | 0.00% | 4.98% | +0.26 | 0.07 | +2.04 | 58% | 1.56 |
| ATM put | 2x | 1 | 0.00% | 4.98% | -0.13 | -0.06 | +0.11 | 58% | 0.05 |
| 1-sd strangle | 2x | E | 8.57% | 13.73% | -0.06 | -0.08 | -0.19 | 47% | -0.18 |
| 1-sd strangle, only when IV >= RV | none | 1 | 14.42% | 0.00% | -0.11 | -0.29 | -0.52 | 66% | -0.96 |
| 1-sd strangle, only when IV >= RV | 2x | E | 14.42% | 16.84% | -0.25 | -0.40 | -0.47 | 43% | -0.93 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | 14.42% | 16.84% | -0.38 | -0.79 | -1.65 | 44% | -3.98 |
| strangle at the biggest OI walls | 2x | 1 | 0.00% | 19.83% | -1.17 | -0.86 | -1.03 | 54% | -1.77 |
| ATM call | none | E | 9.84% | 0.00% | -2.69 | -0.88 | -0.93 | 64% | -0.60 |
| ATM call | 2x | E | 9.84% | 4.98% | -2.37 | -1.04 | +0.86 | 53% | 0.38 |
| 1-sd strangle | 2x | 1 | 8.57% | 13.73% | -1.05 | -1.36 | -2.29 | 50% | -4.31 |
| ATM call | none | 1 | 9.84% | 0.00% | -4.06 | -1.41 | -3.08 | 56% | -2.02 |
| ATM call | 2x | 1 | 9.84% | 4.98% | -3.88 | -1.61 | -3.77 | 53% | -2.81 |

**On the OI live tab until 28 December 2026** (since then RESULTS_TRADES_LEFT.md): NIFTY: Sell the ATM straddle at the open, buy back at the close; stop each leg at 2x its price (holdout net +6.23 L on the daily files, +5.52 L at the measured fills, +4.81 L at twice them); BANKNIFTY: Sell the 1-sd strangle at the open, buy back at the close; stop each leg at 2x its price (holdout net +2.52 L on the daily files, +1.13 L at the measured fills, -0.18 L at twice them: thin). These use the price-weighted slips of addendum 2 for both indices.

## Does the EMA earn its place

**No**: the EMA side beats plain selling in 0 of 8 comparisons (holdout net > 0 and Holm p < 0.05). It goes from the screen and every trade idea.

| index | stop | hold | EMA side, 2023 on net | vs plain put/call, Rs a trade | Welch t | Holm p |
|---|---|---|---|---|---|---|
| NIFTY | none | 1 | +3.25 | +48 | 0.22 | 1.00 |
| NIFTY | none | E | -0.50 | -638 | -0.49 | 1.00 |
| NIFTY | 2x | 1 | +3.08 | -3 | -0.02 | 1.00 |
| NIFTY | 2x | E | +2.92 | -13 | 0.04 | 1.00 |
| BANKNIFTY | none | 1 | +2.81 | +127 | 0.50 | 1.00 |
| BANKNIFTY | none | E | -5.73 | -8,823 | -0.80 | 1.00 |
| BANKNIFTY | 2x | 1 | +3.36 | +99 | 0.44 | 1.00 |
| BANKNIFTY | 2x | E | -1.07 | -1,058 | -0.32 | 1.00 |

## OI walls against the 1-sd strangle, IV>=RV against always

| test | index | stop | hold | 2023 on net | vs base, Rs a trade | Welch t | Holm p |
|---|---|---|---|---|---|---|---|
| OI walls  | NIFTY | none | 1 | +0.90 | -228 | -2.19 | 0.20 |
| OI walls  | NIFTY | none | E | +0.84 | -57 | -0.07 | 1.00 |
| OI walls  | NIFTY | 2x | 1 | +0.72 | -222 | -3.28 | 0.01 |
| OI walls  | NIFTY | 2x | E | +0.12 | -740 | -2.09 | 0.22 |
| OI walls  | BANKNIFTY | none | 1 | +0.85 | -66 | -0.44 | 1.00 |
| OI walls  | BANKNIFTY | none | E | -2.14 | +2,326 | 0.21 | 1.00 |
| OI walls  | BANKNIFTY | 2x | 1 | +1.67 | -94 | -0.78 | 1.00 |
| OI walls  | BANKNIFTY | 2x | E | +2.90 | +4,337 | 1.50 | 0.69 |
| IV>=RV straddle | NIFTY | none | 1 | +4.08 | +685 | 1.67 | 1.00 |
| IV>=RV straddle | NIFTY | none | E | +4.35 | +3,640 | 1.76 | 1.00 |
| IV>=RV straddle | NIFTY | 2x | 1 | +4.66 | +795 | 2.75 | 0.10 |
| IV>=RV straddle | NIFTY | 2x | E | +3.21 | +1,220 | 1.00 | 1.00 |
| IV>=RV straddle | BANKNIFTY | none | 1 | +1.22 | +79 | 0.20 | 1.00 |
| IV>=RV straddle | BANKNIFTY | none | E | -2.00 | +609 | 0.04 | 1.00 |
| IV>=RV straddle | BANKNIFTY | 2x | 1 | +2.46 | +317 | 1.21 | 1.00 |
| IV>=RV straddle | BANKNIFTY | 2x | E | -0.59 | -2,238 | -0.28 | 1.00 |
| IV>=RV strangle | NIFTY | none | 1 | +1.46 | +130 | 0.64 | 1.00 |
| IV>=RV strangle | NIFTY | none | E | +1.76 | +1,331 | 1.22 | 1.00 |
| IV>=RV strangle | NIFTY | 2x | 1 | +1.51 | +168 | 1.47 | 1.00 |
| IV>=RV strangle | NIFTY | 2x | E | +0.96 | +140 | 0.30 | 1.00 |
| IV>=RV strangle | BANKNIFTY | none | 1 | +0.74 | +96 | 0.40 | 1.00 |
| IV>=RV strangle | BANKNIFTY | none | E | -2.19 | -330 | -0.03 | 1.00 |
| IV>=RV strangle | BANKNIFTY | 2x | 1 | +1.41 | +210 | 1.62 | 1.00 |
| IV>=RV strangle | BANKNIFTY | 2x | E | +0.36 | -374 | -0.17 | 1.00 |

## NIFTY: every rule

| rule | stop | hold | trades | dev net | 2023 on gross | costs | net | won | worst | max DD | t | DSR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ATM straddle | 2x | 1 | 1941 | +3.68 | +8.14 | +1.91 | +6.23 | 61% | -25,331 | -39,400 | 5.20 | 0.80 |
| ATM straddle | none | 1 | 1941 | +2.74 | +7.42 | +1.84 | +5.57 | 66% | -67,036 | -79,264 | 4.00 | 0.26 |
| ATM call | 2x | E | 579 | +0.73 | +5.09 | +0.27 | +4.82 | 57% | -24,434 | -76,797 | 2.93 | 0.01 |
| ATM call | 2x | 1 | 1941 | +2.70 | +5.75 | +0.97 | +4.78 | 59% | -24,732 | -75,359 | 3.39 | 0.27 |
| ATM straddle, only when IV >= RV | 2x | 1 | 481 | +0.76 | +5.40 | +0.73 | +4.66 | 66% | -15,796 | -28,248 | 5.07 | 0.23 |
| ATM call | none | 1 | 1941 | +1.68 | +5.37 | +0.94 | +4.43 | 62% | -30,107 | -120,951 | 2.70 | 0.03 |
| ATM straddle, only when IV >= RV | none | E | 163 | +0.64 | +4.49 | +0.14 | +4.35 | 65% | -59,731 | -106,519 | 2.43 | 0.01 |
| ATM straddle | 2x | E | 418 | +2.06 | +4.74 | +0.42 | +4.32 | 62% | -46,118 | -52,117 | 3.03 | 0.02 |
| ATM straddle, only when IV >= RV | none | 1 | 481 | +0.56 | +4.79 | +0.71 | +4.08 | 71% | -67,036 | -70,602 | 3.44 | 0.05 |
| ATM put if EMA 9 > EMA 21, else ATM call | none | 1 | 1940 | +0.86 | +4.17 | +0.92 | +3.25 | 62% | -76,141 | -141,719 | 2.31 | 0.00 |
| ATM straddle, only when IV >= RV | 2x | E | 164 | +1.20 | +3.42 | +0.21 | +3.21 | 65% | -46,118 | -56,971 | 2.66 | 0.01 |
| 1-sd strangle | none | 1 | 1940 | +3.08 | +4.27 | +1.15 | +3.12 | 75% | -33,291 | -45,379 | 4.51 | 0.79 |
| ATM put if EMA 9 > EMA 21, else ATM call | 2x | 1 | 1940 | +1.25 | +4.04 | +0.95 | +3.08 | 58% | -16,465 | -67,270 | 2.38 | 0.01 |
| ATM put if EMA 9 > EMA 21, else ATM call | 2x | E | 590 | +3.87 | +3.20 | +0.28 | +2.92 | 55% | -32,882 | -113,196 | 1.90 | 0.18 |
| 1-sd strangle | 2x | 1 | 1940 | +3.15 | +4.08 | +1.19 | +2.89 | 63% | -13,680 | -18,538 | 6.31 | 1.00 |
| 1-sd strangle, only when IV >= RV | none | E | 163 | +0.76 | +1.83 | +0.07 | +1.76 | 86% | -48,518 | -85,188 | 1.84 | 0.02 |
| 1-sd strangle | 2x | E | 431 | +1.52 | +1.95 | +0.22 | +1.73 | 61% | -19,733 | -46,267 | 3.69 | 0.34 |
| ATM straddle | none | E | 409 | +2.00 | +1.93 | +0.29 | +1.65 | 61% | -59,731 | -152,093 | 0.62 | 0.00 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | 481 | +1.11 | +1.92 | +0.41 | +1.51 | 63% | -7,187 | -10,102 | 4.36 | 0.81 |
| 1-sd strangle, only when IV >= RV | none | 1 | 481 | +0.87 | +1.85 | +0.39 | +1.46 | 76% | -33,291 | -37,619 | 2.60 | 0.09 |
| ATM put | 2x | 1 | 1941 | +0.98 | +2.40 | +0.94 | +1.46 | 58% | -18,763 | -113,399 | 0.97 | 0.00 |
| ATM call | none | E | 409 | -1.04 | +1.48 | +0.15 | +1.33 | 66% | -74,511 | -207,640 | 0.39 | 0.00 |
| ATM put | none | 1 | 1941 | +1.05 | +2.05 | +0.90 | +1.15 | 62% | -76,141 | -105,945 | 0.73 | 0.00 |
| 1-sd strangle | none | E | 409 | +1.48 | +1.11 | +0.15 | +0.96 | 75% | -48,518 | -85,188 | 0.66 | 0.00 |
| 1-sd strangle, only when IV >= RV | 2x | E | 170 | +0.44 | +1.06 | +0.10 | +0.96 | 65% | -19,733 | -45,084 | 2.36 | 0.01 |
| strangle at the biggest OI walls | none | 1 | 1941 | +0.73 | +2.03 | +1.13 | +0.90 | 64% | -14,713 | -55,107 | 1.52 | 0.00 |
| ATM put | 2x | E | 624 | +1.79 | +1.19 | +0.30 | +0.89 | 52% | -32,882 | -154,217 | 0.74 | 0.00 |
| strangle at the biggest OI walls | none | E | 409 | +1.63 | +0.99 | +0.14 | +0.84 | 85% | -62,128 | -87,357 | 0.71 | 0.00 |
| strangle at the biggest OI walls | 2x | 1 | 1941 | +0.93 | +1.89 | +1.17 | +0.72 | 55% | -7,338 | -27,799 | 1.41 | 0.01 |
| ATM put | none | E | 409 | +3.04 | +0.45 | +0.13 | +0.31 | 65% | -54,161 | -173,314 | 0.26 | 0.01 |
| strangle at the biggest OI walls | 2x | E | 420 | +2.20 | +0.32 | +0.20 | +0.12 | 62% | -20,118 | -73,111 | 0.39 | 0.04 |
| ATM put if EMA 9 > EMA 21, else ATM call | none | E | 409 | +2.48 | -0.36 | +0.14 | -0.50 | 64% | -62,490 | -259,701 | -0.25 | 0.00 |

## BANKNIFTY: every rule

| rule | stop | hold | trades | dev net | 2023 on gross | costs | net | won | worst | max DD | t | DSR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ATM straddle | 2x | 1 | 1936 | +1.75 | +8.29 | +3.50 | +4.79 | 64% | -17,308 | -36,619 | 4.33 | 0.11 |
| ATM put if EMA 9 > EMA 21, else ATM call | 2x | 1 | 1935 | +2.12 | +5.09 | +1.73 | +3.36 | 56% | -30,962 | -111,239 | 1.97 | 0.01 |
| ATM straddle | none | 1 | 1936 | +1.46 | +6.63 | +3.48 | +3.15 | 65% | -53,939 | -108,380 | 2.10 | 0.01 |
| ATM put | 2x | 1 | 1938 | +1.05 | +4.62 | +1.60 | +3.02 | 58% | -30,962 | -118,898 | 1.68 | 0.00 |
| strangle at the biggest OI walls | 2x | E | 100 | +0.52 | +3.01 | +0.11 | +2.90 | 68% | -45,857 | -59,625 | 1.98 | 0.00 |
| ATM put if EMA 9 > EMA 21, else ATM call | none | 1 | 1935 | +1.16 | +4.53 | +1.73 | +2.81 | 57% | -78,979 | -124,489 | 1.69 | 0.00 |
| 1-sd strangle | 2x | 1 | 1829 | +1.19 | +3.99 | +1.46 | +2.52 | 64% | -9,518 | -27,686 | 4.92 | 0.39 |
| ATM straddle, only when IV >= RV | 2x | 1 | 540 | +1.30 | +3.67 | +1.22 | +2.46 | 66% | -17,308 | -33,257 | 3.48 | 0.08 |
| ATM put | none | 1 | 1938 | +1.84 | +3.45 | +1.59 | +1.86 | 59% | -78,979 | -112,657 | 0.96 | 0.00 |
| ATM call | 2x | 1 | 1937 | +0.69 | +3.67 | +1.90 | +1.77 | 56% | -22,147 | -136,663 | 0.93 | 0.00 |
| strangle at the biggest OI walls | 2x | 1 | 1939 | -0.30 | +3.57 | +1.90 | +1.67 | 60% | -20,745 | -86,108 | 1.73 | 0.00 |
| 1-sd strangle | none | 1 | 1829 | +0.24 | +2.92 | +1.45 | +1.46 | 68% | -40,804 | -76,892 | 1.83 | 0.00 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | 497 | +0.50 | +1.88 | +0.48 | +1.41 | 67% | -9,518 | -14,522 | 4.31 | 0.06 |
| ATM call | none | 1 | 1937 | -0.39 | +3.18 | +1.90 | +1.29 | 56% | -42,488 | -172,344 | 0.64 | 0.00 |
| ATM straddle, only when IV >= RV | none | 1 | 540 | +1.27 | +2.43 | +1.21 | +1.22 | 66% | -53,939 | -99,911 | 1.16 | 0.01 |
| strangle at the biggest OI walls | none | 1 | 1939 | -0.86 | +2.74 | +1.89 | +0.85 | 63% | -37,481 | -84,652 | 0.91 | 0.00 |
| 1-sd strangle | 2x | E | 103 | +1.26 | +0.83 | +0.08 | +0.75 | 53% | -22,762 | -32,473 | 1.02 | 0.01 |
| 1-sd strangle, only when IV >= RV | none | 1 | 497 | +0.31 | +1.21 | +0.47 | +0.74 | 69% | -40,804 | -73,821 | 1.26 | 0.00 |
| 1-sd strangle, only when IV >= RV | 2x | E | 57 | +0.35 | +0.41 | +0.05 | +0.36 | 67% | -22,762 | -44,357 | 0.63 | 0.00 |
| ATM straddle | 2x | E | 100 | +2.13 | +0.45 | +0.22 | +0.23 | 61% | -104,700 | -169,816 | 0.03 | 0.00 |
| ATM call | 2x | E | 159 | -0.23 | +0.36 | +0.15 | +0.20 | 53% | -74,344 | -145,807 | -0.02 | 0.00 |
| ATM straddle, only when IV >= RV | 2x | E | 56 | +1.36 | -0.46 | +0.13 | -0.59 | 61% | -104,700 | -172,910 | -0.33 | 0.00 |
| ATM put | 2x | E | 162 | +0.11 | -0.45 | +0.15 | -0.60 | 48% | -36,448 | -213,495 | -0.08 | 0.00 |
| ATM put | none | E | 94 | +0.33 | -0.96 | +0.05 | -1.01 | 72% | -304,896 | -304,896 | -0.13 | 0.00 |
| ATM put if EMA 9 > EMA 21, else ATM call | 2x | E | 162 | +1.46 | -0.91 | +0.16 | -1.07 | 48% | -74,344 | -245,295 | -0.38 | 0.00 |
| ATM straddle, only when IV >= RV | none | E | 53 | -2.17 | -1.93 | +0.08 | -2.00 | 63% | -201,761 | -312,491 | -0.61 | 0.00 |
| strangle at the biggest OI walls | none | E | 94 | -3.42 | -2.07 | +0.07 | -2.14 | 67% | -283,797 | -343,760 | -0.52 | 0.00 |
| 1-sd strangle, only when IV >= RV | none | E | 53 | -2.03 | -2.16 | +0.03 | -2.19 | 80% | -177,049 | -255,204 | -0.85 | 0.00 |
| ATM call | none | E | 94 | -2.59 | -2.27 | +0.07 | -2.34 | 65% | -224,756 | -285,816 | -0.78 | 0.00 |
| 1-sd strangle | none | E | 94 | -2.60 | -3.16 | +0.05 | -3.21 | 72% | -248,979 | -387,689 | -0.93 | 0.00 |
| ATM straddle | none | E | 94 | -2.61 | -3.22 | +0.13 | -3.35 | 59% | -272,820 | -398,627 | -0.80 | 0.00 |
| ATM put if EMA 9 > EMA 21, else ATM call | none | E | 94 | -2.92 | -5.67 | +0.06 | -5.73 | 61% | -304,896 | -686,514 | -1.24 | 0.00 |

Already seen before this test: the straddle and the 1-sd strangle without a stop on these years (RESULTS_TIMEFRAMES.md variant B). The fresh evidence is forward: the OI live tab logs each day's idea and its result from 2026-12-23 (altair-data research/oi/live/trade_ideas.csv).

Every trial: results/trades_trials.csv. Every trade: altair-data research/oi/study/trade_ideas_every.csv.gz.
