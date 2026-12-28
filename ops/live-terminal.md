# Live terminal: streaming prices, paper orders and live models

The Terminal opens on a live market watch that ticks, and it starts the live feed
by itself. Orders are **paper** by default: + and − open a GETS-style order
window, and fills come from the live bid and ask. Switch **LIVE** on in the
Terminal and the same window sends **real orders to FYERS**, within limits you
set, through the order router (see *LIVE orders* below). The live models run on
the same stream and paper-trade (demo-trade) their own signals by themselves.

```
FYERS socket ──►  altair_price_service --live ──► 127.0.0.1:7421 ──► Terminal (watch, chain, 50-level depth, T&S, orders)
(+ the 50-level book)  (or --sim [--date D])                     └► altair_live_engine ──► data/live/ ──► Models, Arbitrage
Terminal (LIVE on) ──► data/order_intents.jsonl ──► altair_order_router ──► FYERS orders API ──► data/live_orders/
```

## Running it (market hours)

1. **Log in for the day** on **Brokers** with **Log in to FYERS**, or let
   the 08:30 FYERS auto-login (`broker/tools/fyers_auto_login.py`) do it.

   If a login can't start, the reason appears under the button. For example,
   "app credentials are not saved yet" puts the cursor in the form that fixes
   it, and the login link is shown with a **Copy** button.
2. **Open Terminal.** The live feed has no button: from **09:00 to 15:45 IST,
   Monday to Friday**, the Terminal runs `altair_price_service --live --go
   --until 15:45` by itself whenever nothing streams (checked every 30 s), and
   stops it at 15:45:
   - FYERS only: the feed needs today's FYERS session.
   - A feed that exits with an error (no FYERS login today, a holiday) is
     tried again five minutes later; the status line says why.
3. **The models start by themselves** once the feed streams. There is no
   Start or Stop button and no start time: `altair_live_engine` paper-trades
   every model all session (09:15 to 15:10 for entries, square-off at 15:20,
   records written until 15:40), the cross-exchange arbitrage, the OHL
   threshold rule and the option arbitrage included. If the engine exits it is
   started again 15 s later.
   - Tick **Price UNVERIFIED expenses** to have expenses charged while
     `config/charges.toml` is unverified (the engine restarts with it). Every
     figure is then marked UNVERIFIED. The paper orders follow the same tick box.
   - Unticked, expenses are refused, as in every demo, and P&L is gross.
4. **When the market is shut,** open **SIMULATION** (beside Find) and pick a
   day, a start time and a speed, then **Start SIM** (**Stop SIM** ends it). A
   live feed running is stopped first and the schedule brings it back once the
   SIM stops. The previous closes are the session before that day. When
   `dataset/` holds that day's 1-minute bars, NIFTY, BANKNIFTY and INDIA VIX
   follow them minute by minute: a Brownian bridge lands on every real close.
   Every price is marked **SIM**, and nothing learned from it is evidence about
   the market.

From a shell, the same steps:

```
altair_price_service --live            # dry run: says which broker it would use, writes the universe
altair_price_service --live --go       # live, FYERS only, until 15:35 IST (--until HH:MM)
altair_price_service --fyers --go      # the same, spelt out
altair_price_service --sim --date 2026-09-24 --from 10:00 --speed 30   # that day, simulated, 30x
altair_live_engine [--unverified-costs] [--date 2026-09-24]   # stops at 15:35 on the feed's clock, or a quiet minute after 15:30
altair_live_engine --latency-ms 250 --quote-age-s 10 --entry-timeout-s 60 --max-positions 80 \
                   --max-gross 1e8 --max-daily-loss 2e5 --max-margin 1e7 --gate-z 1   # the defaults, spelt out
altair_live_engine --record                      # also write the session tape (data/live/tapes/; GBs a day)
altair_live_engine --replay data/live/tapes/2026-09-24-091012.tape   # run it again; must come out identical
altair_paper_report                              # daily mark-to-market, intervals, multiple testing
altair_exec_study --tape data/live/tapes/2026-09-24-091012.tape   # shortfall, markouts, passive fills
altair_charges_check --note note.csv             # config/charges.toml against a real contract note
altair_readiness                                 # the gates before any money (enables nothing)
```

Credentials:
- **FYERS:** `data/fyers_session.json`, or on a headless host
  `ALTAIR_FYERS_CLIENT_ID` and `ALTAIR_FYERS_ACCESS_TOKEN`.

## The Terminal

- **Simple view / Advanced view** (`desktop/simple_mode.hpp`): one switch for
  the whole app, on the Terminal's top bar, on Start here and on Demo Trading.
  Simple is the default and is kept per user. Nothing is computed differently,
  only shown:

  | Screen | Simple view shows |
  |---|---|
  | Watch | Symbol, LTP, change, change %, bid, ask, volume, and a line of what to press |
  | Option chain | CE LTP / bid / ask, strike, PE bid / ask / LTP |
  | Models | Model, state and why; positions and trades with the net after expenses; a line saying what the page is |
  | Demo Trading (backtests) | Every strategy's verdict in one line, and the summary tabs only |

  Advanced view shows every column and tab as before: OI, IV, Δ, VV ±, depth
  quantities, the readings panel, the expense heads, and the trade-by-trade
  and filter views.
- **Start here** (first in the sidebar, `desktop/start_page.hpp`) is ALTAIR in
  plain words. It shows:
  - what is running right now: prices, LIVE or paper, the models, a halt;
  - the Terminal in five things;
  - every strategy's test result in one line: what it made after costs, and
    what to do with it.
- **Views:** the market watch (F4) in the main area, Enter on a scrip for its
  option chain, with depth and time & sales of the selected scrip beside it.
  **Models** is Ctrl+M.
- **The book at full height:** depth and time & sales share a splitter. Drag
  the handle down, or double-click *MARKET DEPTH*, and the book takes the
  whole height: all fifty levels at once in compact rows. Double-click again
  for the trades.
- **Equity prices.** NSE and BSE cash scrips stream under FYERS's own names,
  looked up by exchange token in FYERS's public symbol masters
  (`public.fyers.in/sym_details/NSE_CM.csv`, `BSE_CM.csv`, cached in
  `data/live/fyers_masters/` once a day). Building the names ("-EQ", "-A") was
  wrong for scrips outside the NSE EQ series and BSE group A, about 18,500 of
  21,800: FYERS refused them and their rows stayed empty. A name FYERS still
  refuses is named on the status line ("FYERS does not know …").
- **The book shows five levels from the quote feed and fifty from TBT.**
  FYERS's depth topic carries exactly five levels (30 fields). The service
  once read it as if it had fifty, so levels six onward showed ask prices as
  bids and sizes as prices; it now reads five, and levels 6–50 come only from
  the 50-level (TBT) feed while that is fresh.
