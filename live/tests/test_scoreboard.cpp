// live/scoreboard.hpp: the nightly table is read, quoted fields survive, and a
// model with no row of its own takes its family's.

#include <live/scoreboard.hpp>

#include <cstdio>
#include <filesystem>
#include <fstream>

namespace {
int bad = 0;
void check(bool ok, const char* what) {
    std::printf("%s %s\n", ok ? "ok  " : "BAD ", what);
    if (!ok) ++bad;
}
}  // namespace

int main() {
    const auto p = std::filesystem::temp_directory_path() / "altair_scoreboard_test.csv";
    {
        std::ofstream o(p);
        o << "model,status,start_status,why,trades,sessions,net,brokerage_est,net_after_brokerage,net_per_trade,t_session\n"
          << "OBI C futures NYKAA,TESTING,TESTING,\"too few to judge (22/100 trades, 5/40 sessions)\",22,5,-1,0,-42061.72,-1,-6.07\n"
          << "Direction,FAILED,FAILED,failed its study,0,0,0,0,0,0,\n"
          << "Dir,TESTING,TESTING,shorter prefix,0,0,0,0,0,0,\n";
    }
    const auto t = altair::live::load_scoreboard(p.string());
    check(t.size() == 3, "three rows read");
    const auto* a = altair::live::scoreboard_find(t, "OBI C futures NYKAA");
    check(a && a->status == "TESTING" && a->why == "too few to judge (22/100 trades, 5/40 sessions)", "quoted why with commas kept whole");
    check(a && a->t_session == "-6.07" && a->net_after_brokerage == "-42061.72", "numbers by column name");
    const auto* d = altair::live::scoreboard_find(t, "Direction 10:15 ARMA");
    check(d && d->status == "FAILED", "a model takes its longest family prefix");
    check(altair::live::scoreboard_find(t, "Straddle IV>=RV NIFTY") == nullptr, "no row, no status");
    check(altair::live::load_scoreboard((p.string() + ".missing")).empty(), "a missing file is an empty table");
    std::filesystem::remove(p);
    return bad == 0 ? 0 : 1;
}
