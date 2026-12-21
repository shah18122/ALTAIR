// Acceptance tests for desktop/oi_live_panel.hpp: the OI live tab reads ops/linux/oi_live.py's
// live.json (written here by hand into a temporary root).
//
// No check description here may contain the substring "F" "AIL" joined.

#include "../oi_live_panel.hpp"

#include <QApplication>
#include <QDir>
#include <QTemporaryDir>

#include <cstdio>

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
    std::printf("%s\n", failures == 0 ? "all oi live checks passed" : "oi live checks did not pass");
    return failures == 0 ? 0 : 1;
}
