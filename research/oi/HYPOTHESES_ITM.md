# A big new position in an in-the-money option: does the index follow? (2026-12-28, before any outcome)

Smit, 28 December: "Under OI I saw large order in ITM ce option that was I guess 62400ce. After that market gave a rally. I
wanted to capture one such moment also."

**What it was.** BANKNIFTY 62400 CE, 09:17 to 09:19: 2,752 lots traded, OI 110,310 to 136,590 (+876 lots, +24%), 1,081 lots
bought at the ask and 969 sold at the bid, the index at the day's low (62,442 at 09:19:08). BANKNIFTY then went to 62,843 by
09:35 and 63,405 by 14:56. One such rally proves nothing; the question is what came after the others.

**Seen before this was written:** the numbers above, and how often and how fast the OI of in-the-money options grows on the
recorded days (sizes only). No move of the index after any of those minutes, except 28 December's, which is the example and
is not in the test.

**Data.** The recorder's minute files (altair-data `bars/`, `flow/`) of the 21 sessions from 2026-11-04 to 2026-12-24, nearest
expiry (NIFTY weekly, BANKNIFTY monthly). BANKNIFTY also from FYERS's own OI history (`fyers_oi/chain`) on the 8 sessions from
2026-11-25 to 2026-12-04 without a recording; it has no trade side.

**Event**, known at the end of minute t:
- a call at least one strike in the money (spot above its strike by 100 points, NIFTY 50), or a put likewise;
- its OI grew by at least 700 lots in three minutes, NIFTY 15,000 (sizes that come about 1.6 times a day in either index;
  28 December's had 876);
- the first of its side: later ones of the same index and side within 30 minutes are the same event.

**Call:** a call event says up, a put event says down. Two readings:
- *A, any:* as it stands on the screen;
- *B, bought:* only when more lots were bought at the ask than sold at the bid in the three minutes, as on 28 December.

**Outcome.** The index from the close of minute t+1 (the monitor needs that minute) to 30 and 60 minutes later and to 15:25,
signed by the call, less the average signed move from the same minute of the day over the index's other sessions. 12 tests:
2 readings x 2 indices x 3 horizons. A reading holds when that mean is above zero with one-sided p < 0.05 after Holm over
the 12 (bootstrap by day, 10,000 draws). The hit rate and the 15-minute move are shown next to it.

**The trade** (sell only), for every reading: one lot of the at-the-money put after a call event, call after a put event,
sold at the close of minute t+1, bought back at the same three horizons or at twice its price, at the quoted half-spread
and all charges. It is compared with the same sale at the same minute on the index's other sessions. It becomes a trade idea
only if its reading holds above, its net is above zero and it beats that comparison.

**What it is not.** The order-flow test locked in HYPOTHESES_ENGINE.md reads the near future and the calls and puts bought at the
money. Nothing of that is computed here, and its rules stay as they are.

**What follows either way.** OI Live shows such an event the minute it is there, with the record of this test next to it, and logs
each one with what the index did. That log is the fresh evidence.

## The live log's test (registered 2026-12-28, before its first day)

The run gave a lead (RESULTS_ITM.md): reading B, 30 minutes, +0.10% over the usual move in both indices, on 19 and 15 events. 28
December by the same rule: 9 events, 5 right, the sales -825 rupees. From 29 December on OI Live writes every event down when it is
first seen (altair-data `research/oi/live/itm_orders.csv`), before what follows is known.

- **One look**, when both indices have 30 events of reading B in that log, or after the close of 31 March 2027, whichever is first.
- The event, the entry, the 30 minutes and the sale as above; nothing about them changes until then. An event first seen after
  minute t+1 had ended (`made`) is entered at the close of the minute in which it was seen.
- Two tests, one an index: the mean signed move less the usual one from the same minute of the log's other sessions, one-sided t-test
  on the days' sums, Holm over the two.
- **Holds**, and the sales' net is above zero and above the usual sales': a trade idea on OI Live for that index, still on paper.
  **Fails:** the alert goes off for that index; the line on OI Live and the log stay.