- **Prices and books, every 30 s.** The price service subscribes each
  instrument's price topic first and its depth topic a second later, in
  separate frames, as FYERS's own SDK does. Every 30 s it logs how many
  instruments have a price, how many have a book and how many have a fresh
  50-level book, and names the first ones with no price yet. The status line
  shows the same ("prices 182/190 · 50-level books 6", then "no price yet:
  …"). Everything the service prints goes to `data/live/price_service.log`
  (the previous run's to `price_service.prev.log`): send it when prices are
  missing.
- **Symbol search** matches anywhere in a symbol ("nifty" offers BANKNIFTY and
  FINNIFTY too) and, for equities, the company name ("tata" offers TATAMOTORS
  and TATASTEEL; the list shows both). The loader looks only at the chosen
  symbol's contracts, not the whole master, so typing does not stall.
- **Watchlists are a dialog: Ctrl+S.** Load, Save, Save as, Delete, Import,
  Export. The status line names the active list.
- **The message bar** (bottom, four lines, newest last) carries every order
  log: paper orders placed, executed, rejected and cancelled; LIVE requests
  and what FYERS made of them; the order router's lines (its limit refusals);
  HALT/RESUME; every **DEMO** fill the models take (from
  `data/live/paper/fills.csv`, netted arbitrage legs marked); and every **RMS**
  refusal by the engine's risk gate (position, per-model, gross notional,
  margin and daily-loss limits, a halt, a stale feed) and the engine's own
  square-off and roll notes (from `decisions.csv`). F10 opens the full log.
- **Adding a scrip by keyboard: Shift+S** opens the scrip selection on
  **Exchange** with its list dropped. **Tab** / **Shift+Tab** walk Exchange →
  Segment → Symbol → Expiry → Type → Strike → Add, dropping each list (a greyed
  field is skipped: for equity, Expiry, Type and Strike); Tab on a list takes
  what is highlighted; **Enter** adds.
- **Adding a scrip:** **Insert** (or **＋ Add scrip**) opens the GETS Add Scrip
  window. It narrows the way GETS does: **Exchange** (NSE, BSE, NFO) →
  **Instrument** (EQ; FUTIDX, FUTSTK, OPTIDX, OPTSTK) → **Symbol** → **Expiry**
  → **Option type** (CE/PE) → **Strike**. Each list holds only what
  `data/instruments.csv` has under the choices before it, and the window shows
  the one contract they name (trading symbol, lot, tick, token) before **Add**.
  The quick-add box beside it still takes a typed symbol. The scrip goes into
  `data/live/watchlist.csv`.
  - The feed picks it up within a few seconds: SIM adds it in place, and FYERS
    reconnects with it.
  - **Delete** removes the selected scrip; right-click → *Restore removed
    scrips* brings removed ones back.
- **MCX and currency (prices and paper orders only).** The loader's
  Exchange list has **MCX** (segment FO: futures and options) and NSE has
  **CD** (currency; BSE's CD appears when the master lists BSE currency). They stream from FYERS with the 5-level book; real orders
  for them are refused by the Terminal and the order router.
  - **Lots in units.** The master says lot 1 for both, so
    `live/contract_units.hpp` holds what a lot is: CRUDEOIL 100 barrels, GOLD
    100 (1 kg quoted per 10 g), SILVER 30 kg, NATURALGAS 1,250 mmBtu, COPPER
    2,500 kg, and so on (96 % of the MCX contracts in the 2026-10 master). An
    underlying not in the table does not stream. The table is from the
    exchange specifications and is **unverified**: check "lot N" on the
    selection line against MCX's contract page before trusting P&L.
  - **Currency is quoted per 100 units.** INR pairs (USDINR, EURINR, GBPINR,
    JPYINR) have four decimals and the price wire carries whole paise, so
    they are shown per 100 of the base: USDINR at 83.4525 is **8,345.25**, a
    strike of 83.50 is 8,350, and a lot (1,000 USD) is 10 of them. Exact, and
    orders, books and P&L agree. Cross pairs and bond futures do not stream.
  - **Hours.** The feed runs to 23:59 IST while the watchlist holds MCX and
    to 17:05 for currency (otherwise 15:45).
  - **Expenses.** MCX futures pay CTT and MCX's charge; currency its own
    lines (`config/charges.toml`); BSE currency is charged at NSE's rates (no
    BSE currency line). An MCX option is unpriced: there is no
    commodity-options line.
- **Positions are only in Alt+F6.** The net position window holds:
  - the paper book;
  - *Broker account · GETS*: positions and funds, Greek watch, portfolio
    Greeks, simulation, expenses, trade history, RMS, movers and indices.

  These are priced live from the stream. The account snapshot is fetched by
  itself every minute while the window is open; there is no Refresh button.
- **F11+F12** halts at once (again, with a reason, resumes); there is no halt
  button or toolbar.

### Keys (GETS / ODIN)

| Key | What |
|---|---|
| **+** or **F1** | Buy order window for the selected scrip (blue) |
| **−** or **F2** | Sell order window (red); F1/F2 inside it switch side |
| F3 | Order book. Shift+F1 cancels, Shift+F2 modifies, Shift+F3 cancels every pending order |
| F8 | Trade book |
| Alt+F6 | Net position |
| F5 / F6 / Shift+F9 | Market picture (every level the feed sends: fifty from FYERS) and snap quote |
| Shift+F7 | Security information |
| F10 | Message log |
| Insert / Delete | Add Scrip window (Exchange → Instrument → Symbol → Expiry → Option → Strike) / remove a scrip |
| Shift+S | Scrip selection: Exchange with its list open; Tab / Shift+Tab through the dropdowns, Enter adds |
| Ctrl+S | Watchlists: load, save, save as, delete, import, export |
| Ctrl+F | Find in the watch |

### Paper orders

- **Fills follow the market, not the last trade.** An order meets the market
  250 ms after it is placed, on the feed's clock, and fills only against a
  **fresh** quote: one stamped within 10 s of the feed's clock, from a feed that
  is still updating. It is never filled at the last trade.
- **MKT** takes the ask (buy) or the bid (sell). It walks the book (five or
  fifty levels) when that is fresh, and fills no more than the size shown. The rest keeps
  working, and the order book shows filled/qty and the average price. With no
  fresh bid or ask, a market order is **rejected**, and the reason gives the
  quote's age. An index is refused.
- **LMT** rests until the book crosses it, then takes only the levels inside
  the limit. It never fills at a price the book did not show.
- Quantity is whole lots and a limit is on the tick; anything else is refused,
  and the refusal is in the order book.
- **Positions** net per scrip and product. Realised P&L is taken on what
  closes. The open part is marked at a fresh bid (long) or ask (short). With
  no fresh quote it is **unmarked**, and its net is shown as unavailable.
  **Square off** sends a paper market order for the net quantity.
- **Expenses** are charged per fill through `risk/cost.hpp` (brokerage as in
  the demos). Unpriced is shown as unpriced, not zero. A net that would need an
  unpriced expense is shown as **unavailable**, not as gross P&L.
- **Persistence:** `data/live/paper/manual_orders.csv` (an event log) and
  `manual_trades.csv`, appended and flushed.
  - A restart rebuilds the book.
  - A day order left open from an earlier day shows as expired.
  - Only one Altair window writes the book (`manual.lock`). A second window
    refuses orders and says why.
  - If a write fails, new orders are refused and the message log says which
    file.

### LIVE orders (FYERS, real money)

**Off by default.** The **PAPER** button on the Terminal's top strip switches
LIVE on:
1. It asks for the limits, and for **LIVE** typed out: the most lots per order
   (default **1**), the largest order value (price × quantity, default
   Rs 25 lakh: one index-future lot), the most orders today (20), the most open
   at once (5), a loss today at which new orders stop (Rs 5,000), and how far
   a limit may be from the last price (3 %).
2. It writes `data/live_trading.json` (armed, until 15:30 IST today, the limits)
   and starts `altair_order_router`. The button turns red: **● LIVE**.
3. Now **F1/F2** (and + / −, and a click in the chain) open the same order
   window, marked **LIVE · FYERS**. **Every order asks for a confirmation** that
   shows it in full (side, lots and quantity, symbol, exchange, MARKET or the
   limit, product, validity, value). Only then is a request appended to
   `data/order_intents.jsonl`.
4. The router sends it only if **all** of these hold, and otherwise refuses it
   and says why (Live orders, the message log F10, `journal.jsonl`):
   - LIVE is on and not expired; no halt (F11 + F12) is in force; a FYERS session exists;
   - market hours (09:15–15:30 IST, weekdays);
   - the token is in today's universe and its symbol and exchange match;
   - product: CNC or MIS for equity (NSE or BSE), NRML or MIS for F&O;
   - lots ≤ the per-order limit; a limit on the tick and within the band of
     FYERS's last price (a fresh `/data/quotes` read);
   - value, orders today and open orders within their limits;
   - today's P&L from FYERS positions read, and above the loss limit.

   Then the dispatch gate (`oms/broker_dispatch_gate.hpp`) issues a permit and
   rechecks it immediately before the POST: a changed arm file, a kill or a new
   login voids it.
5. **Nothing is retried.** A send with no reply or no order id is looked for in
   the FYERS order book by its tag (`AL` + 16 hex digits); if it is not there
   after three reads it is marked **NOT PLACED** and never sent again.
6. **Live orders** (button on the strip) lists every request today and what
   became of it: REFUSED, PENDING, OPEN, FILLED (with the average), CANCELLED,
   REJECTED (with FYERS's message), UNCERTAIN, NOT PLACED. **Cancel selected**
   and **Cancel all open** go through the router.
7. **Switching LIVE off** (click the red button) writes `"armed": false`:
   orders are paper again at once. Orders already at FYERS stay there; cancel
   them in Live orders.
8. **The halt** (**F11 + F12** together, anywhere; `data/kill_request.json`)
   refuses every new request, cancels every open order the router placed and
   switches LIVE off. F11 + F12 again opens Resume, which asks for a reason.

**Strategies that send their own orders: a PAPER / LIVE switch for every model.**
Every model the engine runs has its own switch, **PAPER by default**:
- the **Mode** button at the end of its row on **Models** (PAPER, **● LIVE**,
  *LIVE (off)* when it is set to LIVE but the Terminal's LIVE is off or halted,
  *PAPER only* for Option arbitrage, which opens with option buys). To LIVE asks
  for a reason and **LIVE** typed out; back to PAPER is at once;
- the same rows in the LIVE dialog (scroll), each with its own caps: lots a leg,
  rupees a leg, entries today, and a loss today at which it stops entering. A
  strategy newly ticked LIVE there needs the reason too.

The switches are kept in `data/live_trading.json` by the model's key
(`live/strategy_keys.hpp`: its name, lower case, hyphenated; Arbitrage and OHL
keep `arbitrage` and `ohl`), and stay there after LIVE goes off or expires, so
the next day starts from them. Every change is logged with who, which way and
why in `data/live_orders/mode_changes.jsonl` (and the message log, F10).

**The Terminal's PAPER / LIVE button is the master switch.** While it says
PAPER, nothing real is sent by anyone, whatever the strategies' switches say;
F11 + F12 halts everything and cancels what is open.

A strategy switched to LIVE sends its entries **without asking**, through the
same router, and only while all of these hold:
- the feed is FYERS's live market. Never the SIM, never a replay;
- LIVE is on and not expired, nothing is halted, and its own loss today is
  above its cap.

How it sends:
- **Entries.** The legs of one decision are sized together, keeping their
  ratio, to the most the caps allow. The router's ceiling is 50 lots an order,
  and a stock's lot is one share, so a real arbitrage leg is at most 50 shares
  whatever the demo trades. Then the legs go back to back as **IOC limits at
  the touch**.
- **A leg that does not fill.** The legs that did fill are sent straight back
  out and recorded as a legging loss.
- **The arbitrage pair is two legs.** Once both legs have filled, no exit is
  sent: the long on one exchange and the short on the other are left to the
  clearing corporation to net, and the pair is recorded as one round trip
  (FYERS's average buy and sell prices, the two fills' expenses). If one leg
  filled more than the other, the difference is sent back out. **Check the
  first day's contract note and the FYERS positions screen:** if FYERS shows
  the two MIS legs as separate open positions at 15:20, its auto square-off
  will add two more fills that this record does not show.
- **Exits.** A **DAY limit 0.5 % through the touch**, for what really filled
  and is not already on its way out. Exits are never refused by the strategy's
  caps.

The router takes a strategy order's own limit as its reference price instead
of asking FYERS for a quote (about 100 ms saved per leg), and polls the queue
every 5 ms while armed.

**Never buy an option.** The router refuses every option BUY that does not
close a short: it reads FYERS positions at that moment and lets a BUY through
only up to the short FYERS shows in that symbol, less buys already working.
This holds for a person's order and a strategy's exit alike. Selling an
option to open is the only way in.

**FYERS's side (SEBI retail-algo rules, from 1 April 2026).** FYERS accepts API
orders only from an API app of the new kind (its app id ends in -200) whose
**static IP is whitelisted** in the FYERS API dashboard; an order from any
other IP is rejected by FYERS and shows here as REJECTED with FYERS's message.
Whitelist the EC2 server's Elastic IP there before the first LIVE order. The
router sets `offlineOrder` false (no AMO) and tags every order `AL…`.

**Records.**
- Every real request a strategy writes is logged with its reasoning in
  `data/live_orders/strategy_orders.jsonl` (model, key, entry or exit, side,
  lots, limit, why), by the same intent id as the router's journal.
- Every real round trip is written to `data/live_orders/strategy_trades.csv`
  with FYERS's average prices, gross, expenses and net. Expenses the schedule
  cannot price are shown as *unpriced*, never as zero.
- The **Arbitrage** page (*NSE ↔ BSE record*, *Option arbitrage record*) and
  the **Threshold** page show each strategy's round trips, **Demo | Real**,
  with totals with and without expenses.

**Test with one lot first**, and watch it in Live orders and in the FYERS app.
`altair_order_router --dry-run` checks every request and shows the exact order
body it would send, sending nothing. Orders placed by the router appear in the
FYERS order book with the tag `AL…`.

## What streams

The universe is built at feed start from `data/instruments.csv` (built from the FYERS masters)
and `config/universe_nifty50.csv`. It is written to `data/live/universe.csv`.

| Group | What | Depth |
|---|---|---|
| Indices | NIFTY 50, NIFTY BANK, INDIA VIX | — |
| Futures | the nearest two NIFTY and BANKNIFTY futures | 50 levels |
| NIFTY / BANKNIFTY options | nearest expiry, ATM ± 20 strikes, CE and PE | ATM ± 5: 50 levels |
| NIFTY 50 | the 50 stocks | 50 levels |
| NIFTY 50 · BSE | the same stocks' BSE listings (`BSE:<SYM>-A`): the arbitrage's other leg | best bid/ask |
| Stock futures | each stock's near and next future (stat-arb trades and rolls these) | — |

That is about 370 symbols, well under FYERS' 5,000 per socket.

**The 50-level book.** FYERS sends it on a second socket (`feed/fyers_tbt.hpp`:
protobuf, decoded without a library and pinned by messages the official SDK
encoded). FYERS sends it for **NSE equity and F&O only** (BSE, MCX and
currency get five levels), and for few symbols at once: **one on its Standard
plan**, five a connection on Prime. So the 50-level book follows the scrip on
screen: the Terminal writes `data/live/depth_request.csv` when the selection
changes, and the price service moves its slot to it within a second
(unsubscribe the old, subscribe the new, on the open socket). With nothing
asked, the slot holds the near futures. `--depth50 N` sets the slots (default
1; at most 5 on one connection); `--depth50 off` keeps the 5-level book only.
The depth title says which you are looking at: "50 levels (FYERS 50-level
book)", "5 levels — asking FYERS for 50…" for the first seconds, then why not
(a BSE scrip, an index, or FYERS sent none: check the plan and the log). A diff carries only the levels that moved, each
with its position in `num` (0–49); the official SDK (fyers-apiv3 up to
3.1.18) writes them by their index in the message instead, which corrupts
every level a sparse diff skips. That was the "wrong prices after level 5":
this decoder had copied the SDK, and now places each level at its `num`.
While an instrument's 50-level book is fresh it
replaces the HSM's five levels; if FYERS refuses a subscription the reason is
printed and that instrument keeps five. The HSM socket sends five
levels; SIM sends fifty.

- **Identity:** everything is published under the ALTAIR instrument token the desktop
  already uses. FYERS tickers are the same trading symbol prefixed `NSE:`, and any
  ticker FYERS does not know is printed at start.
- **ATM:** fixed when the feed starts, from a FYERS quote (falling back to the last
  close in `dataset/`). ±20 strikes leaves room for a 2-3 % day. Beyond that,
  restart the feed.
- **Late joiners:** a terminal that connects mid-session gets the whole board at
  once, so no illiquid strike sits blank until it next trades.
  - The board is sent as **Snapshot** frames to that terminal alone, stamped
    with the stream's current sequence number.
  - Terminals already connected never see them. To a running terminal, a
    replayed trade would look like a fresh print.
- **One thread owns the bus.** Sources (FYERS, SIM) push each update
  into a ring. The bus's thread publishes, accepts subscribers and flushes;
  there is no lock on the path.
  - A full ring makes the source wait. It never drops.
  - A slow *subscriber* is coalesced by the bus (oldest frames first) and sees
    a sequence gap.
- **Socket reads never block a stop.** The FYERS socket reads asynchronously in short
  slices.
  - A stop, the session's end, or 30 s with no frame at all (not even a
    heartbeat) ends a read at once.
  - The feed reconnects if the session isn't over. It used to stop after 60 s.

