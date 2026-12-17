# Event study: direction and size of the move after each OI condition

Asked 2026-12-17 by Smit: "backtest and find the magnitude and direction of movement, check
the condition and see the movement after that". Written and committed **before the first
run**; changes go in a dated section at the bottom.

## Events (day t, known after t's close; research/oi/study.py and study_flows.py outputs)

Per index (NIFTY, BANKNIFTY), each a yes/no event on day t:

- Near future: **long build-up**, **short build-up**, **short covering**, **long unwinding** (4)
- Each side of P1, P2, P3, P4, P5, O1, O2, O3, O4, T1, T2 (HYPOTHESES.md), e.g. "FII futures
  long ratio up" and "... down", "trapped call writers dominate" and "trapped put writers" (22)
- Abnormal flags A1-A6 and A0 (HYPOTHESES_FLOWS.md) (7)

33 events x 2 indices = 66.

## Outcomes (FYERS daily index bars)

Move from the **next open** (t+1, the first price anyone can trade after the data) to the close of
t+h, h = 1, 3, 5 sessions: r_h = log(close_{t+h} / open_{t+1}).

- **Direction**: r_h.
- **Size**: m_h = log(|r_h| / (sigma_vix * sqrt(h))), sigma_vix = INDIA VIX close of t / 100 /
  sqrt(252) (the market's own expected move). Size is already predictable from volatility, so
  the test controls for it.

## Test (every event, index, horizon; all days 2019-02-01 .. 2026-12-16)

- Direction: OLS r_h = a + b * event; Newey-West t of b with h lags.
- Size: OLS m_h = a + b * event + c * log(RV20_t / sigma_vix) ; NW t of b (RV20 = root mean
  square of the last 20 close-to-close returns). b > 0 = bigger moves than VIX and recent
  volatility say.
- Dev 2019-02-01 .. 2022-12-31, holdout 2023-01-01 .. 2026-12-16, fitted separately.

**Real** (all): b has the same sign in dev and holdout, holdout Holm p < 0.05 within its family
(direction: 66 x 3 = 198 tests; size: 198 tests). Everything is reported as a table either way:
event count, mean move, share up, mean |move|, size ratio vs VIX, for every event.

Nothing here trades. A real direction effect would then need a trade rule pre-registered on
its own; a real size effect would feed the straddle filter (sell less before bigger moves).
