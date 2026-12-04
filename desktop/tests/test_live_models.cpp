// Acceptance tests for desktop/live_models.hpp: the live models panel.
//
// The engine's files are written by hand into a temporary root (the engine
// itself is tested in live/tests/test_engine.cpp); the prices come over the
// real bus into the real client, so the tick-by-tick marking is what is
// tested, not a stub of it.
//
// No check description here may contain the substring "F" "AIL" joined.

#include "../live_models.hpp"

#include <server/price_bus.hpp>

#include <QApplication>
#include <QDir>
#include <QElapsedTimer>
#include <QTemporaryDir>

#include <boost/asio/io_context.hpp>

#include <cstdio>

namespace {

int failures = 0;

void check(bool ok, const char* what) {
    std::printf("  %s: %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) { ++failures; }
}

template <typename F>
void pump(altair::PriceBus& bus, int ms, F done) {
    QElapsedTimer t;
    t.start();
    while (t.elapsed() < ms) {
        bus.poll();
        QCoreApplication::processEvents();
        if (done()) { return; }
    }
}

void write(const QString& path, const QByteArray& body) {
    QFile f(path);
    f.open(QIODevice::WriteOnly | QIODevice::Truncate);
    f.write(body);
}

QString cell(QTableWidget* t, int r, int c) { return t->item(r, c) ? t->item(r, c)->text() : QString(); }

}  // namespace

int main(int argc, char** argv) {
    using namespace altair;
    using namespace altair::ui;
    QApplication app(argc, argv);
    std::printf("live models panel\n");
    simple_mode::use_settings(false);   // the switch in memory, not the user's settings

    QTemporaryDir root;
    QDir(root.path()).mkpath(QStringLiteral("data/live/paper"));
    // 2026-10-01 11:00 IST
    write(root.path() + QStringLiteral("/data/live/engine_state.json"), R"json({
  "engine_ns": 1790832600000000000, "source": "SIM", "stale": false,
  "margin": {"estimate": 412345, "peak_today": 692828, "limit": 10000000, "basis": "estimate, not SPAN (live/margin.hpp)"},
  "latency": {"frame_us": {"n": 10, "p50": 30.0, "p99": 587.3, "p999": 2000.0, "max": 3000.0, "mean": 40.0},
              "decision_us": {"n": 3, "p50": 100.0, "p99": 1146.9, "p999": 1146.9, "max": 1146.9, "mean": 120.0}},
  "note": "Expenses priced from an UNVERIFIED config/charges.toml (--unverified-costs).",
  "models": [
    {"name": "Strangle 80% NIFTY", "family": "option selling", "state": "in position", "signal": "short A + B",
     "reason": "Sold at 09:20.", "fields": [["band at 09:20", "22883.5 – 23198.6"]]},
    {"name": "Direction 10:15 AR(2)", "family": "direction + magnitude gate", "state": "done today", "signal": "UP to the close",
     "reason": "Gate shut: the call is worth -2.4 bp after costs.", "fields": [["calibrated q", "51.0 %"]]},
    {"name": "Stat-arb NIFTY 50", "family": "stat-arb", "state": "abstaining", "signal": "",
     "reason": "No history: 0 of 50 stocks have daily closes in data/pairs/", "fields": []},
    {"name": "OBI A futures BANKNIFTY", "family": "Order flow", "state": "watching", "signal": "", "reason": "x", "fields": []},
    {"name": "Pair trading ICICIBANK/SBIN", "family": "pairs", "state": "watching", "signal": "", "reason": "x", "fields": []}
  ],
  "positions": [
    {"model": "Strangle 80% NIFTY", "symbol": "NIFTY26O0623250CE", "token": 1001, "side": -1, "qty": 65, "lot": 65,
     "entry": 81.90, "entry_ns": 1790826600000000000, "entry_expenses": 30.50, "carry": false, "why_in": "09:20 band"},
    {"model": "Pairs BANKNIFTY/NIFTY", "symbol": "NIFTY26OCTFUT", "token": 1002, "side": 1, "qty": 130, "lot": 65,
     "entry": 23100.00, "entry_ns": 1790826600000000000, "entry_expenses": null, "carry": true, "why_in": "z -2.3"}
  ]
}
)json");
    write(root.path() + QStringLiteral("/data/live/paper/trades.csv"),
          "date,model,symbol,token,side,qty,entry_time,entry,exit_time,exit,gross,expenses,net,why_in,why_out,source,costs\n"
          "2026-09-30,\"Strangle 80% NIFTY\",NIFTY26O0623300CE,9,short,65,2026-09-30 09:20:00,70.00,2026-09-30 15:20:00,50.00,1300.00,60.00,1240.00,\"09:20 band\",\"15:20 square-off\",SIM,UNVERIFIED\n"
          "2026-10-01,\"Strangle 80% NIFTY\",NIFTY26O0622900PE,8,short,65,2026-10-01 09:20:00,61.20,2026-10-01 10:40:00,122.40,-3978.00,55.96,-4033.96,\"09:20 band, a, comma\",\"premium doubled: stop at 10:40\",SIM,UNVERIFIED\n"
          "2026-10-01,\"Direction 10:15 AR(2)\",NIFTY26OCTFUT,1002,long,65,2026-10-01 10:15:00,23100.00,2026-10-01 15:20:00,23150.00,3250.00,,,\"q 56 %\",\"15:20 square-off\",SIM,UNPRICED\n"
          "2026-10-01,\"Pair trading ICICIBANK/SBIN\",SBIN26OCTFUT,7,long,750,2026-10-01 09:20:00,800.00,2026-10-01 15:20:00,801.00,750.00,40.00,710.00,\"z 2.1\",\"z 0.4\",SIM,UNVERIFIED\n");

