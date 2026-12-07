// Tests for live/vol_surface_model.hpp: the minute surface read from a
// simulated NIFTY chain (two expiries), its CSV, and the IV/RV strike check
// an option seller asks it.

#include <live/sim.hpp>
#include <live/vol_surface_model.hpp>

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace {

int failures = 0;
void check(bool ok, const char* what) {
    std::printf("  %s: %s\n", ok ? "ok" : "BAD", what);
    if (!ok) ++failures;
}

using namespace altair;
using namespace altair::live;

std::vector<LiveInstrument> universe(std::int64_t today) {
    std::vector<LiveInstrument> u;
    const auto add = [&u](std::uint32_t tok, const std::string& sym, const char* under, LiveKind k, double strike, std::int64_t expiry) {
        LiveInstrument i;
        i.token = tok; i.symbol = sym; i.fyers = "NSE:" + sym; i.underlying = under; i.kind = k; i.strike = strike;
        i.lot = 65; i.expiry_day = expiry; i.tick = 0.05;
        u.push_back(i);
    };
    add(kLiveNiftyToken, "NIFTY 50", "NIFTY", LiveKind::Index, 0, 0);
    add(kLiveVixToken, "INDIA VIX", "INDIAVIX", LiveKind::Index, 0, 0);
    add(11, "NIFTY26OCTFUT", "NIFTY", LiveKind::Future, 0, today + 20);
    std::uint32_t tok = 1000;
    for (int k = 23000; k <= 25000; k += 50)
        for (const auto& [tag, exp] : {std::pair{"W", today + 2}, std::pair{"X", today + 9}}) {
            add(++tok, std::string("NIFTY") + tag + std::to_string(k) + "CE", "NIFTY", LiveKind::Call, k, exp);
            add(++tok, std::string("NIFTY") + tag + std::to_string(k) + "PE", "NIFTY", LiveKind::Put, k, exp);
        }
    return u;
}

} // namespace

int main() {
    std::printf("vol surface model\n");
    const std::int64_t today = parse_day("2026-10-01");
    const auto u = universe(today);
    LiveEngine e(u, [](const LiveInstrument&, bool, double qty, double px, std::int64_t) { return 0.0005 * qty * px; });
    const auto csv = std::filesystem::temp_directory_path() / "altair_vs_test" / "surface.csv";
    std::error_code ec;
    std::filesystem::remove(csv, ec);
    auto owned = std::make_unique<LiveVolSurfaceModel>(std::vector<LiveVolInputs>{LiveVolInputs{"NIFTY", 0.004, 0.75, 24000.0}},
                                                       std::set<std::int64_t>{}, csv);
    const LiveVolSurfaceModel* m = owned.get();
    e.add_model(std::move(owned));
    LiveSimSeeds seeds;
    seeds.nifty = 24000; seeds.banknifty = 54000; seeds.vix = 13;
    const std::int64_t open_ns = (today * 86400 + 9 * 3600 + 15 * 60 - 19800) * 1'000'000'000LL;
    LiveSim sim(u, seeds, 11, open_ns);
    sim.board([&](const LiveInstrument&, const LiveSimEvent& ev) { e.on_quote(ev.quote, open_ns); });
    for (int step = 0; step < 40 * 60; ++step) {
        sim.step(1'000'000'000, [&](const LiveInstrument&, const LiveSimEvent& ev) {
            e.on_quote(ev.quote, sim.now_ns());
            if (ev.trade) e.on_trade(ev.price, ev.price.exchange_ts_ns);
        });
        e.advance(sim.now_ns());
    }
    const LiveSurfaceState* s = m->state("NIFTY");
    if (s != nullptr && !s->why.empty()) std::printf("    why: %s\n", s->why.c_str());
    check(s != nullptr && s->why.empty(), "NIFTY surface read");
    if (s == nullptr) return 1;
    std::printf("    ATM %.2f RV %.2f RR25 %.2f fly25 %.2f var swap %.2f term %.2f %s, picks %.0f/%.0f\n", 100 * s->stats.atm_iv,
                100 * s->rv_forecast, 100 * s->stats.rr25, 100 * s->stats.fly25, 100 * s->stats.var_swap, 100 * s->term_slope,
                s->sticky.label().c_str(), s->put_pick, s->call_pick);
    check(std::isfinite(s->stats.atm_iv) && s->stats.atm_iv > 0.02 && s->stats.atm_iv < 1.0, "ATM IV is a sane vol");
    check(std::isfinite(s->stats.var_swap), "var swap vol read");
    check(std::isfinite(s->term_slope), "term slope across the two expiries");
    check(s->expiry_day == today + 2, "the sold expiry is the nearest");
    check(s->rv_forecast > 0.0, "RV forecast set");
    // The seller's check agrees with the smile: a picked strike passes, an ITM one is refused.
    if (s->put_pick > 0.0) {
        for (const auto& i : u)
            if (i.kind == LiveKind::Put && i.expiry_day == today + 2 && i.strike == s->put_pick)
                check(m->iv_check(i).empty(), "the IV/RV put pick passes iv_check");
    }
    for (const auto& i : u)
        if (i.kind == LiveKind::Put && i.expiry_day == today + 2 && i.strike == 25000.0)
            check(!m->iv_check(i).empty(), "a deep ITM put is refused (its OTM call twin is read)");
    std::ifstream in(csv);
    std::string head, line;
    std::getline(in, head);
    int rows = 0;
    while (std::getline(in, line)) ++rows;
    check(head.rfind("time,under,expiry_day", 0) == 0 && rows >= 2 * 30, "a CSV row per expiry per minute");
    std::printf("%s (%d failures)\n", failures == 0 ? "all checks passed" : "some checks did not pass", failures);
    return failures == 0 ? 0 : 1;
}
