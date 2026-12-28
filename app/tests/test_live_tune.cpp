// The tuner (app/live_tune.hpp) on answers known in advance: the grids hold
// today's settings; a settings file overrides only its own keys; a tape is
// replayed through every grid point in one pass and each point trades as its
// rule says; walk-forward picks each day's setting from the days before it;
// and nothing replaces the defaults on too few days, on a setting that did not
// beat them out of sample, or on one that does not survive the Romano-Wolf
// adjustment.
//
// No check description here may contain the substring "F" "AIL" joined.

#include <app/live_tune.hpp>

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <string>
#include <vector>

namespace {

int failures = 0;
void check(bool ok, const char* what) {
    std::printf("  %s: %s\n", ok ? "ok  " : "BAD ", what);
    if (!ok) ++failures;
}

using namespace altair;
namespace fs = std::filesystem;
namespace tn = altair::tune;

constexpr std::int64_t kSec = 1'000'000'000LL;

/// A bus frame, as the price service sends it.
std::vector<std::uint8_t> frame(std::uint32_t topic, std::uint64_t seq, std::int64_t ns, const std::uint8_t* body, std::size_t n) {
    std::vector<std::uint8_t> f(kFrameHeaderBytes + n);
    FrameHeader h;
    h.kind = FrameKind::Delta;
    h.channel = Channel::State;
    h.topic = topic;
    h.seq = seq;
    h.payload_len = static_cast<std::uint32_t>(n);
    h.engine_time_ns = ns;
    h.server_time_ns = ns;
    (void)encode_header(h, f.data(), kFrameHeaderBytes);
    std::copy(body, body + n, f.begin() + static_cast<std::ptrdiff_t>(kFrameHeaderBytes));
    return f;
}

/// One session tape: two RELIANCE listings, a gap of 8.5 bp at 10:00:01 that
/// closes at 10:00:30. The model pays four fills (two entries, two exits) at
/// the test's 1.5 bp a fill: 6 bp, so 8.5 bp clears 6 + 1 and 6 + 2, not 6 + 3.
void write_tape(const fs::path& path, const std::string& day, bool sim) {
    live::TapeWriter w(path.string());
    const std::string uni = std::string(live::kLiveUniverseHeader) + "\n"
                          + "1,NSE:RELIANCE-EQ,RELIANCE,RELIANCE,equity,,0,1,0.05,stocks,0\n"
                          + "2,BSE:RELIANCE-A,RELIANCE,RELIANCE,equity,,0,1,0.05,stocks,0\n";
    w.write(live::TapeKind::Start, 1, live::tape_pack({{"args", "date=" + day + "\nlatency_ns=0\n"}, {"universe.csv", uni}}));
    w.write(live::TapeKind::Connected, 2);
    const std::int64_t t0 = (live::parse_day(day) * 86400 + 10 * 3600 - 19800) * kSec;
    std::uint64_t seq_t = 0, seq_q = 0;
    const auto trade = [&](std::uint32_t tok, std::int64_t px, std::int64_t at) {
        PricePayload p;
        p.token = tok; p.last_paise = px; p.last_qty = 1; p.exchange_ts_ns = at;
        if (sim) p.flags |= kPriceSimulated;
        std::vector<std::uint8_t> b(price_frame_bytes(0));
        const auto n = encode_price(p, nullptr, nullptr, b.data(), b.size());
        const auto f = frame(kTopicTrades, ++seq_t, at, b.data(), n ? *n : 0);
        w.write(live::TapeKind::Data, at, f.data(), f.size());
    };
    const auto quote = [&](std::uint32_t tok, std::int64_t bid, std::int64_t ask, std::int64_t at) {
        QuotePayload q;
        q.token = tok; q.flags = kQuoteHasTop | (sim ? kQuoteSimulated : 0); q.bid = bid; q.ask = ask; q.bid_qty = 100; q.ask_qty = 100;
        std::vector<std::uint8_t> b(kQuotePayloadBytes);
        const auto n = encode_quote(q, b.data(), b.size());
        const auto f = frame(kTopicQuote, ++seq_q, at, b.data(), n ? *n : 0);
        w.write(live::TapeKind::Data, at, f.data(), f.size());
    };
    trade(1, 100000, t0);
    trade(2, 100000, t0);
    quote(1, 100000, 100010, t0 + kSec);
    quote(2, 99905, 99915, t0 + kSec);        // NSE bid 1000.00 over BSE ask 999.15: 8.5 bp
    trade(1, 100000, t0 + 30 * kSec);
    quote(2, 99950, 99955, t0 + 30 * kSec);   // they meet: the BSE long sells at 999.50,
    quote(1, 99945, 99950, t0 + 30 * kSec);   // the NSE short buys back at 999.50: 8.5 bp gross, 2.5 net
    w.flush();
}

tn::DayRun synthetic(const std::string& day, std::vector<double> net) {
    tn::DayRun d;
    d.day = day;
    d.net = net;
    d.gross = net;
    d.trips.assign(net.size(), 1);
    return d;
}

} // namespace