    boost::asio::io_context io;
    PriceBus bus(io, 0);
    PriceClient client;
    client.start(QStringLiteral("127.0.0.1"), bus.port());
    pump(bus, 3000, [&] { return client.connected() && bus.clients() == 1; });
    const auto quote = [&](quint32 tok, std::int64_t bid, std::int64_t ask, std::int64_t ltp) {
        QuotePayload q;
        q.token = tok; q.flags = kQuoteHasTop | kQuoteSimulated; q.bid = bid; q.ask = ask; q.bid_qty = 65; q.ask_qty = 65;
        bus.publish_quote(q, 1);
        PricePayload p;
        p.token = tok; p.flags = kPriceSimulated; p.last_paise = ltp;
        bus.publish(kTopicTrades, p, nullptr, nullptr, 1);
    };
    quote(1001, 9000, 9050, 9020);         // the short call: marked at the ask, 90.50
    quote(1002, 2312000, 2312020, 2312010);   // the long future: marked at the bid, 23120.00
    pump(bus, 3000, [&] { const LivePrice* f = client.price(1002); return client.price(1001) != nullptr && f != nullptr && f->has_quote; });

    LiveModelsPanel panel(&client, root.path());
    panel.resize(1300, 700);
    panel.show();
    panel.reload();
    QCoreApplication::processEvents();

    bool start_stop = false;
    for (auto* b : panel.findChildren<QPushButton*>())
        start_stop = start_stop || b->text().contains(QStringLiteral("Start models")) || b->text().contains(QStringLiteral("Stop models"));
    check(!start_stop && panel.findChild<QLabel*>(QStringLiteral("modelsRunning")) != nullptr,
          "no Start or Stop button: the models run by themselves, all session");

    auto* m = panel.models_table();
    check(m->rowCount() == 3 && cell(m, 0, 0) == QStringLiteral("Strangle 80% NIFTY") && cell(m, 0, 2) == QStringLiteral("in position"),
          "every model has a row with its state; the OBI trader and the bank pairs have their own pages");
    check(cell(m, 1, 4) == QStringLiteral("Gate shut: the call is worth -2.4 bp after costs."), "and says why it is not acting");
    {
        simple_mode::set(true);
        check(m->isColumnHidden(1) && m->isColumnHidden(3) && !m->isColumnHidden(2) && !m->isColumnHidden(4)
                  && panel.trades_table()->isColumnHidden(10) && !panel.trades_table()->isColumnHidden(11)
                  && panel.findChild<QLabel*>(QStringLiteral("modelsSimpleIntro")) == nullptr,
              "Simple: model, state and why; trades with the net; no paragraph of text");
        simple_mode::set(false);
        check(!m->isColumnHidden(1) && !panel.trades_table()->isColumnHidden(10),
              "Advanced: family, signal and every expense column back");
    }
    check(cell(m, 2, 2) == QStringLiteral("abstaining") && cell(m, 2, 4).startsWith(QStringLiteral("No history")),
          "a model without its inputs says so");

    auto* p = panel.positions_table();
    check(p->rowCount() == 2, "both open positions are listed");
    check(cell(p, 0, 5) == QStringLiteral("90.50") && cell(p, 0, 6) == QStringLiteral("−⁠559"),
          "a short is marked at the ask: (81.90 - 90.50) x 65 = -559");
    check(cell(p, 1, 5) == QStringLiteral("23120.00") && cell(p, 1, 6) == QStringLiteral("2,600"),
          "a long is marked at the bid: (23120 - 23100) x 130 = 2,600");
    check(cell(p, 1, 7) == QStringLiteral("—") && cell(p, 1, 8) == QStringLiteral("carried"),
          "unpriced entry expenses are a dash, and a carried position says so");

    // A new tick re-marks it without a new state file.
    quote(1002, 2313000, 2313020, 2313010);
    pump(bus, 1500, [&] { const LivePrice* f = client.price(1002); return f != nullptr && f->quote.bid == 2313000; });
    pump(bus, 400, [] { return false; });
    check(cell(p, 1, 6) == QStringLiteral("3,900"), "the next tick re-marks the position (23130 - 23100) x 130");

