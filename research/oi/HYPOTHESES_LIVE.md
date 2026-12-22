# Live OI direction forecast: pre-registration (2026-12-21)

Smit, 2026-12-21: "i want spot and banknifty direction forecast" on the live OI monitor.
This rule is fixed before any intraday OI data was looked at for it. No tuning, no second rule
picked after the result.

## Data

Every recorded FYERS session with OI, as `altair_store decode` writes it (altair-data `bars/`
and `chain_iv/`): 2026-11-04 to 2026-11-13 and 2026-12-07 to 2026-12-18, 17 sessions. A day
that starts late (12-07 from 10:32) uses only the forecast times with 30 minutes of data before.

- NIFTY: index NSE:NIFTY50-INDEX, the nearest option expiry, the near-month future.
- BANKNIFTY: index NSE:NIFTYBANK-INDEX, the nearest option expiry (monthly), the near-month future.

## Forecast

Times t = 09:45, 10:15, ..., 14:45 (11 a day). Horizon 30 minutes. Outcome: the sign of the
index close at t+30 minus the close at t (minute closes). Inputs use the 30 minutes before t only.

- **F** near-month future: price change x OI change over the 30 minutes: long build-up +1,
  short build-up -1, covering, unwinding or flat 0.
- **W** options of the nearest expiry within 5 strikes of the ATM strike at t-30 (the strike
  nearest the index): OI change of the puts minus OI change of the calls. Above 0 +1 (put OI
  building faster: writers defending below), below 0 -1.
- **D = sign(F + W)**: +1 up, -1 down, 0 no call.

## Test

Primary, per index: the hit rate of D over the times it makes a call, one-sided binomial test
against 50 %, Holm over the two indices. D passes if its Holm p is below 0.05 and its hit rate is
above 50 % on the November days and on the December days separately.

Report only: F alone, W alone, and two baselines: always up, and momentum (the sign of the
index move over the 30 minutes before t).

## Use

Until D passes, the desktop shows it with its tested hit rate and the word "untested" or "failed";
it is never a trade signal. Every live forecast is logged when it is made
(`data/research/oi/live/forecasts.csv`) and scored 30 minutes later; the running hit rate is shown
beside it and pushed to altair-data daily.

## Addendum, 2026-12-22: the same call on FYERS's own OI history (written before that data was read)
Smit, 2026-12-22: "the direction trend before any update was working good", then "how about we check
fyers data also for checking more than these 17 days".

FYERS's history sends open interest minute by minute when `oi_flag=1` is asked for; ALTAIR never asked,
so its saved history had none. A probe the same evening showed it on the stitched near-month future
(served back to 2025-12-22) and on options that are still listed. Expired options are not served, so the
nearest weekly or monthly chain of past weeks cannot be had; the options below are the ones listed on
2026-12-22.

**The rule does not change**: F, W and D as above, 11 times a day, 30 minutes back, 30 minutes ahead,
the index's minute closes for the outcome. Known already: the 17 sessions of the first test (D right 52%
NIFTY, 56% BANKNIFTY) and the live calls of 2026-12-21 and 12-22 (12 of 21, 11 of 16). Those 19 days are
left out of everything below.

- **Test A, the futures half, about a year**: F alone on the stitched near-month future, every other
  session from 2025-12-22 on. (F can be scored alone because the first test reported it alone.)
- **Test B, the whole call, from 2026-08-03**: D = sign(F + W), F from the same future, W from the nearest
  expiry that FYERS still lists: the December monthly on most days, so a stand-in for the real nearest
  expiry except on BANKNIFTY days from 2026-11-25 on.

Four tests (A and B, two indices), one-sided binomial against 50%, Holm over the four. **A test passes only
if** Holm p < 0.05, it is right more often than the better of "always up" and "always down" on the same
calls, and it is above 50% in the first and in the second half of its days.

**Does it make money selling options** (Smit trades options only, sell side): on Test B's calls, sell the ATM
put of W's contract when the call says up, the ATM call when it says down, at the minute close of t, buy it
back 30 minutes later; one lot, costs of timeframes.charges(). Reported: net, gross, and how often the call
would have to be right to cover the costs. The same sale without the call (half the put, half the call) is
the baseline.

Also reported: W alone, momentum, always up, the average index move in the call's direction.

**On the screen**: the call stays on the OI live page either way (Smit wants it), with its live score and the
share it got right here. It is called proven only if B passes, and it becomes a trade only if the option sale
above is above 0 after costs in both halves of the days.
