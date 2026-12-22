// live/vol_surface_model.hpp -- the live vol surface of NIFTY and BANKNIFTY,
// read once a minute from the streamed FYERS chain: for every streamed expiry
// its ATM IV, 25/10-delta risk reversal and butterfly, skew and curvature, the
// model-free variance-swap rate, and the term slope; for the nearest expiry
// (the next one on expiry day) whether the smile is moving sticky-strike or
// sticky-delta, the RV forecast, and the strikes the IV/RV rule would sell
// (analytics/vol_surface.hpp). One CSV row per index per expiry per minute,
// data/live/vol_surface/surface.csv, for the Options > Volatility screen.
//
// It never trades. Other models read it: the OBI option sellers ask it
// whether a strike's bid IV pays the RV forecast (iv_check) before they sell.
//
// Every vol is on trading time (sessions / 252), the clock the RV forecast
// uses, so IV - RV and var swap - RV are like for like.

#pragma once

#include <analytics/parity_forward.hpp>
#include <analytics/vol_surface.hpp>
#include <live/engine.hpp>
#include <live/models.hpp>
#include <live/straddle.hpp>
#include <live/universe.hpp>

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace altair::live {

/// One index's surface at the last minute read.
struct LiveSurfaceState {
    double forward = 0.0;
    double rv_forecast = 0.0;              ///< trading-time annualised
    double years_trading = 0.0;            ///< nearest (sold) expiry
    std::int64_t expiry_day = 0;           ///< nearest (sold) expiry
    altair::vs::Smile smile;               ///< nearest (sold) expiry, trading-time vols
    altair::vs::SmileStats stats;
    altair::vs::StickyTracker sticky;
    double term_slope = altair::vs::kVsNaN;
    double put_pick = 0.0, call_pick = 0.0;
    std::string why;                       ///< when the read failed
    std::int64_t read_ns = 0;
};

class LiveVolSurfaceModel final : public LiveModel {
public:
    LiveVolSurfaceModel(std::vector<LiveVolInputs> vols, std::set<std::int64_t> holidays, std::filesystem::path csv, double pick_sd = 1.0)
        : vols_(std::move(vols)), holidays_(std::move(holidays)), csv_(std::move(csv)), pick_sd_(pick_sd) {}

    [[nodiscard]] std::string name() const override { return "Vol surface"; }
    [[nodiscard]] std::string family() const override { return "analytics"; }

    void on_new_day(LiveEngine&) override { state_.clear(); }

    void on_minute(LiveEngine& e, int m) override {
        if (m < kLiveOpenMinute || m > 15 * 60 + 30) return;
        const std::int64_t ns = e.clock_ns();
        for (const auto& v : vols_) read_index(e, v, ns, m);
    }

    /// Empty when `opt`'s bid IV (as of the last minute's smile) >= the RV forecast of its index;
    /// otherwise why not. For an option seller choosing a strike.
    [[nodiscard]] std::string iv_check(const LiveInstrument& opt) const {
        const auto it = state_.find(opt.underlying);
        if (it == state_.end() || it->second.smile.points.empty()) return "no vol surface for " + opt.underlying + " yet";
        const auto& s = it->second;
        if (opt.expiry_day != s.expiry_day) return "not the surface's expiry";
        for (const auto& p : s.smile.points) {
            if (p.strike != opt.strike) continue;
            const bool call = opt.kind == LiveKind::Call;
            if (p.call != call) return "in the money: its OTM twin is read instead";
            if (!std::isfinite(p.iv_bid)) return "no bid IV";
            if (p.iv_bid < s.rv_forecast)
                return "bid IV " + live_fmt::num(100 * p.iv_bid, 2) + " < RV forecast " + live_fmt::num(100 * s.rv_forecast, 2);
            return {};
        }
        return "strike not on the smile (no two-sided quote)";
    }
    /// Bid IV and RV forecast text for a strike that passed (for the trade's reason).
    [[nodiscard]] std::string iv_text(const LiveInstrument& opt) const {
        const auto it = state_.find(opt.underlying);
        if (it == state_.end()) return {};
        for (const auto& p : it->second.smile.points)
            if (p.strike == opt.strike)
                return "bid IV " + live_fmt::num(100 * p.iv_bid, 2) + " >= RV fc " + live_fmt::num(100 * it->second.rv_forecast, 2)
                     + " (25d RR " + live_fmt::num(100 * it->second.stats.rr25, 2) + ")";
        return {};
    }
    [[nodiscard]] const LiveSurfaceState* state(const std::string& under) const {
        const auto it = state_.find(under);
        return it == state_.end() ? nullptr : &it->second;
    }

    [[nodiscard]] LiveModelView view(const LiveEngine&) const override {
        LiveModelView v;
        v.name = name();
        v.family = family();
        v.state = "reading";
        v.reason = "Each minute: smile, skew, RR, fly, var swap, term, sticky strike/delta and IV/RV strikes. Never trades.";
        const auto pct = [](double x) { return std::isfinite(x) ? live_fmt::num(100 * x, 2) : std::string("—"); };
        for (const auto& [u, s] : state_) {
            if (!s.why.empty()) { v.fields.push_back({u, s.why}); continue; }
            v.fields.push_back({u, "ATM " + pct(s.stats.atm_iv) + " vs RV fc " + pct(s.rv_forecast) + ", RR25 " + pct(s.stats.rr25) + ", fly25 "
                                       + pct(s.stats.fly25) + ", var swap " + pct(s.stats.var_swap) + ", term " + pct(s.term_slope) + ", "
                                       + s.sticky.label() + "; IV/RV strikes "
                                       + (s.put_pick > 0.0 ? live_fmt::num(s.put_pick, 0) + "/" + live_fmt::num(s.call_pick, 0) : std::string("none"))});
        }
        if (!state_.empty()) v.signal = "surface read";
        return v;
    }

private:
    void read_index(LiveEngine& e, const LiveVolInputs& vol, std::int64_t ns, int m) {
        namespace d = live_straddle_detail;
        auto& st = state_[vol.under];
        st.why.clear();
        st.put_pick = st.call_pick = 0.0;
        const LiveInstrument* idx = e.index_of(vol.under);
        const double spot = idx ? e.mid(idx->token) : 0.0;
        if (!(spot > 0.0)) { st.why = "no index price"; return; }
        const std::int64_t today = e.today();
        // Every streamed expiry of the index, nearest first.
        std::map<std::int64_t, std::vector<altair::vs::VsQuote>> by_exp;
        std::map<std::int64_t, std::map<double, altair::vs::VsQuote>> tmp;
        for (const auto& i : e.universe()) {
            if (i.underlying != vol.under || (i.kind != LiveKind::Call && i.kind != LiveKind::Put) || i.expiry_day < today) continue;
            auto& x = tmp[i.expiry_day][i.strike];
            x.strike = i.strike;
            const LiveTop t = e.top(i.token);
            if (!e.book().fresh(t.quote_ns, ns)) continue;
            const double b = static_cast<double>(t.bid) / 100.0, a = static_cast<double>(t.ask) / 100.0;
            if (i.kind == LiveKind::Call) { x.call_bid = b; x.call_ask = a; } else { x.put_bid = b; x.put_ask = a; }
        }
        for (auto& [ex, mm] : tmp) for (auto& [k, q] : mm) by_exp[ex].push_back(q);
        if (by_exp.empty()) { st.why = "no option chain streamed"; return; }
        // The sold expiry: the nearest, or the next on its expiry day (S1's Roll rule).
        std::int64_t sold = by_exp.begin()->first;
        if (sold == today && by_exp.size() > 1) sold = std::next(by_exp.begin())->first;
        std::vector<altair::vs::TermPoint> term;
        const double rv = d::session_rv_forecast(e, idx->token, spot, vol, m);
        st.rv_forecast = vol.sigma_day > 0.0 ? rv : 0.0;
        for (const auto& [ex, q] : by_exp) {
            const double years = d::years_to(ns, ex);
            const double sessions = d::sessions_to(today, m, ex, holidays_);
            // Forward from put-call parity: the median over the five strikes nearest the money with both
            // mids (analytics/parity_forward.hpp); quotes wider than 2 % of the mid only if nothing else.
            std::vector<::altair::ForwardQuote> fq;
            for (const auto& x : q)
                if (x.call_bid > 0 && x.call_ask > x.call_bid && x.put_bid > 0 && x.put_ask > x.put_bid)
                    fq.push_back({x.strike, 0.5 * (x.call_bid + x.call_ask), 0.5 * (x.put_bid + x.put_ask),
                                  x.call_ask - x.call_bid, x.put_ask - x.put_bid});
            auto pf = ::altair::parity_forward(fq, years, d::kRate);
            if (!pf.ok()) pf = ::altair::parity_forward(fq, years, d::kRate, 5, 0.0);
            const double fwd = pf.ok() ? pf.forward : 0.0;
            if (!(fwd > 0.0)) continue;
            const double scale = std::sqrt(years * 252.0 / sessions);
            auto smile = altair::vs::build_smile(q, fwd, years, d::kRate, scale);
            const auto stats = altair::vs::smile_stats(smile, q);
            term.push_back({ex, years, stats.atm_iv, stats.var_swap});
            std::string put_iv, call_iv;
            if (ex == sold) {
                st.forward = fwd;
                st.expiry_day = ex;
                st.years_trading = sessions / 252.0;
                st.stats = stats;
                st.smile = std::move(smile);
                st.sticky.add(std::log(fwd), stats.atm_iv, stats.skew);
                st.read_ns = ns;
                if (st.rv_forecast > 0.0) {
                    const auto pick = altair::vs::ivrv_strikes(st.smile, st.rv_forecast, st.years_trading, pick_sd_);
                    if (pick.ok) {
                        st.put_pick = pick.put->strike; st.call_pick = pick.call->strike;
                        put_iv = live_fmt::num(pick.put->iv_bid, 4);
                        call_iv = live_fmt::num(pick.call->iv_bid, 4);
                    }
                }
            }
            rows_.push_back(row(ns, vol.under, ex, sessions, fwd, stats, ex == sold, st, put_iv, call_iv));
        }
        if (term.empty()) { st.why = "no expiry with a two-sided ATM pair"; return; }
        st.term_slope = altair::vs::term_slope(term);
        flush(st.term_slope);   // the term slope goes on every row of this index and minute
    }

    [[nodiscard]] std::string row(std::int64_t ns, const std::string& under, std::int64_t ex, double sessions, double fwd,
                                  const altair::vs::SmileStats& s, bool sold, const LiveSurfaceState& st, const std::string& put_iv,
                                  const std::string& call_iv) const {
        const auto f = [](double x, int dp = 4) { return std::isfinite(x) ? live_fmt::num(x, dp) : std::string(); };
        const auto mi = live_ist_minute_index(ns);
        return day_text(live_day_of(mi)) + " " + live_fmt::hhmm(live_minute_of_day(mi)) + "," + under + "," + day_text(ex)
             + "," + f(sessions, 2) + "," + f(fwd, 1) + "," + std::to_string(s.n) + "," + f(s.atm_iv) + "," + f(s.rr25) + "," + f(s.fly25)
             + "," + f(s.rr10) + "," + f(s.fly10) + "," + f(s.skew) + "," + f(s.curvature) + "," + f(s.var_swap) + ","
             + (sold ? f(st.rv_forecast) : std::string()) + "," + (sold ? f(s.var_swap - st.rv_forecast) : std::string()) + ",{TERM},"
             + (sold ? f(st.sticky.ratio(), 2) + "," + st.sticky.label() : std::string(",")) + ","
             + (sold && st.put_pick > 0.0 ? f(st.put_pick, 0) + "," + put_iv + "," + f(st.call_pick, 0) + "," + call_iv : std::string(",,,"));
    }

    void flush(double term_slope) {
        if (rows_.empty()) return;
        if (csv_.empty()) { rows_.clear(); return; }   // tests: no file
        std::error_code ec;
        std::filesystem::create_directories(csv_.parent_path(), ec);
        const bool fresh = !std::filesystem::exists(csv_, ec);
        std::ofstream out(csv_, std::ios::app);
        if (!out) { rows_.clear(); return; }
        if (fresh)
            out << "time,under,expiry_day,sessions,forward,strikes,atm_iv,rr25,fly25,rr10,fly10,skew,curvature,var_swap,rv_fc,vrp,term_slope,"
                   "sticky_ratio,sticky,put_strike,put_iv_bid,call_strike,call_iv_bid\n";
        const std::string term = std::isfinite(term_slope) ? live_fmt::num(term_slope, 4) : std::string();
        for (auto& r : rows_) {
            const auto p = r.find("{TERM}");
            if (p != std::string::npos) r.replace(p, 6, term);
            out << r << '\n';
        }
        rows_.clear();
    }

    std::vector<LiveVolInputs> vols_;
    std::set<std::int64_t> holidays_;
    std::filesystem::path csv_;
    double pick_sd_ = 1.0;
    std::map<std::string, LiveSurfaceState> state_;
    std::vector<std::string> rows_;
};

} // namespace altair::live
