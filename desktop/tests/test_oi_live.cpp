// Acceptance tests for desktop/oi_live_panel.hpp: the OI live tab reads ops/linux/oi_live.py's
// live.json (written here by hand into a temporary root).
//
// No check description here may contain the substring "F" "AIL" joined.

#include "../oi_live_panel.hpp"

#include <QApplication>
#include <QDir>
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
    }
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
   "groups":[{"name":"Call writers today","units":2513439,"entry":85.16,"now":113.36,"mtm":-7.088e8,
              "closed":1200000,"realized":-2.5e7,"where":[{"strike":25700},{"strike":25800}]},
             {"name":"Put writers today","units":3666227,"entry":89.31,"now":52.79,"mtm":1.339e9,"where":[{"strike":25500}]},
             {"name":"Call buyers today","units":0,"entry":null,"now":null,"mtm":0,"closed":0,"realized":0,"where":[]},
             {"name":"Put buyers today","units":0,"entry":null,"now":null,"mtm":0,"closed":50000,"realized":1.0e6,"where":[]},
             {"name":"Strangle sellers","units":69875,"entry":105.15,"now":104.82,"mtm":23000,"where":[{"strike":"25400/25800"}]}],
   "strikes":[{"strike":25550,"oi_ce":1000,"doi_ce":200,"price_ce":120,"avg_ce":100,"under_ce":true,"build_ce":"short build-up",
               "fresh15_ce":1200,"squared15_ce":1000,
               "build15_ce":"flat","oi_pe":800,"doi_pe":-50,"price_pe":40,"avg_pe":60,"under_pe":false,"build_pe":"long unwinding",
               "build15_pe":"short covering"},
              {"strike":25600,"oi_ce":500,"doi_ce":null,"price_ce":80,"build_ce":"flat","oi_pe":300,"doi_pe":10,"price_pe":70,
               "build_pe":"short build-up"}]},
  {"symbol":"BANKNIFTY","time":"10:16","spot":63228,"groups":[],"strikes":[],"forecast":{}}]})");
    f.close();
    OiLivePanel p(dir.path());
    check(p.engine()->count() == 6 && p.engine()->tabText(2) == QStringLiteral("Participants"),
          "sections: the groups and strikes are the Participants section");
    check(p.engine()->overview_text().contains(QStringLiteral("No engine reading")), "a file without the engine says so");
    check(p.groups()->rowCount() == 4, "groups with nothing open and nothing closed are left out");
    check(p.groups()->item(0, 0)->text() == QStringLiteral("Call writers today"), "first group");
    check(p.groups()->item(0, 1)->text() == QStringLiteral("25.1 L"), "units in lakh");
    check(p.groups()->item(0, 4)->text() == QStringLiteral("-70.9 cr"), "MTM in crore, signed");
    check(p.groups()->item(0, 0)->foreground().color() == QColor(0xE0, 0x6C, 0x6C), "group under water in red");
    check(p.groups()->item(1, 4)->text() == QStringLiteral("+133.9 cr"), "group in profit");
    check(p.groups()->item(3, 4)->text() == QStringLiteral("+0.2 L") && p.groups()->item(3, 7)->text() == QStringLiteral("25400/25800"),
          "small MTM in lakh, strangle strikes");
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
    check(p.strikes()->item(0, 5)->foreground().color() == QColor(0xE0, 0x6C, 0x6C), "call writers' average under water in red");
    check(p.strikes()->item(0, 9)->foreground().color() != QColor(0xE0, 0x6C, 0x6C), "put writers in profit not red");
    check(p.strikes()->item(0, 0)->text().isEmpty() && p.strikes()->item(0, 14)->text() == QStringLiteral("short covering"),
          "15-minute build-up columns");
    check(p.strikes()->item(0, 3)->text() == QStringLiteral("+200"), "OI change signed");
    check(p.strikes()->item(0, 2)->text() == QStringLiteral("1,200/1,000") && p.strikes()->item(0, 12)->text().isEmpty(),
          "fresh/squared in the last 15 minutes, blank when not sent");
    const QString s = p.summary();
    check(s.contains(QStringLiteral("UP")) && s.contains(QStringLiteral("today 3/4 right"))
              && s.contains(QStringLiteral("tested 17 days: 52% right (always up 54%): no edge")),
          "forecast with live and tested hit rates");
    check(s.contains(QStringLiteral("Straddle sellers: most at 25,600, now writing 25,650")) && s.contains(QStringLiteral("rolled 25,550→25,600 at 10:00")),
          "straddle centre, where they write now, last roll");
    check(s.contains(QStringLiteral("Intraday: options 97% (15m 88%), futures 92%")), "intraday shares");
    check(s.contains(QStringLiteral("Trapped -71.0 cr")), "trapped total");
    check(s.contains(QStringLiteral("Fresh/squared 15m: calls 60/40 · puts 45/55 · futures — (today 51/49 · 45/55 · 70/30)")),
          "fresh vs squared shares, 15 minutes and today");
    check(s.contains(QStringLiteral("+0.20%")), "spot change since the open");
    check(p.stamp().startsWith(QStringLiteral("2026-12-21 · updated")), "stamp");
    p.set_index(QStringLiteral("BANKNIFTY"));
    check(p.groups()->rowCount() == 0 && p.strikes()->rowCount() == 0 && p.summary().contains(QStringLiteral("no call")),
          "switch index: empty groups, no call");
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
   "groups":[{"name":"Call writers today","units":100000,"entry":110,"now":100,"mtm":2000000,"closed":0,"realized":0,"where":[],
              "d":{"NSE:NIFTY26D2225600CE":[-100000,1.0]}},
             {"name":"Futures longs today","units":50000,"entry":25500,"now":25600,"mtm":5000000,"closed":0,"realized":0,"where":[],
              "d":{"NSE:NIFTY26DECFUT":[50000,1.0]}}],
   "strikes":[{"strike":25600,"sym_ce":"NSE:NIFTY26D2225600CE","sym_pe":"NSE:NIFTY26D2225600PE",
               "oi_ce":5000,"doi_ce":400,"price_ce":100,"avg_ce":101,"fresh15_ce":1200,"squared15_ce":1000,
               "oi_pe":6000,"doi_pe":-200,"price_pe":80,"avg_pe":90,"fresh15_pe":300,"squared15_pe":500}],
   "engine":{"as_of":"14:53","integrity":{},"overview":{"future":25600.0,"forward":25590.0,"step":50},"score":{"parts":[]},
     "oi":{"band":1,"contracts":[],
       "chain":[{"sym":"NSE:NIFTY26D2225600CE","strike":25600,"right":"CE","px":100.0,"oi":{"now":5000,"prev":4990,"5m":4900,"15m":4800,"open":4600}},
                {"sym":"NSE:NIFTY26D2225600PE","strike":25600,"right":"PE","px":80.0,"oi":{"now":6000,"prev":6010,"5m":6100,"15m":6200,"open":6200}}]}}}]})");
        g.close();
        now = as_of + 3000;
        t.refresh();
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
        check(t.strikes()->item(0, 5)->foreground().color() == QColor(0xE0, 0x6C, 0x6C), "tick: call writers' average now under water");
        check(t.groups()->item(0, 4)->text() == QStringLiteral("+18.0 L") && t.groups()->item(0, 3)->text() == QStringLiteral("102.0"),
              "tick: writers' MTM and now follow the price");
        check(t.groups()->item(1, 4)->text() == QStringLiteral("+55.0 L"), "tick: futures longs' MTM follows the future");
        const QString ts = t.summary();
        check(ts.contains(QStringLiteral("Spot <b>25,560.0</b>")), "tick: spot");
        check(ts.contains(QStringLiteral("Fresh/squared 15m: calls 61/39 · puts 50/50 · futures 60/40 (today 50/50 · 50/50 · 70/30)")),
              "tick: fresh/squared line");
        check(t.stamp() == QStringLiteral("2026-12-21 · live 14:52:03 · groups 14:52:00"), "tick: stamp shows the newest tick");
        check(t.ticking(), "ticking");
        now = as_of + 5000;
        set(201, 25600.0, 330, 9016);         // +20 traded, OI +10 since its first tick: 15 opened, 5 closed
        t.tick(201);
        t.flush_ticks();
        check(t.summary().contains(QStringLiteral("futures 63/37")), "tick: a contract with no tick before the pass counts from its first");
        check(t.groups()->item(1, 4)->text() == QStringLiteral("+50.0 L"), "tick: back to the pass price, back to its MTM");
        feed[101].simulated = true;
        set(101, 150.0, 1100, 5040);
        feed[101].simulated = true;
        t.tick(101);
        t.flush_ticks();
        check(t.strikes()->item(0, 6)->text() == QStringLiteral("102.0"), "a simulated price is never shown as live");
        // No tick for a while (the feed stopped): the stamp says how old the file is again.
        now = as_of + 70000;
        t.refresh();
        check(!t.ticking() && t.stamp().startsWith(QStringLiteral("2026-12-21 · updated")), "no ticks: the file's age again");
    }
    std::printf("%s\n", failures == 0 ? "all oi live checks passed" : "oi live checks did not pass");
    return failures == 0 ? 0 : 1;
}
