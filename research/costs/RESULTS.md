# What an option fill really costs (2026-12-27)

`research/costs/fills.py --data ../altair-data` rebuilds every number here. No orders were placed:
everything is measured from what ALTAIR already records (minute mid + quoted spread of every recorded
option, 21 sessions 2026-11-04..12-24), the paper engine's own fills, FYERS 1-minute history
(2026-08-03..12-22) and the NSE end-of-day F&O file the 2019-26 backtests trade at.
NIFTY and BANKNIFTY only. Lots: NIFTY 65, BANKNIFTY 30.

## 1. Statutory charges and brokerage: right

STT 0.15% of sell premium (raised from 0.10% on 2026-04-01), NSE 0.03503% a side, SEBI Rs 10/crore,
stamp 0.003% on buys, FYERS Rs 20 an executed option order, GST 18%. The backtests
(`research/oi/timeframes.py`, `research/s1_straddle`) and the paper engine both use these; a paper fill of
65 x 49.55 is charged Rs 29.79, which is exactly the schedule. (`config/charges.toml [broker.fyers]` is
still `configured = false`; the Rs 20 lives in the research code and the engine.)

## 2. Quoted spread: the backtest's 0.25% a side is about 2x too high

Half the quoted spread, as a share of premium (median over recorded days; Rs per lot in brackets):

| | 09:16 (first minute) | 10:00-15:00 | 15:21-15:30 |
|---|---|---|---|
| NIFTY ATM straddle | 0.17% (Rs 39) | 0.11% | 0.11% (Rs 17) |
| NIFTY 1-sd strangle | 0.30% (Rs 10) | 0.17% | 0.17% (Rs 5) |
| BANKNIFTY ATM straddle (monthly) | **0.81% (Rs 354)** | 0.14% | 0.14% (Rs 59) |

One lot sits well inside the top of the book, so this is the cost of a 1-2 lot marketable order.
BANKNIFTY's first minute is very wide.

## 3. Paper engine: charged the spread, as it should be

2,677 paper option fills (13 sessions, 12-07..12-24): median fill 0.16% of premium worse than the minute
mid, against a quoted half-spread of 0.12%. Paper P&L already pays the spread; it is not flattering itself.

## 4. The real problem: the open print

The same-day lead sells at the NSE **open** print and buys back at the **close**. The close is fine (the
closing ask is within 0.2% of the NSE close). The open is not. NSE open of the ATM straddle minus the bid
we could hit at 09:16:

| NIFTY | days | median | mean | open richer on |
|---|---|---|---|---|
| straddle, 0-1 sessions to expiry | 6 | **14.5%** | 10.7% | 5 of 6 days |
| straddle, 2+ sessions to expiry | 11 | -0.6% | -1.0% | 4 of 11 |
| 1-sd strangle, 0-1 to expiry | 4 | **24.8%** | 27.3% | 4 of 4 |
| 1-sd strangle, 2+ to expiry | 6 | 0.7% | 1.6% | 4 of 6 |

FYERS 1-minute history agrees: the first print of the expiring NIFTY straddle was 19% (12-21) and 25%
(12-22) above the 09:16 price; far-dated straddles' first prints are within ~0.3% on average. Near expiry
the first trades of the day print rich and vanish within the minute. A backtest that sells at that print
books money a real order at 09:16 does not get.

And that is where the lead earns: 6.6 of the NIFTY same-day straddle's 8.2 lakh (net, per lot, 2019-26)
comes from days 0-1 sessions before expiry.

## 5. The leads re-scored (per lot, 2019-26, net of all charges)

"Real" = sell at the 09:16 bid, buy back at the closing ask, using the measured gaps by days-to-expiry
(never credited when 09:16 was richer than the open).

| lead | backtest | real (median gap) | real (mean gap) | real, 2+ DTE days only |
|---|---|---|---|---|
| NIFTY straddle | 8.2 L (t 4.1) | **-3.0 L** | -0.4 L | 1.3-1.7 L, 1,142 trades, t 0.9-1.2 |
| NIFTY 1-sd strangle | 6.2 L (t 5.9) | 1.7 L | 0.5 L | 1.0-1.8 L, 1,141 trades, t 1.3-2.3 |
| BANKNIFTY straddle | 4.5 L | -2.9 L | -6.4 L | -3.9 to -7.4 L |

Files: `results/measured_costs.csv`, `results/leads_rescored.csv`, `results/nse_prints_vs_book.csv`,
`results/spread_by_minute.csv.gz`, `results/paper_fills_vs_mid.csv.gz`, `results/open_drift_fyers_1m.csv`.

## Verdict

- Spread and charges are not what kills option selling: at 1-2 lots the backtests over-charge spread.
- The same-day NIFTY straddle lead does **not** survive real entry. Its edge was the rich opening print on
  expiry and pre-expiry days. Re-scored it is zero to negative.
- What is left: NIFTY 1-sd strangle and straddle sold at 09:16 on days 2+ sessions before expiry, about
  Rs 13-23k per lot a year, t 1-2.3. A paper lead, not a live one.
- BANKNIFTY option selling loses after real costs. Its first minute alone costs Rs 354 a lot.
- Any rule entering at the open must enter at 09:16 or later in tests, never at the open print.

## Limits

21 recorded sessions; only 6 near-expiry days carry the open-print finding (5 of 6 agree, and FYERS
history agrees). Each new recorded day sharpens it: rerun the script. What a marketable order sent at
09:15:01 would get (between the open print and 09:16) needs the raw tick tapes on the server or one-lot live
orders; neither was used.
