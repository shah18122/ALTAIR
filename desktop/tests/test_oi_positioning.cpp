// Acceptance tests for desktop/oi_positioning_panel.hpp: the OI tab reads
// ops/linux/oi_monitor.py's latest.json (written here by hand into a temporary root).
//
// No check description here may contain the substring "F" "AIL" joined.

#include "../oi_positioning_panel.hpp"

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
    using altair::ui::OiPositioningPanel;
    {
        OiPositioningPanel empty(dir.path());
        check(empty.people()->rowCount() == 0 && empty.strikes()->rowCount() == 0, "no file: empty tables, no crash");
    }
    QDir(dir.path()).mkpath(QStringLiteral("data/live/oi_monitor"));
    QFile f(dir.path() + QStringLiteral("/data/live/oi_monitor/latest.json"));
    check(f.open(QIODevice::WriteOnly), "write sample");
    f.write(R"({"day":"2026-12-16","source":"nse","status":"No signal passed: information only.",
 "participants":[{"type":"Client","fut_long":100,"fut_short":50,"fut_net":50,"fut_net_chg":-5,"opt_net":10,"opt_net_chg":null},
                 {"type":"FII","fut_long":40,"fut_short":90,"fut_net":-50,"fut_net_chg":7,"opt_net":-3,"opt_net_chg":2,"intraday_opt":0.93,"hedged":0.25}],
 "indices":[{"symbol":"NIFTY","spot":25666.7,"pcr":0.91,"max_pain":25700,"put_wall":25500,"call_wall":26000,
   "future":{"build":"short build-up"},"trapped_options":{"ce_rs":1.2e8,"pe_rs":3e7},"trapped_futures":{"long_rs":5e7,"short_rs":0},
   "reading":"futures short build-up; call writers trapped; abnormal: fresh OI z +2.6",
   "history":[{"event":"Fut short build-up","days":342,"mean_bp":-5.5,"base_bp":-2.0,"up":0.488,"size":1.10,"real":false}],
   "flags":{"A5":{"name":"fresh OI","z":2.6,"flag":true},"A6":{"name":"straddle pairs","z":0.4,"flag":false}},
   "strikes":[{"strike":25650,"oi_ce":1000,"doi_ce":200,"close_ce":120,"build_ce":"short build-up","writers_avg_ce":100,
               "oi_pe":800,"doi_pe":-50,"close_pe":90,"build_pe":"long unwinding","writers_avg_pe":110},
              {"strike":25700,"oi_ce":500,"doi_ce":null,"close_ce":80,"build_ce":"flat","oi_pe":300,"doi_pe":10,"close_pe":120,"build_pe":"short build-up"}]},
  {"symbol":"BANKNIFTY","spot":59000,"strikes":[]}]})");
    f.close();
    OiPositioningPanel p(dir.path());
    check(p.people()->rowCount() == 2, "two participant rows");
    check(p.people()->item(1, 0)->text() == QStringLiteral("FII"), "FII row");
    check(p.people()->item(1, 3)->text() == QStringLiteral("-50"), "FII futures net shown signed");
    check(p.people()->item(0, 6)->text() == QStringLiteral("—"), "missing change shown as dash");
    check(p.strikes()->rowCount() == 2, "two strikes near spot");
    check(p.strikes()->item(0, 4)->text().contains(QStringLiteral("25,650")), "strike column");
    check(p.strikes()->item(0, 4)->text().startsWith(QStringLiteral("▶")), "ATM strike marked");
    check(p.strikes()->item(0, 3)->text() == QStringLiteral("100.0"), "call writers' average entry");
    check(p.strikes()->item(0, 3)->foreground().color() == QColor(0xE0, 0x6C, 0x6C), "call writers under water in red");
    check(p.strikes()->item(0, 5)->foreground().color() != QColor(0xE0, 0x6C, 0x6C), "put writers in profit not red");
    check(p.summary().contains(QStringLiteral("short build-up")) && p.summary().contains(QStringLiteral("12.0 cr")), "summary line");
    check(p.people()->item(1, 7)->text() == QStringLiteral("93%") && p.people()->item(1, 8)->text() == QStringLiteral("25%"),
          "inferred intraday and hedged shares");
    check(p.people()->item(0, 7)->text() == QStringLiteral("—"), "no inferred share: dash");
    check(p.summary().contains(QStringLiteral("Abnormal: fresh OI z 2.6")) && !p.summary().contains(QStringLiteral("straddle pairs")),
          "only flagged metrics listed as abnormal");
    check(p.after()->rowCount() == 1 && p.after()->item(0, 2)->text() == QStringLiteral("-6 bp")
              && p.after()->item(0, 3)->text() == QStringLiteral("-2 bp") && p.after()->item(0, 4)->text() == QStringLiteral("49%")
              && p.after()->item(0, 5)->text() == QStringLiteral("1.10×"),
          "history after today's conditions");
    p.set_index(QStringLiteral("BANKNIFTY"));
    check(p.strikes()->rowCount() == 0 && p.after()->rowCount() == 0, "switch index");
    std::printf("%s\n", failures == 0 ? "all oi positioning checks passed" : "oi positioning checks did not pass");
    return failures == 0 ? 0 : 1;
}
