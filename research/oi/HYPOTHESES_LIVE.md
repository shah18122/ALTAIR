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
