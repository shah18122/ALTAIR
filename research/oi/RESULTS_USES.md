# What the open interest is used for: what the data can and cannot say

Smit, 2026-12-23: "can we even add how much OI is used for hedging future or other instrument, straddle and
strangle shorter (intraday and above), and naked new built up".

`study_uses.py` on 19 recorded sessions (2026-11-04 to 12-22, every trade against its quote) and on FYERS's
minute OI history of all strikes (2026-08-03 to 12-22). Every split: `results/uses_checks.csv`. Descriptive: no
trade and no direction call comes out of it.

## Verdict: **nobody can be seen selling a straddle or hedging, so the tab shows a split by definition**

Straddles, strangles and hedges are the most they can be and naked positions the least (definition in `uses.py`):
OI that rose in the same 15 minutes counts as one position. A straddle is a call and a put of one strike near the
ATM, a strangle calls above with puts below, a hedge is what is left of those against the future's new OI.

## 1. Which side opened it

The rule behind "writers / buyers today" (IV falls = sold, rises = bought), against the trades, by new OI:

| | NIFTY right | BANKNIFTY right |
|---|---|---|
| Options, by the minute's IV | 49 % | 52 % |
| Futures, by the minute's price | 64 % | 65 % |

For options that is a coin flip. So the split does not use the side: every open option has one seller, and a
row's profit or loss is its sellers'. "Writers / buyers today" and the futures' longs and shorts go by the traded
side since 2026-12-24: each new unit of OI is shared as the trades that made it were sold into the bid or bought at
the ask, each closed one likewise.

## 2. Do straddle sellers show up?

If they did, a call and a put of the same strike, both sold, would be opened in the same minutes more than a call
and the put next to it. Of the two legs' new OI, the part opened together:

| Call and put of one strike | NIFTY | more than the next strikes | BANKNIFTY | more than the next strikes |
|---|---|---|---|---|
| Both sold (short straddle) | 4.2 % | -0.6 (t -2.3) | 7.0 % | +1.1 (t 3.4) |
| Both bought | 3.6 % | -0.4 (t -2.2) | 9.4 % | +1.6 (t 3.8) |
| One sold, one bought (a synthetic future) | 17.1 % | +3.2 (t 10.3) | 15.5 % | +5.1 (t 10.4) |

Not in NIFTY, and in BANKNIFTY no more than straddle buyers. The one pair that does show is the synthetic future.
Looked at once on the same days and not kept as code: spreads (one strike sold, another bought) stand out at no
distance, futures are opened together with the options that would hedge them less than by chance, and equal sizes
in the same second show no straddle either.

## 3. How steady is the split?

New OI of the day still open, nearest expiry, all strikes, % (NIFTY 5 sessions, BANKNIFTY 20; FYERS lists no
expired contract, so NIFTY has one weekly):

| Matched within | Short straddles | Short strangles | Hedged with futures | Naked calls | Naked puts |
|---|---|---|---|---|---|
| NIFTY 12:00, 5 min | 14 | 46 | 0 | 29 | 11 |
| NIFTY 12:00, 15 min | 15 | 48 | 0 | 27 | 9 |
| NIFTY 12:00, 30 min | 16 | 50 | 0 | 26 | 9 |
| BANKNIFTY 12:00, 5 min | 10 | 46 | 5 | 27 | 12 |
| BANKNIFTY 12:00, 15 min | 10 | 48 | 5 | 26 | 12 |
| BANKNIFTY 12:00, 30 min | 9 | 49 | 5 | 26 | 11 |

The window hardly matters. **The strikes do**: the live feed carries 100 symbols, about half of BANKNIFTY's new OI.
On the recorded days its strikes alone would say 21 % strangles where all of them say 44 %, and 17 % naked puts for
11 %. So the live monitor asks FYERS's option chain for the other strikes, one request an index and minute.

## 4. Carried from earlier days

Replaying every session since 2026-08-03 gives the split of what was open at the 2026-12-22 close (29 December
expiry):

| | Lakh | Short straddles | Short strangles | Hedged with futures | Naked calls | Naked puts | Naked futures | Older |
|---|---|---|---|---|---|---|---|---|
| NIFTY | 3,032 | 9 % | 42 % | 7 % | 26 % | 14 % | 2 % | 0 % |
| BANKNIFTY | 354 | 3 % | 41 % | 9 % | 28 % | 16 % | 2 % | 0 % |

FYERS's OI at 15:29 is 3-11 % (NIFTY) and 1-3 % (BANKNIFTY) above the exchange's closing OI of the same day; the
split is scaled to the official one.

## What it cannot show

- Who holds a position, or that two legs belong to one account.
- Hedges of shares, of other expiries or of other indices, and spreads: they are in the naked rows.
- Legs opened more than 15 minutes apart, or across two windows: naked too.

    python3 research/oi/study_uses.py --data <altair-data>
