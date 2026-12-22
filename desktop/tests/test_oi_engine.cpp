// Acceptance tests for desktop/oi_engine_view.hpp: the market engine's sections in the OI live
// tab, and its C++ rules against research/oi/fixtures/engine_formulas.json (the same file pins
// research/oi/engine.py in ops/linux/tests/test_engine.py).
//
// No check description here may contain the substring "F" "AIL" joined.

#include "../oi_engine_view.hpp"

#include <QApplication>
#include <QFile>
#include <QJsonDocument>

#include <cstdio>

#ifndef ALTAIR_SOURCE_DIR
#define ALTAIR_SOURCE_DIR "."
#endif

namespace {
int failures = 0;
void check(bool ok, const char* what) {
    std::printf("  %s: %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) { ++failures; }
}
bool near(double a, double b) { return (std::isnan(a) && std::isnan(b)) || std::abs(a - b) < 1e-9; }
QString cell(QTableWidget* t, int r, int c) { return t->item(r, c) != nullptr ? t->item(r, c)->text() : QString(); }
QColor fg(QTableWidget* t, int r, int c) { return t->item(r, c) != nullptr ? t->item(r, c)->foreground().color() : QColor(); }

constexpr const char* kSample = R"JSON({"as_of":"10:16",
 "integrity":{"as_of":"10:16","index_at":"10:16","future_at":"10:16","unsynchronized":false,"feed_age_min":0.2,"feed_stale":false,
   "stale":[{"sym":"NSE:NIFTY26D2225700CE","age_min":7.0}],"stale_n":1,"missing":["NSE:NIFTY26D2225750PE"],"options":6,
   "open_from_nse":1,"open_nse_day":"2026-12-18","open_unknown":[]},
 "overview":{"spot":25611.0,"future":25661.0,"basis":50.0,"forward":25640.0,"forward_source":"put-call parity, 5 strikes","carry":0.07,
   "vix":11.2,"atm_iv":0.105,"rv_15m":0.09,"days_to_expiry":1.2,"expiry":"2026-12-22","atm":25650,"step":50,"change_open":51.0,
   "vwap":25600.5,"prev":{"high":25700,"low":25500,"close":25560,"day":"2026-12-18"}},
 "trend":{"tfs":[{"tf":"1m","score":0.5,"label":"bull","pos":0.8,"ema":1,"structure":0,"bar_end":"10:15"},
                 {"tf":"60m","score":-0.4,"label":"bear","pos":-0.5,"ema":-1,"structure":-1,"bar_end":"10:15"},
                 {"tf":"1d","score":null,"label":"unknown","why":"3 bars, needs 15"}],
          "state":"pullback","reading":"pullback in a 60m downtrend: swing high 25,700.0 holds"},
 "levels":{"support":[{"level":25600.0,"zone":[25595,25605],"sources":["put OI wall","5m swing low"],"strength":12.5,
                       "first_seen":"09:40","last_touched":"10:10","state":"flipped","broken_at":"09:55","flipped_at":"10:05",
                       "role":"support","distance":-11}],
           "resistance":[{"level":25700.0,"zone":[25695,25705],"sources":["yesterday's high"],"strength":4,"first_seen":"yesterday",
                          "last_touched":null,"state":"active","role":"resistance","distance":89}],
           "broken":[]},
 "oi":{"band":1,
   "accumulation":{"bull":0.8,"bear":0.2,"contracts":3,"contracts_known":6,"score":0.35,"confidence":0.5,"state":"bullish accumulation"},
   "shift":{"flag":"OI moving from ATM to OTM (30.0% -> 27.0% ATM in 15m)"},
   "buckets":{"15m":{"ATM_PE":{"volume":5000,"div":-0.002,"obi":0.1,"aggressor":-0.2}}},
   "chain":[{"sym":"NSE:NIFTY26D2225600CE","strike":25600,"right":"CE","px":90,"oi":{"now":1000,"prev":990,"5m":950,"15m":900,"open":800}},
            {"sym":"NSE:NIFTY26D2225600PE","strike":25600,"right":"PE","px":40,"open_src":"NSE close","oi":{"now":2000,"prev":1990,"5m":1900,"15m":1500,"open":1000}},
            {"sym":"NSE:NIFTY26D2225650CE","strike":25650,"right":"CE","px":60,"oi":{"now":3000,"prev":3000,"5m":3100,"15m":3200,"open":3500}},
            {"sym":"NSE:NIFTY26D2225650PE","strike":25650,"right":"PE","px":55,"oi":{"now":2500,"prev":2400,"5m":2300,"15m":2000,"open":1800}},
            {"sym":"NSE:NIFTY26D2225700CE","strike":25700,"right":"CE","px":35,"oi":{"now":4000,"prev":4000,"5m":4000,"15m":4000,"open":3000}},
            {"sym":"NSE:NIFTY26D2225750PE","strike":25750,"right":"PE","px":null,"oi":{"now":null,"prev":null,"5m":null,"15m":null,"open":700}}],
   "contracts":[
     {"sym":"NSE:NIFTY26DECFUT","kind":"future","strike":null,"right":null,"bucket":null,"last":"10:16",
      "w":{"prev":{"oi":100000,"doi":500,"px":25661,"class":"long build-up","certain":true,"direction":1,"confidence":0.6,"z":3.1,
                   "side_from":"aggressor","why":"OI +500 (+3.1 sd); buyers opened (from aggressor)"},
           "5m":{"oi":100000,"doi":1000,"class":"long build-up","certain":true,"confidence":0.6,"z":2.5,"side_from":"aggressor"},
           "15m":{"oi":100000,"doi":2000,"class":"long build-up","certain":false,"confidence":0.15,"z":1.1,"side_from":"premium",
                  "why":"OI change +1.1 sd, under 2: uncertain"},
           "open":{"oi":100000,"doi":-3000,"class":"short covering","certain":true,"confidence":0.4,"z":-2.2,"side_from":"premium"}}},
     {"sym":"NSE:NIFTY26D2225600PE","kind":"put","strike":25600,"right":"PE","bucket":"ATM","last":"10:16",
      "w":{"prev":{"oi":2000,"doi":10,"class":"flat"},"5m":{"oi":2000,"doi":100,"class":"flat"},
           "15m":{"oi":2000,"doi":500,"class":"short build-up","certain":true,"direction":1,"confidence":0.6,"z":4.0,"side_from":"iv",
                  "why":"OI +500 (+4.0 sd); writers opened (from iv)"},
           "open":{"oi":2000,"doi":1000,"class":"short build-up","certain":true,"confidence":0.4,"z":5.0,"side_from":"iv"}}},
     {"sym":"NSE:NIFTY26D2225700CE","kind":"call","strike":25700,"right":"CE","bucket":"OTM","last":"10:09",
      "w":{"15m":{"oi":4000,"doi":0,"class":"flat","certain":false,"why":"no change in OI"}}}]},
 "dwoi":{"now":{"calls":5000,"puts":-3000,"net":2000},"15m":{"from_positions":800,"from_market":-100},"directional_15m":0.3},
 "gamma":{"hedge_per_1pct":12000,"top_strikes":[25600,25650],"note":"assumes dealers are short every option: not observable"},
 "pcr":{"now":{"pcr":1.1,"strikes":2,"volume_pcr":0.9},"volume_15m":1.2,"change_prev":0.01,"change_15m":0.2,"change_open":0.4,
        "strikes":[{"strike":25600,"pcr":2.0},{"strike":25650,"pcr":0.83}],"percentile":null,"sessions":3,
        "reading":"rising PCR with price up: puts written under the market"},
 "parity":{"forward":25640,"forward_source":"put-call parity, 5 strikes","forward_spread":0.7,
           "strikes":[{"strike":25600,"dev":0.3,"minutes":3},{"strike":25650,"dev":-2.5,"minutes":3,"flag":true}],
           "flags":[{"strike":25650,"dev":-2.5,"why":["spread assumed (no book)"]}]},
 "flow":{"5m":{"dp":3.5,"volume":12000,"obi":0.2,"ofi":0.4,"obi_touch":0.1,"aggressor":0.3,"buy_share":0.65,"buy":7800,"sell":4200},
         "15m":{"dp":-1.0,"volume":30000,"obi":0.1,"ofi":-0.2,"obi_touch":0.0,"aggressor":0.05,"buy_share":0.52,"buy":15600,"sell":14400},
         "state":"aggressive buying","volume_median_5m":9000,"atm_calls_aggressor":0.2,"atm_puts_aggressor":-0.1},
 "score":{"value":0.21,"band":"mildly bullish","uncertain":false,"conflicting":false,"positive":0.3,"negative":0.09,"label":"mildly bullish",
   "parts":[{"name":"structure","raw":{"5m":0.2,"15m":-0.1,"60m":-0.4},"direction":-1,"score":-0.1,"weight":20,"contribution":-0.04,
             "confidence":0.5,"as_of":"10:15","why":"mean trend score of 5m, 15m, 60m"},
            {"name":"flow","raw":{"state":"no book or trade-side data"},"direction":0,"score":null,"weight":20,"contribution":null,
             "confidence":null,"as_of":"10:16","why":"no book or trade-side data (depth_1m / flow_1m) for this pass"},
            {"name":"oi","raw":{"future_15m":"long build-up","options_score":0.35},"direction":1,"score":0.62,"weight":10,
             "contribution":0.25,"confidence":0.5,"as_of":"10:16","why":"near-ATM options: bullish accumulation"}],
   "missing":["flow"],"supporting":["oi"],"against":["structure"],
   "status":"descriptive, not tested: no trend configuration beat always-up/down out of sample","near_expiry":true}})JSON";
} // namespace

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    namespace od = altair::ui::oi_engine_detail;
    {
        // The C++ rules give engine.py's numbers on the shared fixture.
        QFile fx(QStringLiteral(ALTAIR_SOURCE_DIR "/research/oi/fixtures/engine_formulas.json"));
        check(fx.open(QIODevice::ReadOnly), "fixture: research/oi/fixtures/engine_formulas.json opens");
        const QJsonObject f = QJsonDocument::fromJson(fx.readAll()).object();
        const double atm = f.value(QStringLiteral("atm")).toDouble(), step = f.value(QStringLiteral("step")).toDouble();
        const int band = f.value(QStringLiteral("band")).toInt();
        const QJsonArray rows = f.value(QStringLiteral("rows")).toArray();
        const QJsonArray want = f.value(QStringLiteral("buckets")).toArray();
        std::vector<od::OiRow> r;
        bool buckets_ok = rows.size() == want.size() && !rows.isEmpty();
        for (int i = 0; i < rows.size(); ++i) {
            const QJsonArray x = rows[i].toArray();
            const bool call = x[1].toString() == QLatin1String("CE");
            r.push_back({x[0].toDouble(), call, x[2].isDouble() ? x[2].toDouble() : od::kNaN});
            buckets_ok = buckets_ok && od::bucket(x[0].toDouble(), call, atm, step, band) == want[i].toString();
        }
        check(buckets_ok, "fixture: ITM / ATM / OTM as engine.py bucket()");
        const od::Pcr p = od::paired_pcr(r, atm, step, band);
        const QJsonObject wp = f.value(QStringLiteral("pcr")).toObject();
        const auto w = [&](const char* k) { return wp.value(QLatin1String(k)).isDouble() ? wp.value(QLatin1String(k)).toDouble() : od::kNaN; };
        check(near(p.pcr, w("pcr")) && p.strikes == wp.value(QStringLiteral("strikes")).toInt(), "fixture: paired PCR and strike count as engine.py");
        check(near(p.itm, w("pcr_itm")) && near(p.atm, w("pcr_atm")) && near(p.otm, w("pcr_otm")), "fixture: ITM / ATM / OTM PCR as engine.py");
        bool q_ok = !f.value(QStringLiteral("quadrants")).toArray().isEmpty();
        for (const auto& x : f.value(QStringLiteral("quadrants")).toArray()) {
            const QJsonArray a = x.toArray();
            q_ok = q_ok && od::quadrant(a[0].isDouble() ? a[0].toDouble() : od::kNaN, a[1].isDouble() ? a[1].toDouble() : od::kNaN) == a[2].toString();
        }
        check(q_ok, "fixture: price x OI quadrant as positioning.build_up()");
    }
    using altair::ui::OiEngineView;
    auto* part = new QWidget;
    OiEngineView v(part);
    check(v.count() == 6 && v.tabText(OiEngineView::Participants) == QStringLiteral("Participants"), "six sections, Participants third");
    check(v.tabText(0) == QStringLiteral("Market overview") && v.tabText(5) == QStringLiteral("Final intelligence"), "section names");
    check(v.overview_text().contains(QStringLiteral("No engine reading")) && v.parts()->rowCount() == 0, "no engine key: says so, empty tables");
    v.set_engine(QJsonDocument::fromJson(kSample).object());
    // Market overview.
    const QString ov = v.overview_text();
    check(ov.contains(QStringLiteral("Snapshot 10:16")) && ov.contains(QStringLiteral("feed 0.2 min old")), "overview: snapshot time and feed age");
    check(ov.contains(QStringLiteral("1 contract stale (NIFTY26D2225700CE 7m)")) && ov.contains(QStringLiteral("1 with no trade today")),
          "overview: stale with age, missing counted, never shown as 0");
    check(ov.contains(QStringLiteral("Forward 25,640.0")) && ov.contains(QStringLiteral("put-call parity, 5 strikes")), "overview: forward and its source");
    check(ov.contains(QStringLiteral("forward − spot +29.0")) && !ov.contains(QStringLiteral("carry")),
          "overview: forward over spot in points (an annual carry rate misleads near expiry)");
    check(ov.contains(QStringLiteral("pullback in a 60m downtrend")), "overview: the trend reading");
    check(v.trend()->rowCount() == 3 && cell(v.trend(), 2, 2).contains(QStringLiteral("unknown (3 bars, needs 15)")), "trend: every timeframe, unknown says why");
    check(cell(v.trend(), 1, 5) == QStringLiteral("lower highs and lows") && cell(v.trend(), 0, 4) == QStringLiteral("9 above 21"), "trend: EMA and swings");
    check(v.levels()->rowCount() == 2 && cell(v.levels(), 1, 3) == QStringLiteral("flipped 10:05"), "levels: flipped with its time");
    check(fg(v.levels(), 1, 0) == od::green() && fg(v.levels(), 0, 0) == od::red(), "levels: support green, resistance red");
    // OI analysis at the pass.
    check(v.live_atm() == 25650.0, "OI: live ATM from the forward (no tick yet: the pass's)");
    check(near(v.live_pcr().pcr, 4500.0 / 4000.0) && v.live_pcr().strikes == 2, "OI: PCR only over strikes with both sides");
    check(v.contracts()->rowCount() == 3 && cell(v.contracts(), 0, 0) == QStringLiteral("FUT"), "OI: future first");
    check(cell(v.contracts(), 1, 0) == QStringLiteral("25,600 PE") && cell(v.contracts(), 1, 1) == QStringLiteral("ATM"), "OI: contract and bucket");
    check(cell(v.contracts(), 1, 6) == QStringLiteral("+500") && cell(v.contracts(), 1, 7) == QStringLiteral("+1,000*"),
          "OI: change vs 15m and the open (* = open from the NSE close)");
    check(ov.contains(QStringLiteral("open: 1 from the NSE close of 2026-12-18 (*), 0 unknown")),
          "overview: where the open snapshot came from, and which close");
    check(cell(v.contracts(), 1, 8) == QStringLiteral("short build-up") && fg(v.contracts(), 1, 8) == od::green(),
          "OI: put writing reads green (bullish for the index)");
    check(cell(v.contracts(), 0, 8) == QStringLiteral("long build-up?") && fg(v.contracts(), 0, 8) == od::grey(), "OI: an uncertain class is marked and grey");
    check(cell(v.contracts(), 2, 0).contains(QStringLiteral("stale 7m")), "OI: a stale contract says so");
    check(v.contracts()->item(1, 8)->toolTip().contains(QStringLiteral("writers opened (from iv)")), "OI: the why on hover");
    v.set_window(3);
    check(cell(v.contracts(), 0, 8) == QStringLiteral("short covering"), "OI: class for another snapshot");
    v.set_window(2);
    check(cell(v.buckets(), 4, 0) == QStringLiteral("ATM puts") && cell(v.buckets(), 4, 1) == QStringLiteral("4,500"), "buckets: ATM puts OI");
    check(cell(v.buckets(), 4, 4) == QStringLiteral("+1,000") && cell(v.buckets(), 4, 7) == QStringLiteral("5,000"), "buckets: 15m change, pass volume");
    check(cell(v.buckets(), 5, 1) == QStringLiteral("—"), "buckets: OTM puts with no known OI show no number, not 0");
    check(v.oi_text().contains(QStringLiteral("bullish accumulation")) && v.oi_text().contains(QStringLiteral("ATM to OTM")), "OI: accumulation and shift");
    // Order flow, options analytics, final intelligence.
    check(v.flow()->rowCount() == 2 && v.flow_text().contains(QStringLiteral("aggressive buying")), "flow: book and trades, two windows");
    check(cell(v.flow(), 0, 6) == QStringLiteral("+0.30") && cell(v.flow(), 0, 3) == QStringLiteral("+0.20"), "flow: trades vs book apart");
    check(v.options_text().contains(QStringLiteral("assumes dealers are short every option")), "options: gamma states its assumption");
    check(v.parity()->rowCount() == 2 && cell(v.parity(), 1, 4).startsWith(QStringLiteral("off parity: spread assumed")), "options: parity flag and why");
    check(cell(v.pcr(), 5, 1).contains(QStringLiteral("3 sessions")), "options: percentile needs history, says how much");
    const QString sc = v.score_text();
    check(sc.contains(QStringLiteral("+0.21")) && sc.contains(QStringLiteral("mildly bullish")) && sc.contains(QStringLiteral("pass 10:16")),
          "score: value, band and time");
    check(sc.contains(QStringLiteral("Left out (no data): Order flow")) && sc.contains(QStringLiteral("half weight")), "score: missing part and near expiry");
    check(v.parts()->rowCount() == 3 && cell(v.parts(), 1, 2) == QStringLiteral("no data") && cell(v.parts(), 1, 3) == QStringLiteral("—"),
          "parts: a missing part shows no data, not 0");
    check(cell(v.parts(), 2, 5) == QStringLiteral("+0.250") && cell(v.parts(), 2, 4) == QStringLiteral("10.0"), "parts: weight and contribution");
    // Ticks: OI, its changes, the quadrant of the last tick, buckets and PCR move; the forward follows the future.
    v.live(QStringLiteral("NSE:NIFTY26D2225600PE"), 2600, 38);
    v.paint_live();
    check(cell(v.contracts(), 1, 2) == QStringLiteral("2,600") && cell(v.contracts(), 1, 3) == QStringLiteral("+600"), "tick: OI and its change since the last tick");
    check(cell(v.contracts(), 1, 6) == QStringLiteral("+1,100"), "tick: change vs 15 minutes back moves");
    check(cell(v.contracts(), 1, 12) == QStringLiteral("short build-up"), "tick: price down with OI up is short build-up (observed)");
    check(near(v.live_pcr().pcr, 5100.0 / 4000.0), "tick: PCR moves");
    check(cell(v.buckets(), 4, 1) == QStringLiteral("5,100"), "tick: bucket OI moves");
    v.live(QStringLiteral("NSE:NIFTY26D2225600PE"), 2600, 38);
    v.paint_live();
    check(cell(v.contracts(), 1, 3) == QStringLiteral("+600"), "tick: the same state again changes nothing");
    v.live(QStringLiteral("NSE:NIFTY26DECFUT"), od::kNaN, 25721);
    v.paint_live();
    check(v.live_atm() == 25700.0, "tick: forward follows the future, ATM moves");
    check(cell(v.contracts(), 1, 1) == QStringLiteral("OTM"), "tick: 25600 put is OTM once ATM is 25700");
    check(cell(v.contracts(), 0, 2) == QStringLiteral("1.0 L"), "tick: a future tick without OI keeps the pass's OI");
    v.live(QStringLiteral("NSE:NIFTY99"), 1, 1);
    check(v.symbols().size() == 7, "a symbol it does not follow is ignored; follows the chain and the future");
    v.set_engine({});
    check(v.contracts()->rowCount() == 0 && v.symbols().isEmpty(), "a pass without the engine clears it");
    std::printf("%s\n", failures == 0 ? "all oi engine checks passed" : "oi engine checks did not pass");
    return failures == 0 ? 0 : 1;
}
