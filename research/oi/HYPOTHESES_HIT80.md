# Is any direction call right 80% of the time? (pre-registered 2026-12-21)

Smit, 2026-12-21: "can we do above 80, at any timeframe, or any condition?" and "try to find
for intraday, if not go to higher timeframe step by step". Written and committed before any of
these numbers were computed. Code: `study_hit80.py`; results: `RESULTS_HIT80.md`,
`results/hit80_trials.csv`.

## The ladder (run every step, report each one)

| Step | Data | Horizons | Price that decides right or wrong | First half (pick) | Second half (test) |
|---|---|---|---|---|---|
| 1 intraday | the 17 recorded sessions (tape, 1-minute bars with OI and IV) | 1, 5, 15, 30, 60 minutes | near-month future close | 7 November sessions | 10 December sessions |
| 2 to the close | same | close | | only 17 days: cannot reach 20 calls per half, reported as untestable | |
| 3 daily | NSE end-of-day F&O and participant data, FYERS daily index bars, 2019-02-01..2026-12-18 | 1, 2, 3, 5, 10, 20 sessions | index, next open to the close of day t+h | 2019-02..2022 | 2023..2026-12-18 |

Intraday uses the future, not the index: the index lags the future by seconds, so at 1 minute an
index-on-index test would show an "edge" that cannot be traded.

## Setups

A setup = one condition x one lookback L (intraday) x one horizon x one index (NIFTY, BANKNIFTY).

- Intraday, L = 1, 5, 15, 30, 60 minutes. A forecast is made at the close of the 1-minute bar
  t, from data up to that bar, every h minutes (so a setup's outcomes never overlap), while
  t - L and t + h stay inside the session. Right = the call has the sign of
  future(t + h) - future(t); a zero move is dropped.
  - Signed conditions (call = sign, or its opposite): MOM future return over L; SPOT index return;
    BASIS change of future minus index; W near-ATM (5 strikes each side of the ATM at t - L) put
    OI change minus call OI change; PCR change (all recorded strikes); IV change of the ATM call
    and put; SKEW change of put IV two strikes below minus call IV two strikes above; VIX change;
    D the pre-registered live rule sign(F + W) (F = +1 long build-up, -1 short build-up, else 0);
    AGREE F, W and MOM all non-zero and equal; OICENTRE sign of (strike with the largest call +
    put OI added over L) minus spot; STRONG_MOM, STRONG_W, STRONG_PCR, STRONG_IV, STRONG_VIX,
    STRONG_BASIS the same sign only when the size is in the top 20% of first-half sizes; VWAP
    future above or below the day's VWAP so far; ORB future above the first 15 minutes' high or
    below its low; GAP today's opening index print minus yesterday's close. (VWAP, ORB and GAP
    do not use L and are counted once per horizon.)
  - Event conditions (call up, or down): futures over L in long build-up LB, short build-up SB,
    short covering SC, long unwinding LU; VOLSURGE future volume over L in the top 20% of the
    first half; TIME of day 09:15-10:00, 10:00-11:30, 11:30-13:30, 13:30-15:30 (no L).
- Daily (decided after the close of day t; GAP at the next open):
  - Signed: the 13 positioning signals P1-P5, F1, O1-O4, T1, T2, C1 (HYPOTHESES.md); PREV day t
    return; BIGMOVE day t return when its size is in the top 10% of the first half; STREAK three
    closes the same way; GAP next open minus day t close; MAXPAIN max pain minus spot; CONS3 and
    CONS5 sign of the 13 signals' sum when its size is at least 3 or 5.
  - Events: futures long build-up, short build-up, short covering, long unwinding; the abnormal
    flags A0-A6 (HYPOTHESES_FLOWS.md); PCR in the top or bottom 10% of the first half; FII long
    ratio in the top or bottom 10%; VIX in the top 10%; VIX one-day rise in the top 10%; spot
    within 0.5% above the put wall or below the call wall; the entry day is Monday ... Friday, the
    index's expiry day, the session before expiry, one of the month's last 3 sessions, one of
    its first 3.
  - For h of 2 sessions or more, a setup's events closer than h sessions to the previous one
    kept are dropped (outcomes do not overlap).

Which way to call (follow or fade, up or down) is chosen on the first half only.

## Test

1. First half: a setup goes on only if it was right at least 80% of the time on at least 20
   calls (intraday) or 30 (daily).
2. Second half, those setups only: at least 20 / 30 calls, one-sided binomial test against the
   larger of 50% and the hit rate the same calls would get from the second half's own up and
   down shares (so "always up" in a rising market does not count). Holm across every setup that
   reached the second half, all steps together.
3. **A setup holds above 80% only if** its second-half hit rate is at least 80% and its Holm p
   is below 0.05.

Also reported, not part of the pass rule: the best first-half setups at each step and what they
did in the second half; setups that were 80%+ on fewer calls (5 to 19 / 29), with their pooled
second-half hit rate; and, as a separate family (first half at least 60%, Holm), the highest
second-half hit rate that is real at any level.