    auto* t = panel.trades_table();
    check(t->rowCount() == 2 && cell(t, 0, 1) == QStringLiteral("Direction 10:15 AR(2)"),
          "Paper trades: today's only (the pair trade is on its own page), newest first");
    check(cell(t, 1, 12) == QStringLiteral("premium doubled: stop at 10:40") && cell(t, 1, 11) == QStringLiteral("−⁠4,034"),
          "a quoted reason with a comma survives, and net is shown");
    check(cell(t, 0, 10) == QStringLiteral("—") && cell(t, 0, 13) == QStringLiteral("SIM · UNPRICED"),
          "an unpriced trade shows no expense and says UNPRICED");

    check(panel.trades_day()->count() == 3 && panel.trades_day()->itemText(1) == QStringLiteral("2026-09-30"),
          "the day picker: Today, each past day, All days");
    panel.trades_day()->setCurrentIndex(panel.trades_day()->count() - 1);
    check(t->rowCount() == 3, "All days: the whole history");
    panel.trades_day()->setCurrentIndex(1);
    check(t->rowCount() == 1 && cell(t, 0, 0) == QStringLiteral("2026-09-30"), "a past day: that day's trades");
    panel.trades_day()->setCurrentIndex(0);

    auto* b = panel.by_model_table();
    int strangle_row = -1;
    for (int r = 0; r < b->rowCount(); ++r) if (cell(b, r, 0) == QStringLiteral("Strangle 80% NIFTY")) strangle_row = r;
    check(strangle_row >= 0 && cell(b, strangle_row, 1) == QStringLiteral("2")
              && cell(b, strangle_row, 4) == QStringLiteral("−⁠2,794") && cell(b, strangle_row, 6) == QStringLiteral("−⁠4,034"),
          "P&L by model: all days net (1,240 - 4,034) and today's net");
    bool pair_row = false;
    for (int r = 0; r < b->rowCount(); ++r) pair_row = pair_row || cell(b, r, 0).startsWith(QStringLiteral("Pair trading"));
    check(b->rowCount() == 3 && !pair_row, "P&L by model leaves out the bank pairs too");
    b->cellClicked(strangle_row, 4);
    check(panel.tabs()->currentIndex() == 1 && t->rowCount() == 1 && cell(t, 0, 1) == QStringLiteral("Strangle 80% NIFTY")
              && panel.trades_model()->currentText() == QStringLiteral("Strangle 80% NIFTY"),
          "a click on a model's P&L opens its paper trades, today's");
    check(panel.status_text().contains(QStringLiteral("SIM")) && panel.status_text().contains(QStringLiteral("11:00:00")),
          "the status says SIM and the engine's clock");
    check(panel.status_tip().contains(QStringLiteral("margin est. 4,12,345 of 1,00,00,000 (peak today 6,92,828; not SPAN)"))
              && !panel.status_text().contains(QStringLiteral("margin")),
          "the margin estimate, labelled not SPAN, is on hover, not on the page");
    check(panel.status_tip().contains(QStringLiteral("p99 frame 587 µs, decision 1147 µs")), "and the engine's p99 latencies");

    {
        // One panel per model: name, state, why, legs, money; the hidden models get none.
        const QList<QFrame*> cards = panel.model_panels();
        check(cards.size() == 3 && cards[0]->property("model").toString() == QStringLiteral("Strangle 80% NIFTY")
                  && panel.models_view()->currentIndex() == 0,
              "Panels (the default view): one per model, in the engine's order, none for OBI or the bank pairs");
        const auto text = [](QFrame* f, const char* name) {
            const auto* l = f->findChild<QLabel*>(QString::fromLatin1(name));
            return l != nullptr ? l->text() : QString();
        };
        bool mode_btn = false;
        for (auto* b : cards[0]->findChildren<QPushButton*>()) mode_btn = mode_btn || b->text() == QStringLiteral("PAPER");
        check(mode_btn, "each panel has its PAPER / LIVE button");
        check(text(cards[1], "panelWhy") == QStringLiteral("Gate shut: the call is worth -2.4 bp after costs."),
              "each panel says why the model is or is not acting");
        const QString pnl = text(cards[0], "panelPnl");
        check(pnl.contains(QStringLiteral("−⁠559")) && pnl.contains(QStringLiteral("−⁠4,034")) && pnl.contains(QStringLiteral("2 trips")),
              "the panel's money: open P&L marked at the ask, net today, all days");
        bool legs = false;
        for (auto* l : cards[0]->findChildren<QLabel*>()) legs = legs || l->text().contains(QStringLiteral("short 65 NIFTY26O0623250CE"));
        check(legs, "and its open legs");
        for (auto* b : cards[1]->findChildren<QPushButton*>())
            if (b->text() == QStringLiteral("Trades")) b->click();
        check(panel.trades_model()->currentText() == QStringLiteral("Direction 10:15 AR(2)"), "Trades on a panel opens that model's trades");
    }

    std::printf("%s\n", failures == 0 ? "all live models checks passed" : "live models checks did not pass");
    return failures == 0 ? 0 : 1;
}
