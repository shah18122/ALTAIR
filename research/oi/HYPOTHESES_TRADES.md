# Option-selling trade ideas for the OI live tab: pre-registration

Written 2026-12-22, committed and pushed BEFORE `study_trades.py` is run. Asked by Smit on
2026-12-22: "merge all these things, and make it simplified, can you suggest trade too, only option
trading but, do backtest also", then "use this ema only if its profitable, because i consider its a
technical parameter".

Sell only: no option is ever bought to open (standing rule). NIFTY weekly, BANKNIFTY monthly. One lot
(NIFTY 65, BANKNIFTY 30, today's sizes in every year). Gross (no costs) and net are both reported;
pass or fail is judged on net.

## Data
- NSE daily F&O files (allowed "if needed" since 2026-12-10; FYERS serves no expired options), the
  git-ignored cache of `fetch_nse.py`, 2019-01-01 .. 2026-12-22: open, high, low, close, settle,
  contracts and OI of every NIFTY / BANKNIFTY index option and future.
- FYERS index daily (altair-data merged/spot + candles/): the index open of the entry session, and the
  daily closes the EMA is computed on.

## The trade (as HYPOTHESES_TIMEFRAMES.md variant B unless said here)
- **Decided on the evening of t, sold at the open of t+1.** Contract: the nearest expiry after t
  (NIFTY: option expiry, weekly; BANKNIFTY: index-future expiry, monthly); a contract NSE re-dates is
  followed under its new date (option_paths.py redated / follow).
- **Strikes, picked at the open of t+1** among the contract's listed strikes:
  - `straddle`: ATM call + put, ATM = the listed strike nearest the index open.
  - `strangle`: the call strike above the open nearest open x e^(+m) and the put strike below it
    nearest open x e^(-m), m = s x sqrt(T), s = the ATM straddle's Black-76 implied vol at the close of
    t, T = sessions from t to expiry / 252 (about one standard deviation to expiry).
  - `OI walls` (new): the call strike above the open with the largest call OI at the close of t, and
    the put strike below the open with the largest put OI at the close of t (same contract; a tie goes
    to the strike nearer the open).
  - `EMA side` (new, Smit's rule): the ATM put when EMA 9 > EMA 21 of the index's daily closes up to
    and including t, else the ATM call; no trade when they are equal. EMA = pandas ewm(span, adjust
    False), as research/oi/engine.py.
  - `put`, `call`: the ATM put, the ATM call, every day (the plain legs the EMA side is compared with).
  - `straddle IV>=RV`, `strangle IV>=RV`: the straddle / strangle only on evenings when s >= the HAR
    forecast of realized vol over the hold (research/s1_straddle: futures_rv, har_forecasts; horizon 1
    session for hold 1, sessions to expiry, capped at 30, for hold E; annualized). Smit's standing
    "sell when IV >= RV" rule.
- **Entry**: each leg's open at t+1. A leg with no trade at t+1 means no trade that day (listed).
- **Holds**: `1` = bought back at the close of t+1 (same day); `E` = held to expiry, settled at the
  intrinsic value on the final settlement price. A leg with no trade on a day is valued at its settle.
- **Stop** (new): `none`, or per leg at `2x` its entry price. On every session of the hold: a leg that
  opens at or above its stop (sessions after the entry) is bought back at that open; else a leg whose
  high reaches the stop is bought back at the stop. The other leg stays on. A leg with no trade that
  day cannot be stopped. The daily high does not say when it came, so a touched stop is filled at its
  price, plus the usual slippage.
- **One position at a time per rule**: a rule enters again only on a session after its last exit.
- **Costs** (research/oi/timeframes.py charges(), 2026 rates): slippage 0.25% of the price (at least
  0.10 point) each side traded, STT 0.15% of the sell premium, exchange 0.03503% each side, SEBI Rs
  10/crore, stamp 0.003% on buys, Rs 20 an order, GST 18% on brokerage, exchange and SEBI. A leg that
  settles at expiry has no exit charges; a leg bought back at its stop pays them at the stop price.
  Stress: 2x slippage, reported.

## Trials
8 structures (straddle, strangle, OI walls, EMA side, put, call, straddle IV>=RV, strangle IV>=RV) x 2
stops (none, 2x) x 2 holds (1, E) x 2 indices = **64 trials**. Evenings 2019-02-01 .. the last evening
with an entry session in the files.

## Pick on dev, judge on the holdout
- Dev = evenings 2019-02-01 .. 2022-12-31. Holdout = evenings 2023-01-01 on.
- Daily series per rule as study_timeframes.py: each trade's net points / F on its exit day, 0 on
  other days.
- **The pick, per index** = the rule with the highest dev Sharpe among the rules with net > 0 in dev
  and at least 40 dev trades. Chosen before the holdout is computed.
- **The pick PASSES** only if: holdout net > 0; its holdout Newey-West t (5 lags) gives a one-sided p
  below 0.05 after Holm over the two picks; and PBO (CSCV, 16 blocks, the 64 full-period series) < 0.5.
  Also reported for every trial: gross, costs, net, dev / holdout, win rate, trades, worst trade, max
  drawdown, 2x slippage, Deflated Sharpe over the 64 trials, and every trade.
- **The OI live tab suggests a pick that PASSES**, in the words of its rule, with its holdout numbers.
  An index whose pick fails shows "no trade suggested" with the reason.

## Does the EMA earn its place (Smit: only if profitable)
For each index, hold and stop: the EMA side's holdout net per trade minus the mean of the plain put's
and call's (same index, hold, stop); Welch t; Holm over these 8. **The EMA stays in ALTAIR's OI screen
and trade ideas only if** the EMA side's holdout net is > 0 **and** it beats the plain legs at Holm p <
0.05 in at least one of the 8. Otherwise it is removed from the screen and from every trade idea.

## Do OI walls or IV>=RV add value (reported)
- OI walls minus strangle, holdout net per trade, same index / hold / stop; Welch t; Holm over 8.
- Straddle IV>=RV minus straddle, strangle IV>=RV minus strangle; Welch t; Holm over 16.
- With a 2x stop minus without, every structure; reported only.

## Already seen
The straddle and the 1-sd strangle at the open, without a stop or a gate, were run on these same years
(variant B of HYPOTHESES_TIMEFRAMES.md; NIFTY same day +Rs 8.2 L and +Rs 6.2 L net per lot
2019-26), and the IV>=RV gate on straddles in research/s1_straddle. Their holdout numbers are known,
so for them this holdout is not fresh. New here: the OI-wall strikes, the EMA side, the stop and
picking on dev only. **The real out-of-sample is forward**: from 2026-12-23 the OI live tab logs each
day's suggestion and its result (data/research/oi/live/trade_ideas.csv, pushed to altair-data).

## What would not count
Changing a rule, the stop level, the split or the pick after seeing results; picking on the holdout;
dropping years. The full table is published whatever it shows.

## Addendum, 2026-12-22 evening: more days from FYERS (written before its numbers)
Smit: "no we need banknifty also, and how about we check fyers data also for checking more than these
17 days".

Known when this was written: RESULTS_TRADES.md. Both picks PASS the test above. The tab's own extra bar
(entries 5% lower and stops 5% worse) dropped BANKNIFTY; that 5% was a guess, not a measurement, and the
recorder's own tape had both BANKNIFTY legs on only 4 days. FYERS has more: the one-minute bars of the
whole option chain, saved every day before the contracts expire.

**Data.** altair-data fyers_chain/<day>/<INDEX>_1m.csv.gz, every full session saved from 2026-10-29 on
(2026-11-08, the evening session, is out); bid and ask from chain_snap/<day>/0920.csv.gz.

1. **What fills really are.** Each index's pick on every FYERS day, contract, strikes and evening inputs
   exactly as the backtest. A leg is sold at the 09:16 price (close of its first traded minute from 09:15,
   09:20 at the latest); its stop is watched on every later minute; the rest is bought back at 15:25. A
   stop is filled two ways: *at the stop* (at the minute's open when it opened above), and *late*: at the
   close of the minute that touched it, when that is worse.
   - entry slip = mean over legs of 1 - 09:16 price / NSE official open
   - stop slip = mean over stopped legs of late fill / stop price - 1
   - spread = mean over legs of half the 09:20 bid-ask spread over the mid, less the 0.25% a side the
     costs already charge
   Each is floored at 0.
2. **The bar for a trade idea on the tab** (replaces 5% / 5%): the pick PASSES the pre-registered test, and
   its holdout net is still above 0 with every entry lower by 2 x (entry slip + spread) and every stop
   filled 2 x stop slip above its price. Twice what was measured, because these are two calm months.
3. **If BANKNIFTY does not clear it**: its rule is picked again on dev only, the same way, among its 32
   rules with those doubled slips charged in dev too, and judged once on the holdout with them. The plain
   holdout nets of those rules have been seen by now, so that would be weaker evidence, and the tab would
   say so.
4. The FYERS days' own result (net, days won, both stop fills) is reported beside the daily files' result
   for the same days. Two months of days cannot pass or fail anything.

### What the first pass measured, and addendum 2 (2026-12-22 evening, written before any re-pick is run)
Measured on the FYERS days as defined above: NIFTY 20 days with both legs, entry slip 1.95%, stop slip 8.95%
(8 stops; one of them, on an expiry day, 45%), spread within the costs; BANKNIFTY 26 days, entry slip 0.89%,
stop slip 1.00% (4 stops), spread 0.24% over the costs. Both picks made money on those days with either stop fill. By the table of
RESULTS_TRADES.md the doubled slips take NIFTY's pick below 0 on the holdout and leave BANKNIFTY's above it
(the exact numbers come from the run). So the index that needs step 3 is NIFTY, not BANKNIFTY.

Step 3 therefore applies to whichever index fails the bar in step 2, with one correction made before
running it: one slip for every rule is wrong, because an ATM straddle loses less of its price in the first
minute than a 1-sd strangle. Each rule is charged **twice its own measured slips**:
- entry slip = 1 - (sum of its legs' 09:16 prices) / (sum of their official opens) over the FYERS days on which
  all its legs traded by 09:20 (weighted by price: that is what a cut of every entry by one percentage does to
  the money); spread = (sum of half spreads) / (sum of mids) at 09:20 less 0.25%;
- stop slip = (sum of late fills) / (sum of stop prices) - 1 over its stopped legs, or over all rules of the index
  when it had fewer than 5; no stop, no stop slip;
- each floored at 0, then doubled; a rule held to expiry has the slips of the same rule held one day.

The pick = the best dev Sharpe among the index's 32 rules with net > 0 and 40+ dev trades, all after its own
doubled slips. Shown on the tab only if its holdout, after the same slips, has net > 0 and a one-sided
Newey-West p < 0.05. Weaker evidence than the first pick, because the plain holdout nets of these rules
have been seen; the forward log decides.

## Addendum 3, 2026-12-28 morning: slips by days to expiry (written before its numbers)
Why: research/costs/RESULTS.md (27 December) found that near expiry the official open, the first print and the
price this backtest sells at, is far above what can be sold at 09:16, and on other days it is not. Addendum 2
charged each rule one entry slip, weighted by price over all days, and that hid it: 0.00% for NIFTY's ATM straddle,
the idea the tab shows ("+5.52 L at the measured fills").

**Seen before this was written:** everything above; research/costs/RESULTS.md; and a scratch run this morning on
the FYERS days to 24 December (23 NIFTY and 29 BANKNIFTY days with a rule's legs):
- The first minute of NIFTY's ATM straddle. Strikes fixed at the open, 09:16 price against the official open: 4.0%
  lower on average with 0-1 sessions left (7 days, s.e. 4.6), 0.8% higher with 2 or more (16 days, s.e. 1.5). The
  at-the-money premium itself (ATM at the open against ATM at 09:16): 9.1% lower (s.e. 3.5) and 0.3% lower (1.5).
- A fair ATM straddle loses 4-5% of its price in that minute on expiry day and 1.5-2% the day before: the first minute
  carries 7-10% of a session's variance (index minutes 2019-26). The backtest pays for that with the index's moves in
  the minute; a sale at 09:16 does not.
- The same-day straddle and 1-sd strangle with the 2x stop, before any slip, split by sessions left (dev / 2023 on,
  Rs lakh). NIFTY straddle: 0-1 left +2.89 / +4.52, 2+ left +0.78 / +1.73; NIFTY strangle: +1.80 / +1.67 and +1.35 /
  +1.22; BANKNIFTY strangle: +0.71 / +0.71 and +0.49 / +1.85.

So the choice below is not blind, and this holdout has been looked at many times. It corrects the tab; it is not new
evidence. The forward log is.

**Slips**, per index and structure, in two groups of sessions left to expiry after the entry day: near = 0 or 1, far =
2 or more; measured on the FYERS days to 2026-12-24 on which every leg traded by 09:20.
- *Entry* = mean over the days of 1 - (sum of P) / (sum of the official opens). P is the leg's 09:16 price put back to
  the index level of the opening prints: Black-76 at the leg's own 09:16 implied vol and the opening forward. Forwards
  by put-call parity: the official opens at the strike nearest the index open; the 09:16 prices at the strike where call
  and put are closest. No vol solves it: the plain 09:16 price. This takes the minute's index move out, so a few days
  say more, and it errs on the strict side by the fair decay above. The plain 09:16 price is reported next to it.
- *Spread* = the median half-spread over the mid at 09:16 in the recorder's book
  (research/costs/results/spread_by_minute.csv.gz) less the 0.25% a side the costs already take. Single legs take the
  straddle's, the OI walls the strangle's, BANKNIFTY's strangle (its strikes are not recorded) BANKNIFTY's straddle's; a
  group without days takes the other group's.
- *Stop* = sum of late fills / sum of stop prices - 1 over the rule's own stops in the group; with fewer than 5, over all
  rules of the index in the group; still fewer than 5, over both indices.
- A group with fewer than 5 days takes the entry slip of the other index's same structure and group.
- Each part is floored at 0. A position takes the slips of the group of its entry day.

**Rules:** the 32 of each index as before, and the 16 same-day ones once more with "only when 2 or more sessions are left"
(no entry on expiry day and the day before): 48 an index. EMA rules cannot be picked (decided above).

**Bar, as in addendum 2:** every rule is charged twice its own slips, and both indices are picked again: the best dev
Sharpe among the rules with net > 0 and 40+ trades in dev. It is shown on the tab only if its holdout after the same
slips has net > 0 and a one-sided Newey-West p < 0.05. An index whose pick fails shows no trade; on a day the shown rule
does not trade, the tab says so.

## Addendum 4: a machine that sells 5 seconds after the open (2026-12-28, before the run)

Most of the same-day premium is on expiry day and the day before (NIFTY straddle, 2023 on: +4.52 of +6.25 lakh), and a
sale at 09:16 does not get it: by then the opening price has fallen. No person is faster, but ALTAIR's engine is: on paper it
sells at the bid from 09:15:00 on. The question: how much of the official open does the bid 5 seconds in still pay, and
does a rule that trades near expiry hold at that price.

**Seen before this was written:** addendum 3, and two of the paper engine's own NIFTY straddle sales: 15 December (expiry
day) 183.25 at 09:15:00, official open 180.15, 174.85 at 09:16; 28 December (the day before) 213.55 at 09:15:04, 195.7 at
09:16. No other quote of the first minute.

**Price.** From the recorder's ticks (server receive time), quotes from 09:15:00 on whose bid and ask are at most a tenth of
their middle apart: a machine does not sell into a wider one. Each leg sells at the bid of its last such quote by 09:15:05,
or else of its first by 09:15:30; still none, and the day does not count. Put back to the opening forward as in addendum 3,
the forward at that moment by put-call parity from the middles at the strike where call and put are closest.
- *Loss* of a day = 1 - (sum of the legs' bids put back) / (sum of their official opens), per structure of the 2x same-day
  rule (one position a day). Days: every recorded session from 2026-11-04 to 2026-12-29.
- *Slip* per index, structure and group (0-1, 2 or more sessions left) = the mean loss less the 0.25% half-spread the
  costs already take, floored at 0. *Charged* = the larger of twice the slip and the slip plus one standard error of the
  mean loss: with this few days near expiry, twice a small number is no safety. Stops: twice the slips of addendum 3.
- Fewer than 5 days: the other index's same structure and group; there too: the 09:16 slip of addendum 3.

**Rules and bar:** the 48 rules of addendum 3 per index, picked again on dev (best Sharpe, net > 0, 40+ trades, no EMA). A
pick holds if its holdout at the charged slips has net > 0 and a one-sided Newey-West p < 0.05.

**What follows.** Run once, after the close of 29 December, so that both sessions before this weekly expiry are in.
- A pick that holds and trades expiry day or the day before: the paper engine gets it as a paper model of its own, one lot
  sold 5 seconds after the open, judged on its own live fills after 60 sessions with a sale (net > 0, one-sided p < 0.05).
  Nothing goes to real money on this backtest.
- Otherwise nothing changes. Either way OI Live keeps addendum 3's ideas: nobody sells by hand in 5 seconds.

Reported, not tested: the loss 1, 2, 10, 20, 30 and 60 seconds in, how often the bid was for a whole lot, and the holdout
with the near-expiry slip one and two standard errors worse.
