# OBI option-sell wide fine-tune (pre-registered 2026-12-17, before any run)

Asked by Smit, 2026-12-17: OBI works on live data, so tune it on the live recorded data;
when costs are high, take more profit per trade; fine-tune every parameter. NYKAA is no
longer traded, so only NIFTY and BANKNIFTY are tuned.

## Replay

`altair_tune --strategy obiwide --dry-run` (`ops/linux/obi_tune.sh --wide`): every recorded
FYERS session tape, tick by tick, 5-level books, the live engine's OBI code, option-sell only,
naked single leg, same-strike continuation, IV/RV strike pick (HAR RV as of each day),
expenses from config/charges.toml. Same replay as docs/research/obi_tune_2026-12-07.md.

## New knob: cost multiple

`min_target_cost_x` (`cost_x`): a sale is made only when the option target pays
`cost_x` times (charges + spread) plus the safety margin. 1 = today's gate. 2 and 3 skip
trades whose profit would barely cover costs, so each trade taken earns more.

## The settings tried (fixed now)

| type | axes | points |
|---|---|---|
| all | stop Rs {1,000, 2,000} a trade x cost multiple {1, 2, 3} x target {15%, 30%, 50% of premium} | 18 |
| all | x time stop {5, 1, 15, 30 min} | 72 |
| A, B (pressure) | x OBI threshold {0.30, 0.45, 0.60} (held 0.5 s) | 216 each |
| C, D (absorption, withdrawal) | (no threshold axis) | 72 each |

576 settings per underlying. Time stops up to 30 minutes were added before any run (Smit,
2026-12-17: "check until 30 min tf"): OBI is a seconds-scale signal, so the report also says,
per type, how net changes with the hold (1 / 5 / 15 / 30 min), i.e. whether the edge survives longer holds. Point 0 of each type is the 2026-12-07 tune's point 0 (today's
rules with the Rs 1,000 stop), so the two studies line up.

## What is reported (research/obi_stop/tune_analyse.py --prefix obiwide)

Same as the 2026-12-07 tune: per type every setting's net, trades and worst trade; the tuned
book (best setting per type, a type kept only if its best net > 0, in sample, all days);
walk-forward (each day traded with what was best on the days before it); PBO over the 576
settings; Deflated Sharpe with N = 576. "Credible" only if walk-forward > 0, PBO < 0.5 and
DSR >= 0.95. With 576 trials the DSR bar is much harder than with 28; that is the honest
price of trying every knob.

## Live

Nothing is written to config by the study. If the tuned book makes money in sample,
it goes to the live paper engine as its own model rows (paper), and the forward live
days are the judge, per Smit's view that OBI must be judged on live data.