Each instrument carries three frame types:
- trade: LTP, last quantity, volume and OI;
- quote (`server/quote_payload.hpp`): OHLC, previous close, best bid/ask with
  sizes, ATP, total buy/sell, circuits and last-trade time;
- book: up to fifty levels a side (five from the HSM socket).

## The watch in detail

- **Market watch:**
  - One row per instrument: LTP (with ▲/▼), change, % change, bid qty, bid, ask,
    ask qty, LTQ, volume, ATP, OI, open, high, low, previous close, LTT and the
    day's trade count.
  - A price that moves flashes green or red. Every frame updates its row as it
    arrives; painting is coalesced to 10 a second.
  - Grouped by the table above, searchable and sortable.
- **Depth & trades:**
  - Every level the feed sends (fifty from the FYERS 50-level book, else
    five), with order counts and the totals under them.
  - Time and sales: every trade of the selected instrument, newest first, stamped
    in IST to the millisecond.
- **Option chain:**
  - OI, volume, LTP, bid and ask per side.
  - IV and Δ inverted from the market mid with Black-76. The forward is the near
    future's mid, carried back to the options' expiry.
  - The ATM strike is marked and in-the-money halves are shaded.
  - **VV ±** (beside the strike): the out-of-the-money option's market IV
    minus its vanna-volga IV, in vol points (`analytics/vanna_volga.hpp`;
    Castagna & Mercurio 2007).
    - The smile is priced from three of its own strikes: the 25-delta put,
      the ATM and the 25-delta call.
    - Red + is dear and green − is cheap, against that expiry's own smile.
    - Greek Watch shows the same for each leg (**VV IV**, **Rich/cheap**)
      while the chain shows that leg's underlying and expiry.
    - It is a consistency check across one expiry, not a forecast.
