// Acceptance tests for desktop/oi_live_panel.hpp, desktop/oi_trade_card.hpp and desktop/alert_box.hpp: the OI live
// tab and the app bar's alert read ops/linux/oi_live.py's live.json (written here by hand into a temporary root).
//
// No check description here may contain the substring "F" "AIL" joined.

#include "../alert_box.hpp"
#include "../oi_live_panel.hpp"

#include <QApplication>
#include <QDir>
#include <QMouseEvent>
#include <QTemporaryDir>

#include <cstdio>
#include <map>

namespace {
int failures = 0;
void check(bool ok, const char* what) {
    std::printf("  %s: %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) { ++failures; }
}
} // namespace

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    QTemporaryDir dir;
    using altair::ui::OiLivePanel;
    {
        OiLivePanel empty(dir.path());
        check(empty.groups()->rowCount() == 0 && empty.strikes()->rowCount() == 0, "no file: empty tables, no crash");
        check(empty.stamp().contains(QStringLiteral("not running")), "no file: says it is not running");
        check(empty.card(0)->text().contains(QStringLiteral("No trade idea yet")) && empty.card(1)->text().contains(QStringLiteral("<b>BANKNIFTY</b>")),
              "no file: both cards say there is no idea yet");
    }
    const QColor red = altair::ui::oi_detail::bad();
    QDir(dir.path()).mkpath(QStringLiteral("data/live/oi_monitor"));
    QFile f(dir.path() + QStringLiteral("/data/live/oi_monitor/live.json"));
    check(f.open(QIODevice::WriteOnly), "write sample");
    f.write(R"({"day":"2026-12-21","made":"2026-12-21T10:16:05+05:30","status":"information only",
 "indices":[{"symbol":"NIFTY","time":"10:16","spot":25611.0,"spot_open":25560.0,"atm":25600,"pcr":0.95,"pcr_open":0.83,
   "put_wall":25500,"call_wall":26000,"max_pain":25600,
   "future":{"build":"long build-up","build_15m":"short covering"},
   "forecast":{"D":1,"F":1,"W":0,"tested":{"days":17,"n":130,"hit":0.523,"always_up":0.542,"passes":false},
               "live":{"today":{"n":4,"hits":3}}},
   "straddle":{"centre":25600,"centre_first":25550,"latest":25650,"rolls":[{"time":"10:00","from":25550,"to":25600,"units":120000}]},
   "intraday":{"options_day":0.97,"options_15m":0.88,"futures_day":0.92},
   "flows":{"calls":{"fresh":5100,"squared":4900,"fresh_15m":600,"squared_15m":400},
            "puts":{"fresh":4500,"squared":5500,"fresh_15m":450,"squared_15m":550},
            "futures":{"fresh":700,"squared":300,"fresh_15m":0,"squared_15m":0}},
   "trapped_rs":7.1e8,"reading":"put writers adding; straddles rolled 25550->25600",
   "uses":{"expiry":"2026-12-22","strikes":162,"far":120,"today":4000000,"carried":20000000,"rows":[
     {"name":"Short straddles","today":1000000,"carried":2000000,"mtm":2.5e7,"d":{}},
     {"name":"Short strangles","today":600000,"carried":8000000,"mtm":-1.2e7,"d":{}},
     {"name":"Hedged with futures","today":0,"carried":2000000,"mtm":0,"d":{}},
     {"name":"Naked calls","today":1800000,"carried":5000000,"mtm":-3.0e6,"d":{}},
     {"name":"Naked puts","today":600000,"carried":2000000,"mtm":0,"d":{}},
     {"name":"Naked futures","today":0,"carried":900000,"mtm":null,"d":{}},
     {"name":"Older, not split","today":0,"carried":100000,"mtm":null,"d":{}}]},
   "trade":{"suggest":true,"state":"open","name":"ATM straddle","rule":"Sell the ATM straddle","expiry":"2026-12-22","lot":65,"costs":198.0,
            "legs":[{"right":"CE","strike":25550,"sym":"NSE:NIFTY26D2225550CE","feed":true,"entry":100.0,"entry_t":"09:16","stop":200.0,
                     "now":120.0,"exit":null,"exit_t":null,"how":null},
                    {"right":"PE","strike":25550,"sym":"NSE:NIFTY26D2225550PE","feed":true,"entry":90.0,"entry_t":"09:16","stop":180.0,
                     "now":40.0,"exit":null,"exit_t":null,"how":null}],
            "backtest":{"net_measured":552170.0,"won_measured":61.03,"worst_measured":-26109.4,"thin":false},
            "record":{"days":3,"won":2,"net":4200.4,"since":"2026-12-18"}},
   "groups":[{"name":"Call writers today","units":2513439,"entry":85.16,"now":113.36,"mtm":-7.088e8,
              "closed":1200000,"realized":-2.5e7,"where":[{"strike":25700},{"strike":25800}]},
             {"name":"Put writers today","units":3666227,"entry":89.31,"now":52.79,"mtm":1.339e9,"where":[{"strike":25500}]},
             {"name":"Call buyers today","units":0,"entry":null,"now":null,"mtm":0,"closed":0,"realized":0,"where":[]},
             {"name":"Put buyers today","units":0,"entry":null,"now":null,"mtm":0,"closed":50000,"realized":1.0e6,"where":[]},
             {"name":"Futures longs today","units":69875,"entry":25600.5,"now":25600.8,"mtm":23000,"where":[]}],
   "strikes":[{"strike":25550,"oi_ce":1000,"doi_ce":200,"price_ce":120,"avg_ce":100,"under_ce":true,"build_ce":"short build-up",
               "fresh15_ce":1200,"squared15_ce":1000,
               "build15_ce":"flat","oi_pe":800,"doi_pe":-50,"price_pe":40,"avg_pe":60,"under_pe":false,"build_pe":"long unwinding",
               "build15_pe":"short covering"},
              {"strike":25600,"oi_ce":500,"doi_ce":null,"price_ce":80,"build_ce":"flat","oi_pe":300,"doi_pe":10,"price_pe":70,
               "build_pe":"short build-up"}]},
  {"symbol":"BANKNIFTY","time":"10:16","spot":63228,"groups":[],"strikes":[],"forecast":{},
   "uses":{"expiry":"2026-12-29","strikes":51,"far":0,"today":80000,"carried":12000000,"rows":[
     {"name":"Short straddles","today":80000,"carried":0,"mtm":0,"d":{}},{"name":"Short strangles","today":0,"carried":0,"mtm":0,"d":{}},
     {"name":"Hedged with futures","today":0,"carried":0,"mtm":0,"d":{}},{"name":"Naked calls","today":0,"carried":0,"mtm":0,"d":{}},
     {"name":"Naked puts","today":0,"carried":0,"mtm":0,"d":{}},{"name":"Naked futures","today":0,"carried":0,"mtm":null,"d":{}},
     {"name":"Older, not split","today":0,"carried":12000000,"mtm":null,"d":{}}]},
   "trade":{"suggest":true,"state":"done","name":"1-sd strangle","rule":"Sell the 1-sd strangle","expiry":"2026-12-29","lot":30,"costs":150.0,
            "legs":[{"right":"CE","strike":65400,"sym":"NSE:X","feed":false,"entry":170.0,"entry_t":"09:16","stop":340.0,"now":350.0,
                     "exit":340.0,"exit_t":"11:02","how":"stop"},
                    {"right":"PE","strike":62200,"sym":"NSE:Y","feed":false,"entry":130.0,"entry_t":"09:16","stop":260.0,"now":60.0,
                     "exit":60.0,"exit_t":"15:25","how":"close"}],
            "backtest":{"net_measured":113207.9,"won_measured":60.7,"worst_measured":-10707.6,"thin":true},
            "record":{"days":0,"won":0,"net":0,"since":null}}}]})");
    f.close();
    OiLivePanel p(dir.path());
    // Any moment of the file's own day, so its ideas are today's.
    const qint64 that_day = QDateTime(QDate(2026, 12, 21), QTime(10, 17, 0), QTimeZone(19800)).toMSecsSinceEpoch();
    qint64 at = that_day;
    p.set_clock([&at] { return at; });
    // 1. Today's trade ideas, both indices whatever index is picked below.
    const QString ni = p.card(0)->text(), bn = p.card(1)->text();
    check(ni.contains(QStringLiteral("NIFTY · Sell the ATM straddle")) && bn.contains(QStringLiteral("BANKNIFTY · Sell the 1-sd strangle")),
          "cards: what to sell, per index");
    check(ni.contains(QStringLiteral("<b>Open since 09:16</b>")) && ni.contains(QStringLiteral("expiry 22 Dec · 1 lot (65)")), "card: state, expiry, lot");
    check(ni.contains(QStringLiteral("25,550 CE")) && ni.contains(QStringLiteral("100.00")) && ni.contains(QStringLiteral("200.00"))
              && ni.contains(QStringLiteral("-₹1,300")) && ni.contains(QStringLiteral("+₹3,250")),
          "card: each leg's strike, entry, stop and result");
    check(std::abs(p.card(0)->net() - (30.0 * 65 - 198)) < 1e-9 && ni.contains(QStringLiteral("+₹1,752</span></b></span> after costs")), "card: the net after costs");
    check(ni.contains(QStringLiteral("2023–26 at real fills: +₹5.5 L a lot, 61% of days won, worst day -₹26,109")), "card: what the rule made in its test");
    check(ni.contains(QStringLiteral("Live log: 2 of 3 days won, +₹4,200")) && !ni.contains(QStringLiteral("Thin")), "card: the live record");
    check(bn.contains(QStringLiteral("<b>Closed</b>")) && bn.contains(QStringLiteral("340.00 stopped 11:02")) && bn.contains(QStringLiteral("60.00 out 15:25")),
          "card: a stopped leg and the close, with their times");
    check(std::abs(p.card(1)->net() - ((170 - 340 + 130 - 60) * 30.0 - 150)) < 1e-9 && bn.contains(QStringLiteral("Thin: no profit left")),
          "card: a day's loss, and a thin rule says so");
    check(p.card(0)->symbols().size() == 2 && p.card(1)->symbols().isEmpty(), "card: only open legs on the feed are followed");
    at = that_day + 24LL * 3600 * 1000;
    p.refresh();
    check(p.card(0)->text().contains(QStringLiteral("<b>21 Dec: Open since 09:16</b>")), "card: the next day, yesterday's idea carries its date");
    at = that_day;
    p.refresh();
    // 2. What the OI is used for, both indices whatever index is picked below.
    {
        const QTableWidget* u = p.uses()->table();
        const auto at_ = [u](int r, int c) { return u->item(r, c) != nullptr ? u->item(r, c)->text() : QString(); };
        check(u->rowCount() == 8 && at_(0, 0) == QStringLiteral("Short straddles") && at_(5, 0) == QStringLiteral("Naked futures"), "uses: one row a use");
        check(at_(0, 1) == QStringLiteral("10.0 L · 25%") && at_(0, 2) == QStringLiteral("20.0 L · 10%") && at_(0, 3) == QStringLiteral("+2.5 cr"),
              "uses: opened today, carried and the sellers' profit");
        check(at_(1, 3) == QStringLiteral("-1.2 cr") && u->item(1, 3)->foreground().color() == red && at_(5, 3) == QStringLiteral("—"),
              "uses: a loss in red, a future has no seller");
        check(at_(0, 4) == QStringLiteral("80,000 · 100%") && at_(0, 5) == QStringLiteral("—"), "uses: BANKNIFTY beside NIFTY");
        check(at_(6, 0) == QStringLiteral("Older, not split") && at_(6, 5) == QStringLiteral("120.0 L · 100%"), "uses: OI from before the history says so");
        check(at_(7, 1) == QStringLiteral("40.0 L") && at_(7, 2) == QStringLiteral("200.0 L") && at_(7, 3) == QStringLiteral("+1.0 cr"), "uses: everything open");
        check(p.uses()->title().contains(QStringLiteral("only the strikes near the money")), "uses: says when the strikes beyond the feed are missing");
    }
    // Details are off until asked for.
    check(p.engine()->count() == 3 && !p.engine()->isVisibleTo(&p), "details: hidden at first");
    check(p.strikes()->isColumnHidden(1) && p.strikes()->isColumnHidden(5) && !p.strikes()->isColumnHidden(4) && p.groups()->isColumnHidden(5),
          "simple page: only the columns that matter");
    p.set_details(true);
    check(p.engine()->isVisibleTo(&p) && !p.strikes()->isColumnHidden(1) && !p.groups()->isColumnHidden(6), "details: everything back");
    check(p.groups()->rowCount() == 4, "groups with nothing open and nothing closed are left out");
    check(p.groups()->item(0, 0)->text() == QStringLiteral("Call writers today"), "first group");
    check(p.groups()->item(0, 1)->text() == QStringLiteral("25.1 L"), "units in lakh");
    check(p.groups()->item(0, 4)->text() == QStringLiteral("-70.9 cr"), "MTM in crore, signed");
    check(p.groups()->item(0, 0)->foreground().color() == red, "group under water in red");
    check(p.groups()->item(1, 4)->text() == QStringLiteral("+133.9 cr"), "group in profit");
    check(p.groups()->item(3, 4)->text() == QStringLiteral("+0.2 L") && p.groups()->item(3, 7)->text().isEmpty(), "small MTM in lakh, a future has no strikes");
    check(p.groups()->item(0, 7)->text() == QStringLiteral("25,700 · 25,800"), "where: top strikes");
    check(p.groups()->item(0, 5)->text() == QStringLiteral("12.0 L") && p.groups()->item(0, 6)->text() == QStringLiteral("-2.5 cr"),
          "closed today and what it booked");
    check(p.groups()->item(2, 0)->text() == QStringLiteral("Put buyers today") && p.groups()->item(2, 1)->text() == QStringLiteral("—")
              && p.groups()->item(2, 6)->text() == QStringLiteral("+10.0 L"),
          "a group that closed everything still shows what it booked");
    check(p.groups()->item(1, 6)->text() == QStringLiteral("—"), "nothing closed: no realized figure");
    check(p.strikes()->rowCount() == 2, "two strikes");
    check(p.strikes()->columnCount() == 15, "fifteen strike columns");
    check(p.strikes()->item(1, 7)->text().startsWith(QStringLiteral("▶")), "ATM strike marked");
    check(p.strikes()->item(0, 5)->foreground().color() == red && p.strikes()->item(0, 4)->foreground().color() == red,
          "call writers under water: their average and their OI in red");
    check(p.strikes()->item(0, 9)->foreground().color() != red && p.strikes()->item(0, 10)->foreground().color() != red, "put writers in profit not red");
    check(p.strikes()->item(0, 0)->text().isEmpty() && p.strikes()->item(0, 14)->text() == QStringLiteral("short covering"),
          "15-minute build-up columns");
    check(p.strikes()->item(0, 3)->text() == QStringLiteral("+200"), "OI change signed");
    check(p.strikes()->item(0, 2)->text() == QStringLiteral("1,200/1,000") && p.strikes()->item(0, 12)->text().isEmpty(),
          "fresh/squared in the last 15 minutes, blank when not sent");
    const QString m = p.market(), s = p.detail();
    check(m.contains(QStringLiteral("UP")) && m.contains(QStringLiteral("today 3/4 right"))
              && m.contains(QStringLiteral("52% right over 17 days, no proven edge")),
          "market: the 30-minute call with its live and tested record");
    check(m.contains(QStringLiteral("Support 25,500 · Resistance 26,000 · PCR 0.95")) && m.contains(QStringLiteral("<br>Put writers adding")),
          "market: OI walls, PCR and who is doing what");
    check(!m.contains(QStringLiteral("EMA")) && !m.contains(QStringLiteral("Straddle sellers")) && m.count(QStringLiteral("<br>")) == 2, "market: three short lines");
    check(s.contains(QStringLiteral("Straddle sellers: most at 25,600, now writing 25,650")) && s.contains(QStringLiteral("rolled 25,550→25,600 at 10:00")),
          "straddle centre, where they write now, last roll");
    check(s.contains(QStringLiteral("Intraday: options 97% (15m 88%), futures 92%")), "intraday shares");
    check(m.contains(QStringLiteral("Trapped -71.0 cr")), "trapped total");
    check(s.contains(QStringLiteral("Fresh/squared 15m: calls 60/40 · puts 45/55 · futures — (today 51/49 · 45/55 · 70/30)")),
          "fresh vs squared shares, 15 minutes and today");
    check(m.contains(QStringLiteral("+0.20%")), "spot change since the open");
    check(p.stamp().startsWith(QStringLiteral("2026-12-21 · updated")), "stamp");
    p.set_index(QStringLiteral("BANKNIFTY"));
    check(p.groups()->rowCount() == 0 && p.strikes()->rowCount() == 0 && p.market().contains(QStringLiteral("no call")),
          "switch index: empty groups, no call");
    check(p.card(0)->text() == ni, "switch index: both trade ideas stay");
    {
        // Before the open the file has the ideas alone: strikes, no prices.
        QTemporaryDir pre_dir;
        QDir(pre_dir.path()).mkpath(QStringLiteral("data/live/oi_monitor"));
        QFile h(pre_dir.path() + QStringLiteral("/data/live/oi_monitor/live.json"));
        check(h.open(QIODevice::WriteOnly), "write pre-open file");
        h.write(R"({"day":"2026-12-23","pre_open":true,"indices":[{"symbol":"NIFTY","time":"09:14","groups":[],"strikes":[],"forecast":{},
 "trade":{"suggest":true,"state":"planned","why":"sells at the 09:16 price","name":"ATM straddle","expiry":"2026-12-29","lot":65,
          "legs":[{"right":"CE","strike":25600,"sym":"NSE:Z","feed":true,"entry":null,"stop":null,"now":null,"exit":null},
                  {"right":"PE","strike":25600,"sym":null,"feed":false,"entry":null,"stop":null,"now":null,"exit":null}]}},
 {"symbol":"BANKNIFTY","time":"09:14","groups":[],"strikes":[],"forecast":{},
  "trade":{"suggest":true,"state":"no data","why":"no NSE close of the last session to pick the strikes from","name":"1-sd strangle","legs":[]}}]})");
        h.close();
        OiLivePanel q(pre_dir.path());
        q.set_clock([] { return QDateTime(QDate(2026, 12, 23), QTime(9, 14, 30), QTimeZone(19800)).toMSecsSinceEpoch(); });
        const QString t = q.card(0)->text();
        check(t.contains(QStringLiteral("<b>Sell at 09:16</b>")) && t.contains(QStringLiteral("25,600 CE")) && t.contains(QStringLiteral("25,600 PE"))
                  && t.contains(QStringLiteral("2x")) && std::isnan(q.card(0)->net()),
              "before the open: what to sell at 09:16, no result yet");
        check(!q.uses()->isVisibleTo(&q), "before the open: no split of the OI yet");
        check(q.card(1)->text().contains(QStringLiteral("<b>No trade</b>")) && q.card(1)->text().contains(QStringLiteral("no NSE close")),
              "an index with no idea says why");
        check(q.market() == QStringLiteral("The market's numbers start at 09:15."), "before the open: no market numbers yet");
    }
    {
        // Tick by tick between passes: the feed moves prices, OI, fresh/squared, the spot and each
        // group's now and MTM, from the feed as it stood when the monitor read the tape.
        using altair::ui::LivePrice;
        QTemporaryDir tick_dir;
        QDir(tick_dir.path()).mkpath(QStringLiteral("data/live/oi_monitor"));
        QFile u(tick_dir.path() + QStringLiteral("/data/live/universe.csv"));
        check(u.open(QIODevice::WriteOnly), "write universe");
        u.write("token,fyers,symbol,underlying,kind,expiry,strike,lot,tick,group,depth\n"
                "101,NSE:NIFTY26D2225600CE,NIFTY26D2225600CE,NIFTY,call,2026-12-22,25600,65,0.05,NIFTY,0\n"
                "102,NSE:NIFTY26D2225600PE,NIFTY26D2225600PE,NIFTY,put,2026-12-22,25600,65,0.05,NIFTY,0\n"
                "201,NSE:NIFTY26DECFUT,NIFTY26DECFUT,NIFTY,future,2026-12-29,0,65,0.1,NIFTY,1\n"
                "301,NSE:NIFTY50-INDEX,NIFTY 50,NIFTY,index,,0,1,0.05,Indices,0\n");
        u.close();
        std::map<quint32, LivePrice> feed;
        const auto set = [&](quint32 t, double last, qint64 vol, qint64 oi, bool has_oi = true) {
            LivePrice& lp = feed[t];
            lp.last_paise = static_cast<std::int64_t>(last * 100 + 0.5);
            lp.volume = vol;
            lp.oi = oi;
            lp.has_volume = vol >= 0;
            lp.has_oi = has_oi;
            lp.exchange_ts_ns = 0;
        };
        // 2026-12-21 14:52:00 IST
        const qint64 as_of = QDateTime(QDate(2026, 12, 21), QTime(14, 52, 0), QTimeZone(19800)).toMSecsSinceEpoch();
        qint64 now = as_of - 5000;
        OiLivePanel t(tick_dir.path());
        t.set_clock([&now] { return now; });
        t.set_price_source([&feed](quint32 tok) -> const LivePrice* {
            const auto it = feed.find(tok);
            return it == feed.end() ? nullptr : &it->second;
        });
        set(101, 100.0, 1000, 5000);
        set(102, 80.0, 2000, 6000);
        set(301, 25550.0, -1, 0, false);
        for (quint32 k : {101u, 102u, 301u}) t.tick(k);       // kept: the base for the pass at 14:52:00
        check(t.stamp().contains(QStringLiteral("not running")), "ticks before any pass: nothing shown");
        QFile g(tick_dir.path() + QStringLiteral("/data/live/oi_monitor/live.json"));
        check(g.open(QIODevice::WriteOnly), "write pass");
        g.write(R"({"day":"2026-12-21","made":"2026-12-21T14:52:03+05:30","as_of":"2026-12-21T14:52:00",
 "indices":[{"symbol":"NIFTY","time":"14:53","spot":25550.0,"spot_open":25500.0,"atm":25600,"spot_fyers":"NSE:NIFTY50-INDEX",
   "future":{"fyers":"NSE:NIFTY26DECFUT","oi":9000,"doi":100,"build":"long build-up","build_15m":"long build-up"},
   "px":{"NSE:NIFTY26D2225600CE":100.0,"NSE:NIFTY26D2225600PE":80.0,"NSE:NIFTY26DECFUT":25600.0},
   "flows":{"calls":{"fresh":5000,"squared":5000,"fresh_15m":600,"squared_15m":400},
            "puts":{"fresh":4000,"squared":4000,"fresh_15m":500,"squared_15m":500},
            "futures":{"fresh":700,"squared":300,"fresh_15m":60,"squared_15m":40}},
   "forecast":{},
   "trade":{"suggest":true,"state":"open","name":"ATM straddle","expiry":"2026-12-22","lot":65,"costs":100.0,
            "legs":[{"right":"CE","strike":25600,"sym":"NSE:NIFTY26D2225600CE","feed":true,"entry":101.0,"entry_t":"09:16","stop":202.0,"now":100.0},
                    {"right":"PE","strike":25600,"sym":"NSE:NIFTY26D2225600PE","feed":true,"entry":85.0,"entry_t":"09:16","stop":170.0,"now":80.0}]},
   "groups":[{"name":"Call writers today","units":100000,"entry":110,"now":100,"mtm":2000000,"closed":0,"realized":0,"where":[],
              "d":{"NSE:NIFTY26D2225600CE":[-100000,1.0]}},
             {"name":"Futures longs today","units":50000,"entry":25500,"now":25600,"mtm":5000000,"closed":0,"realized":0,"where":[],
              "d":{"NSE:NIFTY26DECFUT":[50000,1.0]}}],
   "uses":{"strikes":2,"far":3,"today":300000,"carried":0,"rows":[
     {"name":"Short straddles","today":200000,"carried":0,"mtm":600000,
      "d":{"NSE:NIFTY26D2225600CE":[-100000,0],"NSE:NIFTY26D2225600PE":[-100000,0],"NSE:NOT-ON-THE-FEED":[-9000000,0]}},
     {"name":"Older, not split","today":100000,"carried":0,"mtm":null,"d":{}}]},
   "strikes":[{"strike":25600,"sym_ce":"NSE:NIFTY26D2225600CE","sym_pe":"NSE:NIFTY26D2225600PE",
               "oi_ce":5000,"doi_ce":400,"price_ce":100,"avg_ce":101,"fresh15_ce":1200,"squared15_ce":1000,
               "oi_pe":6000,"doi_pe":-200,"price_pe":80,"avg_pe":90,"fresh15_pe":300,"squared15_pe":500}],
   "engine":{"as_of":"14:53","integrity":{},"overview":{"future":25600.0,"forward":25590.0,"step":50},"score":{"parts":[]},
     "oi":{"band":1,"contracts":[],
       "chain":[{"sym":"NSE:NIFTY26D2225600CE","strike":25600,"right":"CE","px":100.0,"oi":{"now":5000,"prev":4990,"5m":4900,"15m":4800,"open":4600}},
                {"sym":"NSE:NIFTY26D2225600PE","strike":25600,"right":"PE","px":80.0,"oi":{"now":6000,"prev":6010,"5m":6100,"15m":6200,"open":6200}}]}}}]})");
        g.close();
        now = as_of + 3000;
        t.set_details(true);
        t.refresh();
        check(std::abs(t.card(0)->net() - (1.0 + 5.0) * 65 + 100) < 1e-9, "pass: the trade idea's net from the file");
        check(t.strikes()->item(0, 4)->text() == QStringLiteral("5,000"), "pass: OI from the file");
        // Ticks after the pass.
        now = as_of + 4000;
        set(101, 102.0, 1100, 5040);          // +100 traded, OI +40: 70 opened, 30 closed
        set(102, 79.0, 2050, 5990);           // +50 traded, OI -10: 20 opened, 30 closed
        set(201, 25610.0, 310, 9006);         // the future's first tick: counted from here
        set(301, 25560.0, -1, 0, false);
        feed[101].exchange_ts_ns = (as_of + 3900) * 1'000'000;
        for (quint32 k : {101u, 102u, 201u, 301u}) t.tick(k);
        t.flush_ticks();
        check(t.strikes()->item(0, 4)->text() == QStringLiteral("5,040"), "tick: OI from the feed");
        check(std::abs(t.engine()->live_pcr().pcr - 5990.0 / 5040.0) < 1e-9, "tick: the engine's PCR follows the feed");
        check(t.engine()->live_atm() == 25600.0, "tick: the engine's ATM from the forward moved by the future");
        check(t.strikes()->item(0, 3)->text() == QStringLiteral("+440"), "tick: OI change since the close moves");
        check(t.strikes()->item(0, 2)->text() == QStringLiteral("1,270/1,030"), "tick: fresh/squared adds what the ticks opened and closed");
        check(t.strikes()->item(0, 12)->text() == QStringLiteral("320/530"), "tick: put side fresh/squared");
        check(t.strikes()->item(0, 6)->text() == QStringLiteral("102.0") && t.strikes()->item(0, 8)->text() == QStringLiteral("79.0"),
              "tick: prices");
        check(t.strikes()->item(0, 5)->foreground().color() == red && t.strikes()->item(0, 4)->foreground().color() == red,
              "tick: call writers now under water");
        check(std::abs(t.card(0)->net() - ((101.0 - 102.0 + 85.0 - 79.0) * 65 - 100)) < 1e-9, "tick: the trade idea's net follows the feed");
        check(t.groups()->item(0, 4)->text() == QStringLiteral("+18.0 L") && t.groups()->item(0, 3)->text() == QStringLiteral("102.0"),
              "tick: writers' MTM and now follow the price");
        check(t.groups()->item(1, 4)->text() == QStringLiteral("+55.0 L"), "tick: futures longs' MTM follows the future");
        check(t.uses()->table()->item(0, 3)->text() == QStringLiteral("+5.0 L") && t.uses()->table()->item(1, 3)->text() == QStringLiteral("+5.0 L")
                  && !t.uses()->title().contains(QStringLiteral("near the money")),
              "tick: straddle sellers lose 2 on the call and gain 1 on the put");
        check(t.market().contains(QStringLiteral("Spot <b>25,560.0</b>")), "tick: spot");
        check(t.detail().contains(QStringLiteral("Fresh/squared 15m: calls 61/39 · puts 50/50 · futures 60/40 (today 50/50 · 50/50 · 70/30)")),
              "tick: fresh/squared line");
        check(t.stamp() == QStringLiteral("2026-12-21 · live 14:52:03 · groups 14:52:00"), "tick: stamp shows the newest tick");
        check(t.ticking(), "ticking");
        now = as_of + 5000;
        set(201, 25600.0, 330, 9016);         // +20 traded, OI +10 since its first tick: 15 opened, 5 closed
        t.tick(201);
        t.flush_ticks();
        check(t.detail().contains(QStringLiteral("futures 63/37")), "tick: a contract with no tick before the pass counts from its first");
        check(t.groups()->item(1, 4)->text() == QStringLiteral("+50.0 L"), "tick: back to the pass price, back to its MTM");
        feed[101].simulated = true;
        set(101, 150.0, 1100, 5040);
        feed[101].simulated = true;
        t.tick(101);
        t.flush_ticks();
        check(t.strikes()->item(0, 6)->text() == QStringLiteral("102.0") && !t.card(0)->text().contains(QStringLiteral("150.00")),
              "a simulated price is never shown as live");
        set(102, 171.0, 2060, 5990);          // the put trades through its stop between two passes
        t.tick(102);
        t.flush_ticks();
        check(t.card(0)->text().contains(QStringLiteral("25,600 PE at the stop: buy back now")), "tick: a leg at its stop says so at once");
        // No tick for a while (the feed stopped): the stamp says how old the file is again.
        now = as_of + 70000;
        t.refresh();
        check(!t.ticking() && t.stamp().startsWith(QStringLiteral("2026-12-21 · updated")), "no ticks: the file's age again");
    }
    // The app bar's alert: a big order in an in-the-money option, while its half hour runs.
    {
        QTemporaryDir root;
        QDir(root.path()).mkpath(QStringLiteral("data/live/oi_monitor"));
        const auto write = [&root](const QByteArray& alerts) {
            QFile g(root.path() + QStringLiteral("/data/live/oi_monitor/live.json"));
            if (g.open(QIODevice::WriteOnly)) g.write("{\"day\":\"2026-12-29\",\"alerts\":[" + alerts + "]}");
        };
        const QByteArray up = R"({"id":"a","says":1,"title":"BANKNIFTY: big buying in 62400 CE","text":"Index +212 since","until":"2026-12-29T09:51:00+05:30"})";
        const QByteArray down = R"({"id":"b","says":-1,"title":"NIFTY: big buying in 25800 PE","text":"Index -31 since","until":"2026-12-29T10:05:00+05:30"})";
        QWidget bar;
        altair::ui::AlertBox box(root.path(), &bar);
        int rings = 0, opened = 0;
        QDateTime now = QDateTime::fromString(QStringLiteral("2026-12-29T09:30:00+05:30"), Qt::ISODate);
        box.ring = [&rings] { ++rings; };
        box.open = [&opened] { ++opened; };
        box.now = [&now] { return now; };
        box.refresh();
        check(box.isHidden() && rings == 0, "alert: no file, nothing shown");
        write(up);
        box.refresh();
        check(!box.isHidden() && box.title() == QStringLiteral("\u25B2 BANKNIFTY: big buying in 62400 CE") && box.text() == QStringLiteral("Index +212 since"),
              "alert: shown with its words");
        QByteArray later = up;
        write(later.replace("+212", "+2,400"));
        box.refresh();
        check(rings == 1 && box.text().contains(QStringLiteral("+2,400")), "alert: a new pass changes its words and does not ring again");
        const int height = box.height();
        write(up + "," + down);
        box.refresh();
        check(rings == 2 && box.title().startsWith(QStringLiteral("\u25BC NIFTY")) && box.height() == height, "alert: a second one rings and takes its place, no taller");
        box.close_button()->click();
        check(!box.isHidden() && box.title().contains(QStringLiteral("BANKNIFTY")) && rings == 2, "alert: closed, the one still running is back, without a sound");
        QMouseEvent press(QEvent::MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(&box, &press);
        check(opened == 1, "alert: a click opens OI Live");
        now = now.addSecs(21 * 60);
        box.refresh();
        check(box.isHidden(), "alert: gone when its half hour is over, whether or not the file changed");
    }
    std::printf("%s\n", failures == 0 ? "all oi live checks passed" : "oi live checks did not pass");
    return failures == 0 ? 0 : 1;
}
