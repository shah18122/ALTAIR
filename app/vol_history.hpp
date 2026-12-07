// app/vol_history.hpp -- the HAR volatility inputs from FYERS 5-minute history,
// shared by altair_live_engine and altair_tune (the OBI stop study replays the
// IV/RV strike pick, which needs the RV forecast as of each replayed day).
// Moved out of app/live_engine_main.cpp unchanged, 2026-12-07.

#pragma once

#include <analytics/har_rv.hpp>
#include <app/data_audit.hpp>
#include <app/forecast_tracks.hpp>
#include <app/fyers_source.hpp>
#include <live/models.hpp>
#include <live/universe.hpp>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <set>
#include <string>
#include <vector>

namespace altair::app::vol_history {

namespace fs = std::filesystem;
namespace ft = altair::forecast_tracks;
namespace da = altair::data_audit;
namespace lv = altair::live;

/// 5-minute bars of a dataset partition, cleaned, before `today` (IST days).
[[nodiscard]] inline std::vector<da::AuditBar> history_5m(const fs::path& dir, std::int64_t today) {
    ft::TrackInfo info;
    auto bars = ft::load_bars(dir, 5, info);
    ft::clean_bars(bars, info);
    bars.erase(std::remove_if(bars.begin(), bars.end(), [today](const da::AuditBar& b) { return da::audit_day(b.t) >= today; }),
               bars.end());
    return bars;
}

/// Per session day: realised variance (intraday + gap), and the gap's share.
struct DayRv { std::int64_t day = 0; double rv = 0.0, gap2 = 0.0, close = 0.0; };

[[nodiscard]] inline std::vector<DayRv> daily_rv(const std::vector<da::AuditBar>& bars) {
    std::vector<DayRv> out;
    std::size_t b = 0;
    double prev = 0.0;
    while (b < bars.size()) {
        const std::int64_t d = da::audit_day(bars[b].t);
        std::size_t e = b;
        std::vector<double> closes;
        while (e < bars.size() && da::audit_day(bars[e].t) == d) { closes.push_back(bars[e].c); ++e; }
        if (closes.size() >= 60) {   // a near-full session
            const double rv = altair::session_rv(closes, bars[b].o, prev);
            const double g = prev > 0.0 ? std::log(bars[b].o / prev) : 0.0;
            if (rv > 0.0) out.push_back({d, rv, g * g, closes.back()});
        }
        prev = closes.back();
        b = e;
    }
    return out;
}

/// HAR's one-day-ahead sigma, the session's share of daily variance, and the
/// last close, from 5-minute history.
[[nodiscard]] inline lv::LiveVolInputs vol_inputs(const std::string& under, const std::vector<DayRv>& rv, std::string& note) {
    lv::LiveVolInputs v;
    v.under = under;
    if (rv.size() < 60) { note += under + ": too little 5-minute history for HAR. "; return v; }
    std::vector<double> r;
    for (const auto& x : rv) r.push_back(x.rv);
    const auto f = altair::har_forecast(r, r.size() - 1, 1);
    if (!f) { note += under + ": HAR refused (" + std::string(altair::har_error_text(f.error())) + "). "; return v; }
    v.sigma_day = std::sqrt(f->variance);
    double intra = 0.0, total = 0.0;
    for (std::size_t i = rv.size() > 250 ? rv.size() - 250 : 0; i < rv.size(); ++i) {
        intra += rv[i].rv - rv[i].gap2;
        total += rv[i].rv;
    }
    v.intraday_share = total > 0.0 ? intra / total : 0.75;
    v.prev_close = rv.back().close;
    return v;
}

/// Where the engine's history comes from: --history, else the newest
/// snapshot before `today`, else the FYERS store. Never dataset/: with no
/// FYERS history the history-fed models get none and say why
/// (docs/DATA_POLICY.md: no fallback to another source).
struct HistorySource { fs::path dir; std::string what; bool fyers = false; };

[[nodiscard]] inline HistorySource find_history(const fs::path& root, const fs::path& asked, std::int64_t today) {
    std::error_code ec;
    if (!asked.empty()) return {asked, "--history " + asked.string(), altair::app::is_fyers_folder(asked) || fs::exists(asked / "_snapshot.json", ec)};
    std::string best;
    for (const auto& e : fs::directory_iterator(root / "data/store/snapshots", ec)) {
        const std::string n = e.path().filename().string();
        const std::int64_t d = n.size() == 10 ? lv::parse_day(n) : 0;
        if (d > 0 && d < today && fs::exists(e.path() / "_snapshot.json", ec) && n > best) best = n;
    }
    if (!best.empty()) return {root / "data/store/snapshots" / best, "snapshot " + best + " (FYERS)", true};
    if (fs::exists(root / "data/store/fyers/spot", ec)) return {root / "data/store/fyers", "data/store/fyers (FYERS)", true};
    return {root / "data/store/fyers", "no FYERS history (no snapshot, no data/store/fyers): run the nightly or ops/linux/fetch.py history", false};
}

/// NSE trading holidays from config/nse_holidays.csv (date,name).
[[nodiscard]] inline std::set<std::int64_t> read_holidays(const fs::path& path) {
    std::set<std::int64_t> out;
    std::ifstream in(path);
    for (std::string line; std::getline(in, line);)
        if (line.size() >= 10 && line[0] >= '0' && line[0] <= '9')
            if (const std::int64_t d = lv::parse_day(line.substr(0, 10)); d > 0) out.insert(d);
    return out;
}

} // namespace altair::app::vol_history