- **Status line:** LIVE, REPLAY or SIM from the frames' own flags, plus frames and
  sequence gaps. The feed's own state (`data/live/feed_status.json`) sits alongside,
  so "why is nothing ticking" has an answer.

## The models (Terminal → Models)

Each is the research rule run forward (see `live/models.hpp` and
`app/live_direction.hpp`). Where live differs from the backtest, the model's row
says so.

| Model | What it does | Held |
|---|---|---|
| Vol band (HAR) | HAR forecast of today's σ, realised so far, the 80 % close band and the BANKNIFTY/NIFTY ratio z, recomputed every minute | trades nothing |
| Strangle 80% NIFTY / BANKNIFTY | from 09:20 (and until the last entry at 15:10), sell the 80 % band's two edges (nearest streamed expiry, one lot each, at the bid) | intraday, out at 15:20 |
| … stop2x | the same, buying a leg back at the first 5-minute close where its premium doubled | intraday |
| Direction AR(2), ARMA(1,1), Logistic, Ridge, GBDT, Vote | at each of 10:15, 11:15, 12:15, 13:15 and 14:15, forecast to the 15:20 square-off (each hour its own walk-forward calibration); trade one NIFTY future lot at the first hour where q·gain − (1−q)·loss − cost clears zero by `--gate-z` (1) standard errors | intraday |
| Pairs BANKNIFTY/NIFTY | 250-day spread; every 15 minutes from 09:30 to 15:15, in at \|z\| ≥ 2, out at ≤ 0.5, stop at 4 | carried, rolled on expiry |
| Stat-arb NIFTY 50 | Avellaneda-Lee s-scores with today's return as the last day; every 15 minutes from 09:30 to 15:15, open at ±1.25; one lot of each stock future | carried, rolled, out after 60 sessions |
| Cross-exchange arbitrage | on every quote: when one exchange's bid beats the other's ask (NSE vs BSE, same stock) by the two fills' expenses (each exchange's own charges) and 2 bp, sell at the dear bid and buy at the cheap ask, for the lower of the two visible quantities; the clearing corporation nets the pair (no exit, no exit expenses), so each pair is one round trip; the same stock again only after 5 s and fresh quotes on both | netted at once |
| OHL | at 09:15:00 plus one second, on every near future: open = high → sell one lot, stop at high + 0.5 %; open = low → buy one lot, stop at low − 0.5 %; from 1.5 % in profit a stop trails 0.25 % behind the best price (`live/threshold.hpp`) | intraday, out at 15:20 |
| Option arbitrage | on every quote: put-call parity against the same-expiry future (conversion / reversal) and box spreads, entered when the lock beats every leg's expenses and spreads in and out plus 3 bp; the order book's imbalance orders the legs (the one about to move first) and holds back a lock its book leans against; unwound when under 0.5 bp is left (`live/option_arb.hpp`) | carried (NRML) until the gap closes |
| Desk trader | at 10:30, reads every model above, `altair_trader`'s call for this session (`data/verified/altair_trader/days.csv`) and the vol premium's latest reading (`data/verified/vol_premium/signals.csv`), and lists each on its card. A source votes only once it has committed by its own rule: a model holding NIFTY futures one way, or `altair_trader`'s call when it beats its cost and was made at the previous close (within 4 days). Options, other underlyings and relative-value models are noted, not counted; the vol premium is shown only. The majority trades one NIFTY future lot on paper; a tie or no votes, no trade (`live/desk_trader.hpp`). Refresh its inputs after each close with **Refresh daily call** on Demo Trading (ops/demo-trading.md). PAPER unless switched to LIVE (Mode, on Models) | intraday, out at 15:20 |

