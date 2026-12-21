# Fresh vs squared positions from volume: a sharper direction call? (pre-registered 2026-12-21)

Smit, 2026-12-21 11:01: "can we even check with volume, which is fresh position and squared
position, so we can estimate more precisely". Addendum to HYPOTHESES_HIT80.md, written and
committed before any of these numbers were computed. Code: `study_hit80.py --fresh`; results:
`RESULTS_FRESH.md`, `results/fresh_trials.csv`.

## The split (exact, no assumption)

Every traded unit has a buyer and a seller, and each of them is either opening a position or
closing one. Over any window with volume V and OI change dOI:

- fresh = (V + dOI) / 2 units opened, squared = (V - dOI) / 2 units closed
- fresh - squared = dOI, fresh + squared = V
- N = dOI / V (from -1, all squaring, to +1, all fresh) says how much of the activity built
  positions. A dOI of +2,000 is strong building on a volume of 4,000 (N = 0.5) and almost pure
  turnover on a volume of 400,000 (N = 0.005); the OI change alone cannot tell them apart.

Which side opened (buyer or writer) is not in V and dOI; the monitor keeps using the IV or price
move for that.

## Setups

The same machinery, halves and data as HYPOTHESES_HIT80.md step 1: the 17 recorded sessions,
lookback L = 1, 5, 15, 30, 60 minutes, horizon h = 1, 5, 15, 30, 60 minutes, one forecast every h
minutes, right or wrong on the near-month future, November picks the way round, December tests.

- VLB, VSB, VSC, VLU: the futures' build-up state over L (long build-up, short build-up, short
  covering, long unwinding) only when |N| of the future over L is in the top 20% of first-half
  values (events: call up or down).
- VCHURN: the future's |N| over L in the bottom 20% (turnover, no building) (event).
- FRESH_PC: sign(N puts - N calls) over the 5 strikes each side of the ATM at t - L (signed:
  follow or fade). STRONG_FRESH_PC: the same only when the size is in the top 20% of first-half
  values.
- BUILDING: N calls and N puts both above zero; SQUARING: both below zero (events).
- D_V: the live rule with volume checks, sign(F_v + sign(N puts - N calls)), where F_v is +1 for a
  VLB, -1 for a VSB, else 0 (signed).

9 conditions x 5 lookbacks x 5 horizons x 2 indices = 450 setups.

## Test

1. As HYPOTHESES_HIT80.md: first half 80%+ on at least 20 calls, then the second half at least
   80% with Holm p < 0.05 across this addendum's setups that reach it.
2. Real at any level: first half 60%+ on at least 20 calls, second half beats chance (the larger
   of 50% and the second half's own drift) with Holm p < 0.05 across that family.
3. Does volume make the call sharper? Each volume-checked setup is paired with its twin without
   volume (VLB with LB, VSB with SB, VSC with SC, VLU with LU, FRESH_PC and STRONG_FRESH_PC with W
   and STRONG_W, D_V with D; same L, h, index; twins from hit80_trials.csv). Report how many
   pairs the volume version wins in the second half and a two-sided sign test. **Volume
   sharpens the call only if** some volume-checked setup is real in 2, or the sign test has
   p < 0.05 with the volume version ahead.
