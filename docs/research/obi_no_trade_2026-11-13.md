# Why OBI BANKNIFTY took no trades (roadmap Phase 0)

Written 2026-12-04 from the server's read-only check of 2026-11-13 10:26 IST
(`/mnt/project-files/terminal-orders/diag-2026-11-13.txt`): the paper
ledger's `data/live/paper/decisions.csv`, 745,778 rows, 4-13 Nov.

## Skip reasons

"No entry" rows by the signal that fired, all days:

| Signal fired | Rows |
|---|---|
| D: bids pulled | 236,648 |
| D: asks pulled | 230,880 |
| C: absorption, buying | 23,550 |
| C: absorption, selling | 22,116 |
| A/B: asks dominate | 19,100 |
| A/B: bids dominate | 8,884 |
| Option leg: no call quote / no put quote | 1,234 / 1,219 |

What stopped them, 12 Nov (44,475 rows) and 13 Nov to 10:26 (7,247 rows):

| Blocked by | 12 Nov | 13 Nov |
|---|---|---|
| **"target does not cover costs + spread + safety"** | **43,834 (98.6 %)** | **7,128 (98.4 %)** |
| everything else | 641 | 119 |

OBI A-D BANKNIFTY never filled, in futures or option-sell mode. Only the OBI
quoter traded (13 round trips).

## Cause

The signals fire. The one cost check blocks them.

- **Futures mode: correct.** The 25-point target can't cover a BANKNIFTY
  futures round trip plus the spread and the 2-point safety margin. A trade
  there would lose money after costs, so the gate is doing its job.
- **Option-sell mode: a bug.** The same check ran on the *future's* costs and
  target, so the option sale was judged as a futures trade. Option charges are
  on the premium, a small fraction of the future's notional (roadmap §3), so a
  sale that pays for itself was refused every time. That is why the
  option-sell counts equal the futures counts exactly (233,757 each for D).

## Fix (main, 2026-12-04)

`live/obi_trader.hpp`: in option-sell mode the cost check now runs on the
option once its strike is chosen. The target is `option_target_pct` (15 %) of
its premium. It must cover the option round trip's charges, the option's
spread and the safety margin, and the numbers are logged with the entry, for
example: `option target 30.01 (15% of 200.05) vs costs 12.00 + spread 0.10 +
safety 1.00 = edge 16.91`. The futures check is unchanged.
`live/tests/test_obi_trader.cpp` covers all three cases: the sale passes on
its own costs, a premium too small for its costs is refused, and the future
still needs its own target to cover its costs.

Status stays TESTING (research/scoreboard). The option-sell leg now trades on
paper, so the 40-session verdict has data to judge. It is still paper-only.

## Second finding

The 50-level slot was on the scrip shown on screen (`NSE:TMPV26NOVFUT`), not
the BANKNIFTY future. So OBI read the 5-level book, which OBI5 needs anyway
(`docs/OBI_OPTION_SIM_PLAN.md`, decision 2). No change needed.