**At the touch.** "The touch" is the best bid and the best ask on screen. Every
model here buys at the ask and sells at the bid, so a round trip pays a whole
spread plus the expenses of two fills. Edges at a few minutes are a few basis
points, which is why the short-horizon models show a loss after the touch and
expenses even when they call direction better than chance. The answer is not
to hope: it is the tick tapes and `altair_tune` below, judged net of every
expense.

**The Arbitrage page** (left bar) is cross-exchange only: the manual pair must
be the same stock on NSE and BSE, and the page shows the arbitrage model's
reading of every pair (best edge first), what it holds, and whether demo
trading is on.

**Direction models in more detail.** They run only the 10:15-to-close track. At one
and five minutes the curriculum measured break-even accuracy at 80-99 %, and no
model came close. The 10:15-to-close track is the one the research shortlisted.
- q is not the model's own stated probability. It comes from a walk-forward
  calibration of the model's past calls (three years of 5-minute history,
  re-walked at every start), with its standard error.
- gain and loss are what the model's right and wrong calls actually moved,
  in units of the day's volatility, learned from the same walk-forward
  (shrunk toward a normal's √(2/π) while few), each with its standard error.
  A model that is right on small moves and wrong on big ones is caught here;
  the old (2q − 1)·E|r| could not see it.
- The gate takes the call when value − z·se > 0, se by the delta method over
  q, gain and loss. When it stays shut, the row and `decisions.csv` say by how
  many basis points, with every input.
- **Nothing is fitted at 10:15.** The models are fitted on the history before
  the session starts (and fingerprinted into the bundle); at 10:15 they only
  predict, in a few milliseconds.
- Hyperparameters are tuned on an inner fold of the training rows, with the
  scaler fitted on those rows only: the outer test rows never shape a choice.

**Paper fills** (`live/paper.hpp`). A decision becomes a working order.
- It meets the market `--latency-ms` (250) after the decision.
- It fills only against a quote no older than `--quote-age-s` (10), at the
  touch: a buy at the ask, a sell at the bid. It walks the book (five or fifty
  levels) when that is fresh.
- It fills no more than the size shown. The rest keeps working, as a partial
  fill.
- It is **never filled at the last trade**. With no executable quote, an
  entry is refused or keeps working.
- **Entries time out.** An entry not filled within `--entry-timeout-s` (60) is
  cancelled — never filled late, even by a quote that arrives after the
  deadline before any trade has moved the clock. An exit decided while an
  entry is part-filled withdraws the rest and sells only what filled. If it was one leg of a decision (a strangle or a pair), the legs
  that did fill are unwound, so no leg is left on alone.
- **Exits never expire.** An exit works until it fills, however long the
  market stays unquoted. The page shows the position as *closing*, since when
  and why.
- Every fill is charged through `risk/cost.hpp`. A round trip with an unpriced
  fill has **no net**: the trade row leaves it blank, and the summary says
  "net unavailable".
- Open positions are marked at a fresh bid (long) or ask (short). With no fresh
  quote they are not marked.

**One risk check before every entry.** An entry is refused when any of these
holds:
- the feed is stale;
- decisions are paused after a trade gap;
- the ledger can't be written;
- `data/kill_request.json` exists (the halt, F11 + F12);
- it is an intraday entry after 15:20;
- the position count (`--max-positions`, also 60 per model) would be exceeded;
- the gross notional (`--max-gross`) would be exceeded;
- the **margin estimate** (`--max-margin`) would be exceeded, or a leg held or
  new cannot be priced (`live/margin.hpp`: conservative, **not SPAN** — futures
  at scan + exposure, short options NSE-shaped with no credit for premium or
  hedges, long options at premium);
- today's loss is past `--max-daily-loss`;
- it would **buy an option to open** (Smit's standing rule: options are sold
  only). This holds for every model, whatever its own code does; buying a
  short option back to close it is an exit and is never refused;
- the model has already had 30 entries allowed in the last 60 s of feed time
  (the order-rate limit: a model looping on a bad signal stops here).

**Exits are never refused.**

**Brackets: exits the paper book watches** (`LivePaperBook::set_bracket`,
the idea of nautilus_trader's order emulator). A position can carry a stop
and a target (rupees a unit, or a share of the entry), a trailing stop (a
give-back from the best mark since entry), a time stop, and a group. They are
checked on every quote of the instrument against the price the exit would
deal at (a long's bid, a short's ask) and on the clock for the time stop; the
exit's reason names the rule and the numbers. One leg's bracket firing closes
every position of the same model in the same group. Brackets are not
journaled: a model sets them again after a restart. The **books straddle and
the 16-delta strangle** use one: both legs are bought back once either leg's
ask is 50 % above its sale price (`--straddle-leg-stop PCT`, 0 = off; it is on
the tape for replays). The plain straddle stays the control, without a stop.

**Clock and schedule.**
- **The feed's clock.** Everything runs on the feed's own time stamps, never
  the wall clock. That is why a simulated session at 30× decides exactly as a
  live one would.
- **Roll and square-off.** 15:15 rolls carried positions whose contract expires
  that day; 15:20 squares off intraday ones.
  - These are **obligations**, not moments. They run on the first minute at or
    after their time, so a feed that jumps from 14:40 to 15:25 still rolls and
    squares off (the reason says "overdue").
  - The square-off is re-checked every minute after 15:20.
  - If the feed stops, its clock stops too. A **watchdog** on the machine's
    clock (live feeds only) submits the overdue exits, and they fill as soon as
    quotes return.
- **The clock moves before a tick is used.** The clock advances to a trade's
  time first: the previous minute closes and its models decide, and a new
  session resets. Only then does the trade enter its bar.
  - A late print for a minute already closed is refused and counted. It is
    never written into history.
- **Trade gaps pause decisions.** A lost trade frame means today's bars are
  incomplete: a sequence jump, or trades that went by while the engine was
  reconnecting.
  - No model decides until one whole clean minute has passed. Obligations still
    run.
  - Snapshot frames (a late joiner's baseline) set prices but never enter a bar.
- **The engine's socket is read on its own thread** (`app/live_feed_reader.hpp`),
  so a slow minute in a model never makes the bus drop frames for it.
- **Staleness.** No new position opens while the feed is stale (30 s without a
  frame).
- **The day ends itself.** At `--until` (15:35) on the feed's clock, or — since
  the market stops printing at the close and the feed's clock with it — after a
  quiet minute past 15:30. With no feed at all it stops a minute after `--until`
  on the machine's clock, and at midnight at the latest: its contracts and
  forecasts are its own day's.
- **A restart resumes.** The book is rebuilt from the journal; a strangle
  restarted after 09:20 takes up the legs it sold (its stop still watches
  them), and a late start is reported as such, never back-filled.
- **Direction models trade the horizon they were trained on.** They are trained
  and calibrated on 10:15 to the **15:20** close (`SessionInputs::exit_minute`),
  the square-off they are held to, not 15:30.

## Files (`data/live/`, git-ignored)

| File | Written by | What |
|---|---|---|
| `universe.csv` | price service | what streams, and under which token |
| `depth_request.csv` | Terminal | the scrip on screen (`fyers,token`): the 50-level slot moves to it |
| `feed_status.json` | price service | source (fyers or sim), state, counts, last error; every 30 s instruments subscribed, priced, booked, with a fresh 50-level book, and the first with no price |
| `price_service.log` | Terminal (the feed's output) | everything the price service prints this run; `price_service.prev.log` the run before |
| `watchlist.csv` | Terminal (Insert / ＋ Add scrip) | scrips added to the watch, by ALTAIR token; the price service streams them |
| `watch_removed.csv` | Terminal (Delete) | scrips removed from the watch |
| `paper/manual_orders.csv` | Terminal | every paper order and each change of state (+ / − orders) |
| `paper/manual_trades.csv` | Terminal | every paper fill, at the bid or ask it dealt at, with expenses |
| `engine_state.json` | engine, every second | each model's state, signal and reason, and the open positions |
| `paper/journal.csv` | engine | **the record**: every fill (open or close, quantity, price, expenses, decision time), appended and flushed. A restart rebuilds the book from it. A tree from before the journal resumes once from `open_positions.csv`, and those positions become the journal's first rows |
| `paper/trades.csv` | engine | every round trip: date, model, symbol, side, qty, entry and exit, gross, expenses, net (blank when unpriced), why in, why out, LIVE/SIM, VERIFIED/UNVERIFIED/UNPRICED |
| `paper/fills.csv` | engine | every fill, at the bid or ask it dealt at |
| `paper/open_positions.csv` | engine | what is held, for people; replaced in one step, never deleted first |
| `paper/decisions.csv` | engine | every model decision and refusal, at the feed time it was taken, with the gate's numbers |
| `paper/margin.csv` | engine | the margin estimate at every minute's close, for the book (`ALL`) and per model |
| `paper/marks.csv` | engine | each held position's mark at 15:29 (the mid): what the paper report marks carried positions to |
| `sessions.csv` | engine, at exit | one row per session: its feed (LIVE, SIM, or NONE when it saw no frame), frames, trade frames lost, gaps, halts, latency p50/p99/p99.9, tape, bundle, exit code |
| `bundles/<day>/bundle-<id>.json` | engine | what the session was built from (see below), and `oos-<id>.csv`: every walk-forward call behind the calibration |
| `tapes/<day>-<time>.tape` | engine `--record` | the session tape (see below) |
| `replay/<tape>/` | engine `--replay` | a replay's own files; never the live ones |
| `replay_checks/<tape>.json` | engine `--replay` | did the replay reproduce the recorded session's rows? |
| `report/` | `altair_paper_report`, `altair_exec_study`, `altair_readiness` | the report, the execution labels, the readiness verdict |
| `paper/engine.lock` | engine | held while it runs: a second engine on the same tree refuses to start |
| `paper/manual.lock` | Terminal | held by the window that writes the paper book |

LIVE trading's files are in `data/` (git-ignored too):

| File | Written by | What |
|---|---|---|
| `live_trading.json` | Terminal (LIVE switch) | armed or not, until when, the limits |
| `order_intents.jsonl` | Terminal (a confirmed LIVE order), Operations ticket | requests for the router, one JSON line each |
| `live_orders/orders.json` | order router, every 2 s | the router's heartbeat and every request today with its FYERS id and status |
| `live_orders/journal.jsonl` | order router | every request, refusal, body sent (no credentials), reply, status change and cancel |
| `live_orders/cancels.jsonl` | Terminal (Live orders) | cancel requests, by FYERS id or all |
| `live_orders/intent_cursor.txt` | order router | how far it has read, and the request ids it has seen (never sent twice) |
| `live_orders/router.lock` | order router | one router at a time |

**Writes are acknowledged** (`live/ledger.hpp`). A row counts as written when
the file took it (appended and flushed). If a write fails:
- the rows are kept and retried every second;
- a write that failed part-way is cut back to the last whole row first, so the
  retry writes each row exactly once;
- the views (trades, fills, decisions, margin, marks) wait while the journal
  cannot be written: none shows a fill the record lacks;
- the engine is **halted** (no new entries) until they land;
- at exit, unwritten rows make the engine exit with status 4.

Files are replaced with one rename. The old file is never deleted first.

## Reproducing a session: bundles, tapes and replay

**The bundle.** Every session writes `bundles/<day>/bundle-<id>.json`:
- a digest of every history series and file it read: the 5-minute and daily
  bars, the stat-arb history, the universe, the charges, and the ledger it
  resumed from;
- the options it ran with;
- for the direction models: the features, the scaler, what each fit chose,
  its parameters where they print, a fingerprint of the fitted function (its
  call on every training row), the calibration and the learned gain and loss.

The id is the digest of all of it, so two sessions with one id were built from
the same inputs and fitted the same models. `oos-<id>.csv` beside it keeps every
out-of-sample walk-forward call.

**The tape** (`live/tape.hpp`, **on by default**; `--no-record` turns it off).
Every byte off the bus, in order, plus the controls the machine set, where they
took effect: stale, kill request, halt, watchdog, connect and disconnect. It
starts with the options (the tuned settings included), the universe, the
charges, the starting ledger and the bundle. A live day is gigabytes (a SIM
morning at 20× was 2.2 GB), so only the last `--keep-tapes` days (5) are kept
in `data/live/tapes/`.

**Tuning: `altair_tune`** (`app/live_tune.hpp`). FYERS history is one-minute
bars, which cannot judge a strategy that lives at the touch. The tuner replays
the tapes instead:
- **Strategies:** the arbitrage (margin over costs, how long a pair may wait),
  OHL (stop, trail start, trail), the option arbitrage (margin to enter,
  when to unwind), and every **OBI trader** (`obi_<under>_<A-D>_<fut|opt>`,
  16 of them): the OBI5 threshold and how long it must hold (A, B), the time
  stop (C, D), the target (futures: target and stop scaled together; options:
  the premium fall), and for option sales **resting at the ask against
  hitting the bid** (`passive` 1 / 0).
- **Tapes:** the engine's (`data/live/tapes/`) and the recorder's
  (`data/store/tapes/<date>/`), oldest first. `--strategy` takes a key or a
  prefix (`obi`, `obi_banknifty`, `obi_nykaa_C`).
  The engine records the same bus the recorder does, so a day both kept is
  counted once: the source with more bytes that day, all of its pieces.
- **One pass a tape:** every grid point gets its own engine, so a tape is read
  once however large the grid.
- **Kept per tape:** each tape's results go to `data/live/tune/cache/` under a
  fingerprint of the code (hashed at configure time), every grid point, the
  latency, the tape's size and `config/charges.toml`, `obi_underlyings.csv`
  and `nse_holidays.csv`. A later run reads them back instead of replaying, so
  a night replays only the new day; `--fresh` replays everything.
- **Walk-forward over the days:** each test day takes the setting that was
  best on the days before it, net of expenses.
- **When a setting is written.** It goes to `config/model_params/<key>.toml`
  only after **5 recorded FYERS days**, and only if out of sample it beat the
  defaults *and* made money, *and* its daily net survives the Romano-Wolf
  adjustment for the whole grid (p < 0.10).
- **Otherwise** the defaults stay and it says why. The engine prints which
  settings it runs with at start.
- **Kept out of it:** SIM tapes (unless `--allow-sim`, for trying it out),
  and the straddle sellers (one decision a day on forecasts that are not on
  the tape: they are judged on the recorded chains).
- **Latency** (`--latency-ms 50,250,1000`): the first value is the verdict;
  the others re-run everything and go to `data/live/tune/latency.csv`, to show
  how much of a result survives a slower path, or a co-located one. The feed
  lag (receive time minus the exchange's stamp on each print; FYERS stamps to
  the second) is printed for every run.

`data/live/tune/<key>.csv` holds every day × setting, and
`data/live/tune/<key>_stats.csv` the stats sheet of every setting
(`live/trade_stats.hpp`): net, gross, expenses, cost share, trades, hit rate,
average win and loss, expectancy, profit factor, daily Sharpe and Sortino,
max drawdown, Calmar, average hold, and the 1 s / 10 s / 60 s markouts of the
entries (negative at 1 s: the fills are being picked off).

**The OBI option quoter** (`live/obi_quoter.hpp`, "OBI quoter BANKNIFTY" and
one per stock in `config/obi_underlyings.csv`). hftbacktest's OBI market maker
cut down to the house rule that options are only sold. It keeps a sale
resting at the ask of the put and of the call two strikes out of the money,
and leans away from the side the near future's book threatens:
- future OBI5 >= +0.30 (bids heavy): the call quote is pulled, the put stays;
- future OBI5 <= -0.30 (asks heavy): the put quote is pulled, the call stays;
- in between: both are offered.
A leg is also pulled while its own book is bid or its spread is over 6 ticks.
A quote is placed only when a 10 % fall in the premium pays both fills'
expenses plus 2 % of the premium. A filled sale gets a bracket: bought back at
the ask once the premium is 10 % down (target) or 25 % up (stop), or after
15 minutes. An unfilled quote times out with the book's entry timeout and is
offered again at the new ask. After a losing trade that leg rests a minute.
Rs 5,000 a day halts it. Quoting runs 09:20-15:00, and only once the session's
first trade print has dated the day. Every quote, pull and exit goes in the
decision log with its numbers. `altair_tune --strategy obiq_banknifty` sweeps
the pull level, the target and how far out it quotes. Paper only, and not
validated: NSE pays no maker rebate, so any edge has to come from the spread
and the decay after STT and charges.

**Choosing the OBI stocks: `altair_obi_select`** (`app/obi_select.hpp`). The
idea is the Kalshi market maker's market selector: score every candidate on
what it did and trade only the best. It replays one recorded session (the
latest, or `--day`) and scores every NSE stock book on the tape (the NIFTY 50
cash books; BSE twins and the indices are left out) by
`0.5 × rank(value traded) + 0.3 × rank(touch depth in rupees) + 0.2 × rank(tight spread)`,
each a rank among the candidates, sampled at most once a second in session
hours. A stock needs 300 samples (`--min-samples`) to be scored.
- The ranking always goes to `data/live/obi_selection.csv`.
- `--write` rewrites `config/obi_underlyings.csv` with the best `--top`
  (default 3, counting `--keep`); `--keep NYKAA` keeps a stock with its
  current row. A new stock gets target = max(8 ticks, 4 × its median spread),
  stop = half, safety = one tick, as a starting point for
  `altair_tune --strategy obi_<stock>`.
- Restart the price service and the live engine afterwards: the price
  service streams the futures and chain of exactly the stocks in the file.
- Dropping a stock is safe: the OBI traders square off at 15:20, so nothing
  is left working or held on a stock taken out.
- Nothing chooses on its own: run it after the close, read the ranking, then
  `--write`.

**Passive option sales** (`LivePaperBook::open_passive`,
`book/queue_fill.hpp`). The OBI option sellers rest their sale at the ask
by default. The paper book fills a resting order only as a resting order can
fill: it joins the back of the level; trades at its price eat the volume
ahead first; a shrink the trades do not explain is cancels, taken from ahead
of it with probability f(front) / (f(front) + f(back)), f(x) = x³ (the
probability queue model of hftbacktest); a trade through its price fills it
up to what printed; a bid rising to its price takes the rest. It fills at its
own price, and is cancelled unfilled after the entry timeout. Futures and
every exit stay at the touch. The cube is not fitted yet: it is pessimistic
until real resting fills say otherwise.

**The replay** (`--replay TAPE`). The same engine, fed the tape, into
`replay/<tape>/`:
- it refuses when today's inputs no longer make the recorded bundle (exit 5;
  `--force-replay` runs it anyway and names what changed);
- the journal, fills, decisions, margin and marks come out **byte for byte**
  as the session wrote them;
- it checks this itself against the recorded ledger (`--verify-against`) and
  writes the verdict to `replay_checks/`; a replay that differs exits 6.

`app/tests/live_replay.sh` proves it in CI: a simulated morning, stopped and
restarted mid-way, both sessions replayed twice.

## Cores and priorities (`config/latency.toml`)

The price service, the engine and the order router read `config/latency.toml`
at start and print what they did (`bus: core 2, highest`).
- **Process:** nice -5 when the service is allowed to raise its priority;
  otherwise it says so and runs on.
- **Memory (`lock_memory`, on):** `mlockall`, so nothing the service touched is
  ever paged out. Only when the memlock limit is unlimited
  (`sudo ops/tune_host.sh --go`, then log in again); under a finite limit it
  says "memory not locked" rather than risk an allocation failing later.
- **Realtime (`realtime`, off):** pinned threads at highest / time_critical run
  `SCHED_FIFO` 20 / 40 instead of a nice value. Needs the rtprio limit from
  `tune_host.sh`, and is best with the roles on isolated cores.
- **Threads:** each latency-critical thread is pinned to a core and raised:
  - the price bus's owner;
  - the FYERS socket and decoder;
  - the 50-level book;
  - the engine;
  - the router.
- **"auto":** leaves cores 0 and 1 to the system and the DCV desktop and hands out
  the rest, most critical first. Nothing is pinned with fewer than four cores.
- **The host:** `sudo ops/tune_host.sh` (a dry run; `--go` applies) isolates
  cores 2.. from the scheduler, the timer tick and device interrupts, reserves
  hugepages, turns on busy polling and raises the limits above.
  `altair_latency_probe` reports what is in effect and measures the FYERS round
  trip and the timer wake-up jitter (`data/verified/latency/probe-<day>.txt`).
- **Refusals:** a refused call is reported and the service runs on. A typo in
  the file is an error naming its line, and the defaults are used.

## Measuring it

- **`altair_paper_report`** (`live/report.hpp`). Daily **mark-to-market** net
  per model and for the book: cash moved plus the change in what is held,
  valued at the 15:29 marks. A day whose holdings have no mark is reported
  unmarked, and its P&L carried into the next marked day.
  - Drawdown, turnover, capital (the peak margin estimate), and return on it.
  - A split by India VIX regime (terciles of the previous close).
  - 95 % intervals from a **moving-block bootstrap over days**, drawn jointly
    for all models.
  - p-values adjusted for having tested every model: **Romano-Wolf**
    (step-down, from the same joint draws) and Holm.
  - A **stress** case: expenses ×1.5 plus 2 bp of every rupee traded.
- **`altair_exec_study`** (`live/exec_study.hpp`). For every fill, from the tape
  that saw it:
  - implementation shortfall against the decision's mid;
  - the spread then;
  - markouts at 1, 5, 30, 60 and 300 s;
  - whether a passive order at the touch would have filled within 1, 5, 30 or
    60 s. This counts the queue ahead and the prints at or through the price,
    so it is a lower bound: cancellations ahead are not seen.

  Horizons past the tape's end are unknown, never zero. These are the labels
  for execution research.
- **`altair_charges_check --note NOTE.csv`** (`app/charges_check.hpp`). A real
  contract note, normalised to one CSV shape, priced order by order exactly as
  the paper engine prices, and reconciled **head by head** (brokerage, STT,
  exchange, SEBI, stamp, IPFT, GST; signed, engine minus note). The finding
  goes to `data/verified/charges_check.json`.
- **`altair_readiness`** (`live/readiness.hpp`). The gates before any money,
  each with its evidence. Only LIVE sessions count: SIM proves the plumbing.
  - **Operational:**
    - enough sessions, with clean exits;
    - feed loss negligible;
    - worst-session p99 latency inside bounds;
    - no recent halts;
    - tapes recorded;
    - recorded sessions replayed identically;
    - every bundle on disk.
  - **Economic, per model:**
    - enough marked days, with every fill priced;
    - an edge that survives Romano-Wolf;
    - the edge still there under the stress case;
    - a bounded drawdown.
  - **And for everything:**
    - a contract note that agrees with the charges;
    - capital measured with **SPAN**. This build cannot do that, so the gate
      stays shut.

  It enables nothing by itself: LIVE orders depend only on the Terminal's
  LIVE switch and the limits you set (see *LIVE orders*). It is the evidence
  to read before switching it on for anything bigger than a one-lot test.

## Limits, stated

- **Stat-arb needs daily closes in `data/pairs/<symbol>/1d`.** Run
  `ops/linux/fetch.py universe --go`. Until then it abstains and says why.
- **History through yesterday matters.** The vol band, strangles, pairs and
  direction models read `dataset/` for HAR, the spread and the walk-forward. Keep
  it current (`altair_dataset_update` or `altair_fyers_history`).
- **The engine must be running by 09:15** to catch the 09:20 strangles and the
  10:15 direction decisions. A late start is reported, not back-filled.
- **The strangle sells the nearest streamed expiry at the real bid.** The backtest
  sold a monthly contract at a modelled price, so the two are not the same trade.
- **SIM proves nothing about the market.** SIM P&L is the simulator's random walk
  (between real minute closes, on a past day); it shows the plumbing, not an edge.
- **A past SIM day uses today's contracts.** The instrument master lists live
  contracts only, so the chain on a simulated past day is today's expiries,
  valued at the simulated clock.
- **Paper fills take what is shown.** A paper order takes the displayed size at
  the touch (or the levels of the book). It never queues behind other size, and never
  moves the market. A real order of size would do both.
- **The arbitrage is a demo.** Real NSE/BSE gaps last milliseconds and are
  taken by co-located firms; this one acts 250 ms after a quote over a home
  connection. BSE legs are charged at the NSE schedule (`app/demo_costs.hpp`
  has no BSE rates), and FYERS' BSE symbols are assumed group A (every NIFTY
  50 stock is).
- **The 50-level book is one scrip at a time on a FYERS Standard plan.** The
  limits (1 symbol Standard, 5 a connection Prime, NSE equity and F&O only)
  are FYERS' published ones; the feed prints any refusal, so check the log the
  first day.
- **LIVE orders are the router's limits, not FYERS' RMS.** The router refuses
  what breaks the limits you set; FYERS can still reject an order (margin,
  circuit, a holiday), and its reason is shown.
- **Capital is an estimate.** `live/margin.hpp` errs high on purpose (no hedge
  or premium credit). The exchange's SPAN files are not loaded, so readiness
  keeps its capital gate shut.
- **Marks are mids at 15:29, not settlement prices.** A carried future's daily
  P&L is against the 15:29 mid, not the exchange's settlement price (the last
  half-hour VWAP).
- **Contract-note history, historical lot sizes and bid/ask history** are not
  in this tree. They need a broker's or the exchange's files: `altair_charges_check`
  reads a note once one is copied in.