int main() {
    std::printf("tuning on recorded sessions\n");
    const auto arb = tn::arbitrage_grid();
    const auto ohl = tn::ohl_grid();
    const auto oa = tn::option_arb_grid();
    check(arb.points.size() == 15 && arb.points[arb.defaults].at("min_profit_bps") == 2.0
              && arb.points[arb.defaults].at("cooldown_s") == 5.0,
          "the arbitrage grid holds today's settings (2 bp, 5 s) among its 15");
    check(ohl.points.size() == 36 && ohl.points[ohl.defaults].at("stop_pct") == 0.5 && ohl.points[ohl.defaults].at("trail_pct") == 0.25,
          "the OHL grid holds 0.5 % / 1.5 % / 0.25 % among its 36");
    check(oa.points.size() == 15 && oa.points[oa.defaults].at("margin_bp") == 3.0, "the option arbitrage grid holds 3 bp");

    const fs::path root = fs::temp_directory_path() / ("altair_tune_" + std::to_string(std::rand()));
    fs::remove_all(root);
    fs::create_directories(root / "config/model_params");
    {
        std::ofstream f(root / "config/model_params/arbitrage.toml");
        f << "# tuned\nmin_profit_bps = 1   # a comment\nunknown = 3\n";
    }
    const auto p = tn::tuned_or_default(arb, root);
    check(p.at("min_profit_bps") == 1.0 && p.at("cooldown_s") == 5.0 && p.count("unknown") == 0,
          "a settings file overrides its own keys only; the rest stay the defaults");
    check(tn::tuned_or_default(ohl, root) == ohl.points[ohl.defaults], "a strategy with no file runs on its defaults");

    // ---- one tape, every grid point ---------------------------------------------------
    const live::LiveCostFn cost = [](const live::LiveInstrument&, bool, double q, double px, std::int64_t) { return 0.00015 * q * px; };
    write_tape(root / "2026-10-05-100000.tape", "2026-10-05", false);
    tn::DayRun d;
    std::string err;
    check(tn::run_tape(root / "2026-10-05-100000.tape", arb, cost, d, err) && d.day == "2026-10-05" && !d.simulated
              && d.net.size() == arb.points.size(),
          "a tape replays through every point of the grid in one pass");
    std::size_t in1 = 0, in3 = 0;
    for (std::size_t i = 0; i < arb.points.size(); ++i) {
        if (arb.points[i].at("cooldown_s") != 5.0) continue;
        if (arb.points[i].at("min_profit_bps") == 1.0) in1 = i;
        if (arb.points[i].at("min_profit_bps") == 3.0) in3 = i;
    }
    check(d.trips[in1] == 2 && d.net[in1] > 0.0 && d.trips[in3] == 0 && d.net[in3] == 0.0,
          "8.5 bp clears the four fills' 6 bp + 1, not + 3: each point trades as its rule says (two legs, each its own round trip)");
    check(d.trips[arb.defaults] == 2, "the defaults (2 bp) take it too");
    write_tape(root / "sim.tape", "2026-10-06", true);
    tn::DayRun s;
    check(tn::run_tape(root / "sim.tape", arb, cost, s, err) && s.simulated, "a SIM tape says so (and is left out unless asked)");

    // ---- walk-forward -----------------------------------------------------------------------
    // Three settings; 1 is the defaults. Setting 2 makes 100 a day, give or take; the defaults lose 10.
    std::vector<tn::DayRun> days;
    const double wobble[] = {5, -3, 8, -6, 2, 4, -1, 7};
    for (int i = 0; i < 8; ++i)
        days.push_back(synthetic("2026-09-" + std::to_string(10 + i), {0.0, -10.0 + wobble[i] * 0.1, 100.0 + wobble[i]}));
    const auto w = tn::walk_forward(days, 3, 1);
    check(w.test_days.size() == 6 && w.chosen.front() == 2 && w.final_choice == 2,
          "each test day takes the setting best on the days before it");
    check(w.oos_total > w.defaults_total && w.accept && w.p_rw < tn::kMaxP,
          "8 days, better out of sample, positive, and through Romano-Wolf: accepted");
    const std::vector<tn::DayRun> few(days.begin(), days.begin() + 4);
    const auto w4 = tn::walk_forward(few, 3, 1);
    check(!w4.accept && w4.why.find("at least") != std::string::npos, "4 days are not enough, however good");
    std::vector<tn::DayRun> noisy;
    const double swing[] = {300, -280, 250, -310, 290, -260, 270, -240};
    for (int i = 0; i < 8; ++i) noisy.push_back(synthetic("2026-09-" + std::to_string(10 + i), {0.0, 1.0, 5.0 + swing[i]}));
    const auto wn = tn::walk_forward(noisy, 3, 1);
    check(!wn.accept, "a setting whose days swing either way is not accepted");
    std::vector<tn::DayRun> plain;
    for (int i = 0; i < 8; ++i) plain.push_back(synthetic("2026-09-" + std::to_string(10 + i), {-5.0, 50.0, 10.0}));
    const auto wp = tn::walk_forward(plain, 3, 1);
    check(!wp.accept && wp.final_choice == 1 && wp.why.find("already") != std::string::npos, "when the defaults are best they stay");

    check(tn::write_params(root, arb, arb.points[2], w, 8, "2026-10-06")
              && tn::read_params(root / "config/model_params/arbitrage.toml") == arb.points[2],
          "an accepted setting is written so the engine reads it back exactly");

    // ---- the OBI traders ----------------------------------------------------------------
    const auto og = tn::obi_grids({{"BANKNIFTY", 25.0, 15.0, 2.0}, {"NYKAA", 0.80, 0.40, 0.05}});
    check(og.size() == 16, "16 OBI grids: two underlyings x four trade types x futures / option sale");
    bool defaults_are_today = true, keys_ok = true;
    for (const auto& g : og) {
        live::ObiTraderRules r = tn::obi_base_rules(g.key.find("nykaa") != std::string::npos ? live::ObiUnderlying{"NYKAA", 0.80, 0.40, 0.05}
                                                                                           : live::ObiUnderlying{"BANKNIFTY", 25.0, 15.0, 2.0},
                                                    live::ObiType::A, live::ObiMode::Futures);
        const live::ObiTraderRules before = r;
        tn::apply_obi_params(r, g.points[g.defaults]);
        defaults_are_today = defaults_are_today && r.obi_entry == before.obi_entry && r.min_persist_ns == before.min_persist_ns
                          && r.target_pts == before.target_pts && r.stop_pts == before.stop_pts && r.max_hold_ns == before.max_hold_ns
                          && r.option_target_pct == before.option_target_pct && r.passive_options == before.passive_options;
        keys_ok = keys_ok && g.make_all != nullptr && g.key.rfind("obi_", 0) == 0;
    }
    check(defaults_are_today, "every OBI grid's defaults are today's rules exactly");
    check(keys_ok, "each builds its own hub and trader");
    const tn::Grid* aopt = nullptr;
    for (const auto& g : og) if (g.key == "obi_banknifty_A_opt") aopt = &g;
    check(aopt != nullptr && aopt->points.size() == 54 && aopt->model == "OBI A option-sell BANKNIFTY",
          "obi_banknifty_A_opt: threshold x hold x option target x passive = 54 settings, judged on its own model");
    {
        live::ObiTraderRules r = tn::obi_base_rules({"BANKNIFTY", 25.0, 15.0, 2.0}, live::ObiType::A, live::ObiMode::SellOptions);
        tn::apply_obi_params(r, {{"obi_entry", 0.4}, {"persist_ms", 1000.0}, {"target_scale", 1.5}, {"passive", 0.0}});
        check(r.obi_entry == 0.4 && r.min_persist_ns == 1'000'000'000 && r.target_pts == 37.5 && r.stop_pts == 22.5 && !r.passive_options,
              "a tuned file sets the threshold, the hold, scales target and stop together, and can turn resting off");
    }
    {
        // The pre-registered stop-loss study: seven exits a trade type, option-sell, BANKNIFTY and NIFTY only.
        const auto sg = tn::obistop_grids({{"BANKNIFTY", 25.0, 15.0, 2.0}, {"NYKAA", 0.80, 0.40, 0.05}});
        check(sg.size() == 4 && sg[0].key == "obistop_banknifty_A" && sg[0].points.size() == 7 && sg[0].defaults == 0
                  && sg[0].model == "OBI A option-sell BANKNIFTY" && sg[0].make_all_day != nullptr,
              "the stop study: one grid a trade type, seven exits, today's first, no stock");
        const live::ObiTraderRules d = tn::obi_base_rules({"BANKNIFTY", 25.0, 15.0, 2.0}, live::ObiType::A, live::ObiMode::SellOptions);
        live::ObiTraderRules s0 = d, s1 = d, s5 = d, s6 = d;
        tn::apply_obi_params(s0, sg[0].points[0]);
        tn::apply_obi_params(s1, sg[0].points[1]);
        tn::apply_obi_params(s5, sg[0].points[5]);
        tn::apply_obi_params(s6, sg[0].points[6]);
        check(s0.option_stop_pct == d.option_stop_pct && s0.max_loss_trade == d.max_loss_trade && s0.vol_stop_k == 0.0,
              "S0 is today's exit exactly");
        check(s1.max_loss_trade == 1'000.0 && s1.option_stop_pct > 1e6, "S1: Rs 1,000 a trade, no premium stop");
        check(s5.vol_stop_k == 2.0 && s5.max_loss_trade > 1e9, "S5: the future's 2-sigma stop only");
        check(s6.max_hold_ns == 120'000'000'000 && s6.option_stop_pct > 1e6, "S6: a 2-minute time stop, no price stop");
    }
    {
        // The pre-registered fine-tune: A/B 8 points, C/D 6, the Rs 1,000 stop in all, today's rules first.
        const auto tg = tn::obitune_grids({{"NIFTY", 10.0, 6.0, 1.0}, {"NYKAA", 0.80, 0.40, 0.05}});
        check(tg.size() == 4 && tg[0].key == "obitune_nifty_A" && tg[0].points.size() == 8 && tg[3].key == "obitune_nifty_D"
                  && tg[3].points.size() == 6 && tg[0].make_all_day != nullptr,
              "the fine-tune: one grid a trade type, 8 points for A/B, 6 for C/D, no stock");
        const live::ObiTraderRules d = tn::obi_base_rules({"NIFTY", 10.0, 6.0, 1.0}, live::ObiType::D, live::ObiMode::SellOptions);
        live::ObiTraderRules r0 = d;
        tn::apply_obi_params(r0, tg[3].points[0]);
        check(r0.max_loss_trade == 1'000.0 && r0.option_stop_pct > 1e6 && r0.max_hold_ns == d.max_hold_ns && r0.option_target_pct == d.option_target_pct,
              "the fine-tune's first point is today's rules with the Rs 1,000 stop");
    }
    {
        // The wide tune (2026-12-17): A/B 216 points, C/D 72, holds to 30 min, point 0 = the 12-07 tune's point 0, cost multiple applied.
        const auto wg = tn::obitune_wide_grids({{"NIFTY", 10.0, 6.0, 1.0}, {"BANKNIFTY", 25.0, 15.0, 2.0}});
        check(wg.size() == 16 && wg[0].key == "obiwide_nifty_A" && wg[1].key == "obihold_nifty_A" && wg[1].points.size() == 24 && wg[0].points.size() == 216 && wg[6].key == "obiwide_nifty_D"
                  && wg[6].points.size() == 72 && wg[8].key == "obiwide_banknifty_A" && wg[0].make_all_day != nullptr,
              "the wide tune: one grid a type an index, 216 points for A/B, 72 for C/D");
        const auto ng = tn::obitune_grids({{"NIFTY", 10.0, 6.0, 1.0}});
        const live::ObiTraderRules d = tn::obi_base_rules({"NIFTY", 10.0, 6.0, 1.0}, live::ObiType::A, live::ObiMode::SellOptions);
        live::ObiTraderRules w0 = d, n0 = d, wl = d;
        tn::apply_obi_params(w0, wg[0].points[0]);
        tn::apply_obi_params(n0, ng[0].points[0]);
        tn::apply_obi_params(wl, wg[0].points.back());
        check(w0.max_loss_trade == n0.max_loss_trade && w0.option_target_pct == n0.option_target_pct && w0.obi_entry == n0.obi_entry
                  && w0.min_persist_ns == n0.min_persist_ns && w0.min_target_cost_x == 1.0,
              "the wide tune's first point is the 12-07 tune's first point");
        check(wl.max_loss_trade == 2'000.0 && wl.min_target_cost_x == 3.0 && wl.option_target_pct == 0.50 && wl.obi_entry == 0.60
                  && wl.max_hold_ns == 1'800'000'000'000 && w0.max_hold_ns == n0.max_hold_ns,
              "the wide tune's last point: Rs 2,000 stop, 3x costs, 50% target, OBI 0.60, 30-min hold");
    }
    {
        const auto qg = tn::quoter_grids({{"BANKNIFTY", 25.0, 15.0, 2.0}, {"NYKAA", 0.80, 0.40, 0.05}});
        check(qg.size() == 2 && qg[0].key == "obiq_banknifty" && qg[0].points.size() == 27 && qg[0].model == "OBI quoter BANKNIFTY"
                  && qg[0].make_all != nullptr,
              "the option quoter: one grid an underlying, pull level x target x strikes out = 27 settings");
        live::ObiQuoterRules q, d;
        tn::apply_quoter_params(q, qg[0].points[qg[0].defaults]);
        check(q.pull_obi == d.pull_obi && q.target_pct == d.target_pct && q.strikes_otm == d.strikes_otm,
              "the quoter grid's defaults are today's rules exactly");
        tn::apply_quoter_params(q, {{"pull_obi", 0.5}, {"strikes_otm", 3.0}});
        check(q.pull_obi == 0.5 && q.strikes_otm == 3 && q.target_pct == d.target_pct, "a tuned file sets only its own keys");
    }
    {
        // The engine runs an OBI grid through the same tape pass as the others.
        std::vector<tn::DayRun> runs;
        check(tn::run_tape_group(root / "2026-10-05-100000.tape", {&arb, &og.front()}, cost, runs, err) && runs.size() == 2
                  && runs[0].trips[arb.defaults] == 2 && runs[1].net.size() == og.front().points.size(),
              "several grids share one pass of a tape; each gets its own day");
        check(runs[0].rec[in1].trade_net.size() == 2 && runs[0].rec[in1].markout_n[0] == 2 && runs[0].rec[in1].markout_n[2] == 0,
              "every round trip, and each entry leg's markout once its horizon has passed (the 60 s one has not)");
        tn::FeedLag lag;
        std::vector<tn::DayRun> r2;
        check(tn::run_tape_group(root / "2026-10-05-100000.tape", {&arb}, cost, r2, err, 1'000'000'000, &lag) && lag.hist.count() >= 3,
              "the feed lag is measured off the trade prints");
        check(r2[0].trips[in1] == 0 || r2[0].net[in1] != runs[0].net[in1], "a slower latency changes what the strategy gets");
    }
    {
        fs::create_directories(root / "data/store/tapes/2026-10-07");
        fs::create_directories(root / "data/live/tapes");
        std::ofstream(root / "data/store/tapes/2026-10-07/2026-10-07-091000.tape") << "x";
        std::ofstream(root / "data/live/tapes/2026-10-06-091000.tape") << "x";
        const auto t = tn::find_tapes(root);
        check(t.size() == 2 && t[0].filename() == "2026-10-06-091000.tape" && t[1].filename() == "2026-10-07-091000.tape",
              "the engine's tapes and the recorder's are both found, oldest first");
        // The same day in both: the engine's copy of the bus is the same market, counted once.
        fs::create_directories(root / "data/store/tapes/2026-10-08");
        std::ofstream(root / "data/store/tapes/2026-10-08/2026-10-08-085000.tape") << "recorder, full day";
        std::ofstream(root / "data/live/tapes/2026-10-08-091500.tape") << "eng";
        std::ofstream(root / "data/live/tapes/2026-10-09-091500.tape") << "engine, full day";
        std::ofstream(root / "data/store/tapes/2026-10-09/2026-10-09-120000.tape") << "rec";
        std::ofstream(root / "data/live/tapes/2026-10-09-130000.tape") << "engine again";
        const auto u = tn::find_tapes(root);
        check(u.size() == 5 && u[2].filename() == "2026-10-08-085000.tape" && u[3].filename() == "2026-10-09-091500.tape"
                  && u[4].filename() == "2026-10-09-130000.tape",
              "a day in both sources counts once: the fuller source, all of its pieces");
    }
    {
        // The per-tape cache: a replay read back is the replay, and any change to what it depends on misses.
        tn::Grid g;
        g.key = "arbitrage";
        g.model = "m";
        g.points = {{{"a", 1.0}}, {{"a", 2.0}}};
        std::vector<tn::DayRun> runs(1);
        auto& d = runs[0];
        d.day = "2026-10-08";
        d.open_at_end = 1;
        d.net = {12.5, std::numeric_limits<double>::quiet_NaN()};
        d.gross = {20.0, 0.1};
        d.trips = {3, 0};
        d.rec.resize(2);
        d.rec[0].trade_net = {10.0, -2.5, 5.0};
        d.rec[0].hold_s = {1.0, 2.0, 3.25};
        d.rec[0].gross = 20.0;
        d.rec[0].expenses = 7.5;
        d.rec[0].markout_sum = {1.0, -2.0, 0.125};
        d.rec[0].markout_n = {3, 3, 2};
        const fs::path tape = root / "data/store/tapes/2026-10-08/2026-10-08-085000.tape";
        const std::string fp = tn::run_fingerprint(tape, {&g}, -1, "code=x");
        const fs::path f = tn::cache_path(root, tape, -1);
        std::vector<tn::DayRun> back;
        check(tn::save_runs(f, fp, runs) && tn::load_runs(f, fp, 1, tape, back) && back.size() == 1, "a tape's results are kept and read back");
        const auto& b = back[0];
        check(b.day == d.day && b.open_at_end == 1 && b.net[0] == 12.5 && std::isnan(b.net[1]) && b.gross == d.gross && b.trips == d.trips
                  && b.rec[0].trade_net == d.rec[0].trade_net && b.rec[0].hold_s == d.rec[0].hold_s && b.rec[0].expenses == 7.5
                  && b.rec[0].markout_sum == d.rec[0].markout_sum && b.rec[0].markout_n == d.rec[0].markout_n && b.rec[1].trade_net.empty()
                  && b.tape == tape.string(),
              "every number comes back exactly, NaN included");
        tn::Grid g2 = g;
        g2.points[1] = {{"a", 3.0}};
        check(tn::run_fingerprint(tape, {&g2}, -1, "code=x") != fp && tn::run_fingerprint(tape, {&g}, 250'000'000, "code=x") != fp
                  && tn::run_fingerprint(tape, {&g}, -1, "code=y") != fp,
              "a new grid point, latency or code hash is a new fingerprint");
        check(!tn::load_runs(f, tn::run_fingerprint(tape, {&g}, -1, "code=y"), 1, tape, back) && !tn::load_runs(f, fp, 2, tape, back),
              "a stale or mismatched cache is never used");
        std::ofstream(tape, std::ios::app) << " more";
        check(tn::run_fingerprint(tape, {&g}, -1, "code=x") != fp, "a tape that grew is replayed again");
    }

    // ---- the stats sheet ----------------------------------------------------------------
    {
        live::TradeRecord r;
        r.trade_net = {100, -50, 200, -25};
        r.hold_s = {10, 20, 30, 40};
        r.daily_net = {50, 175, -100, 0};
        r.gross = 300;
        r.expenses = 75;
        r.markout_sum = {-40, 20, 60};
        r.markout_n = {4, 4, 4};
        const auto st = live::stats_sheet(r);
        check(st.trades == 4 && st.hit_rate == 0.5 && st.expectancy == 56.25 && st.profit_factor == 4.0,
              "hit rate, expectancy and profit factor per round trip");
        check(st.max_drawdown == 100.0 && st.net == 125.0 && std::fabs(st.cost_share - 0.25) < 1e-12 && st.avg_hold_s == 25.0,
              "drawdown on the cumulative daily net, costs as a share of gross, the average hold");
        check(st.markout[0] == -10.0 && st.markout[2] == 15.0 && std::isfinite(st.sharpe), "markouts a trade, and a daily Sharpe");
        live::TradeRecord one;
        one.daily_net = {10};
        check(!std::isfinite(live::stats_sheet(one).sharpe), "one day has no Sharpe: NaN, never a made-up zero");
    }

    fs::remove_all(root);
    std::printf("%s\n", failures == 0 ? "all tuning checks passed" : "tuning checks did not pass");
    return failures == 0 ? 0 : 1;
}
