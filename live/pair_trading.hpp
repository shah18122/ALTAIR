// live/pair_trading.hpp -- bank-stock pairs reversion, paper: one model per pair of
// ICICIBANK, KOTAKBANK, AXISBANK, SBIN, INDUSINDBK (10 pairs), traded in stock futures.
//
// WHERE IT COMES FROM. research/equity/PAIRS_RESULTS.md: rule P6 on 63 same-sector pairs failed
// its pre-registered bar (monthly t 1.3 dev, 0.85 in 2023), but the bank pairs were positive on
// every split (+61 bp a trade 2020+2022, +51 bp 2023, after 10 bp). That is exploratory, so this
// model is PAPER, a forward test with the rule unchanged: judge it on ~30 paper trades against
// /mnt/project-files/pair_trading/pair_trading_trade_log.csv before anyone switches it to LIVE.
//
// THE RULE (unchanged from research/equity/pairs.py):
//   s = log(close A / close B), one value per session (the stock's last trade at ~15:29).
//   z = (s_today - mean of the last 20) / their sd (sample).
//   Flat and |z| > 2 at a close: next morning at 09:20 sell the rich leg's future and buy the
//   cheap one's, rupee-matched by whole lots. In a pair: exit at 09:20 after a close with
//   |z| < 0.5, or after the 11th close since entry (10 sessions held). No re-entry the morning
//   of an exit. Skipped when either leg moved more than 20 % overnight in the last 19 closes
//   (a split or bonus in unadjusted prices).
//
// CLOSES. BankPairsCloses keeps every leg's session closes: FYERS daily candles from
// data/pairs/<sym>/1d (ops/linux/fetch.py universe --go) as the warm-up, overwritten by the
// stock's own last trade the engine sees from 15:25 on each day, saved to
// <live dir>/pair_trading/closes.csv so a restart keeps them. Every decision, with its z and why,
// goes to <live dir>/pair_trading/decisions.csv; an open pair's side and entry day to
// <live dir>/pair_trading/state_<A>_<B>.csv. On the futures' expiry day the engine's 15:15 roll
// closes the legs and the model reopens them in the next month (the research held through).
//
// SHADOW RULE N (research/pairs_stats/, pre-registered 2026-12-04): Engle-Granger gate (250 closes,
// MacKinnon 10 %), Kalman hedge ratio, Ornstein-Uhlenbeck fit (60 closes, half-life 1..20 d),
// z-score entry |z| > 2, exit |z| < 0.5 (hedge, mean, sd frozen at entry) or 11 closes. It FAILED
// its bar against the rule above (RESULTS.md), so it places no orders: each morning it writes
// what it would do as a "SHADOW ..." row (pair "A/B N") in decisions.csv, and its statistics go
// into the live rule's reason, so the forward test compares both.
#pragma once

#include <live/engine.hpp>
#include <strategies/cointegration.hpp>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace altair::live {

inline const std::vector<std::string> kBankPairStocks = {"ICICIBANK", "KOTAKBANK", "AXISBANK", "SBIN", "INDUSINDBK"};

struct BankPairRule {
    int lookback = 20;
    double entry_z = 2.0, exit_z = 0.5;
    int max_closes = 11;            ///< exit after the 11th close since entry (10 sessions held)
    double corp_move = 0.20;        ///< |overnight log move| treated as a corporate action
    int decide_minute = 9 * 60 + 20, last_decide_minute = 10 * 60;   ///< waits out a stale feed until 10:00
};

/// z of the last value against the last `n` values (sample sd); NaN when there are too few.
[[nodiscard]] inline double bank_pair_z(const std::vector<double>& s, int n = 20) {
    if (n < 2 || s.size() < static_cast<std::size_t>(n)) return std::numeric_limits<double>::quiet_NaN();
    double m = 0.0;
    for (std::size_t i = s.size() - n; i < s.size(); ++i) m += s[i];
    m /= n;
    double v = 0.0;
    for (std::size_t i = s.size() - n; i < s.size(); ++i) v += (s[i] - m) * (s[i] - m);
    const double sd = std::sqrt(v / (n - 1));
    return sd > 0.0 ? (s.back() - m) / sd : std::numeric_limits<double>::quiet_NaN();
}

/// What to do this morning, from the closes up to yesterday. Pure, so tests and the replay
/// check it against research/equity/pairs.py.
struct BankPairAction {
    enum Kind { None, Enter, Exit } kind = None;
    int side_a = 0;          ///< Enter: +1 buy A / sell B, -1 sell A / buy B
    double z = std::numeric_limits<double>::quiet_NaN();
    std::string why;
};

/// `ca`, `cb`: the two legs' closes, oldest first, same days, up to yesterday.
/// `in_pair`: holding the pair; `closes_since_entry`: closes from the entry day on.
/// `exited_today`: an exit was made this morning (no re-entry the same morning).
[[nodiscard]] inline BankPairAction bank_pair_decide(const std::vector<double>& ca, const std::vector<double>& cb,
                                                     bool in_pair, int closes_since_entry, const BankPairRule& r = {}) {
    BankPairAction a;
    std::vector<double> s;
    s.reserve(ca.size());
    for (std::size_t i = 0; i < ca.size() && i < cb.size(); ++i)
        s.push_back(ca[i] > 0.0 && cb[i] > 0.0 ? std::log(ca[i] / cb[i]) : std::numeric_limits<double>::quiet_NaN());
    a.z = bank_pair_z(s, r.lookback);
    char b[160];
    if (in_pair) {
        if (closes_since_entry >= r.max_closes) {
            a.kind = BankPairAction::Exit;
            std::snprintf(b, sizeof b, "held %d closes (max %d), z %+.2f", closes_since_entry, r.max_closes, a.z);
        } else if (std::isfinite(a.z) && std::fabs(a.z) < r.exit_z) {
            a.kind = BankPairAction::Exit;
            std::snprintf(b, sizeof b, "spread back: |z| %.2f < %.2f", std::fabs(a.z), r.exit_z);
        } else {
            std::snprintf(b, sizeof b, "holding: z %+.2f, %d of %d closes", a.z, closes_since_entry, r.max_closes);
        }
        a.why = b;
        return a;
    }
    if (!std::isfinite(a.z)) { a.why = "need " + std::to_string(r.lookback) + " closes of both legs"; return a; }
    // corporate action in the window: the 19 overnight moves inside the last 20 closes
    for (std::size_t i = s.size() - static_cast<std::size_t>(r.lookback) + 1; i < s.size(); ++i)
        for (const auto* c : {&ca, &cb})
            if (std::fabs(std::log((*c)[i] / (*c)[i - 1])) > r.corp_move) { a.why = "split/bonus in the window: skipped"; return a; }
    if (std::fabs(a.z) <= r.entry_z) {
        std::snprintf(b, sizeof b, "flat: |z| %.2f <= %.2f", std::fabs(a.z), r.entry_z);
        a.why = b;
        return a;
    }
    a.kind = BankPairAction::Enter;
    a.side_a = a.z > 0.0 ? -1 : 1;   // A rich against B: sell A, buy B
    std::snprintf(b, sizeof b, "z %+.2f beyond %.1f: %s", a.z, r.entry_z, a.side_a < 0 ? "A rich, sell A / buy B" : "A cheap, buy A / sell B");
    a.why = b;
    return a;
}

/// Rule N (research/pairs_stats/HYPOTHESES.md). Same numbers as pairs_stats.py.
struct PairStatsRule {
    std::size_t eg_window = 250, ou_window = 60, kalman_init = 60;
    double ve = 1e-3, delta = 1e-4, hl_min = 1.0, hl_max = 20.0;
    double entry_z = 2.0, exit_z = 0.5;
    int max_closes = 11;
};

/// Kalman filter on log A = alpha + beta log B: (alpha, beta) a random walk, started from OLS on
/// the first `kalman_init` closes with P = I. Returns the filtered state after the last close.
struct PairKalman { double alpha = std::numeric_limits<double>::quiet_NaN(), beta = alpha; };
[[nodiscard]] inline PairKalman pair_kalman(const std::vector<double>& y, const std::vector<double>& x, const PairStatsRule& r = {}) {
    PairKalman k;
    const std::size_t n = std::min(y.size(), x.size());
    if (n < r.kalman_init) return k;
    const auto o = altair::ols(y.data(), x.data(), r.kalman_init);
    if (!o) return k;
    double a = o->alpha, b = o->beta;
    double p00 = 1.0, p01 = 0.0, p11 = 1.0;
    const double w = r.delta / (1.0 - r.delta);
    for (std::size_t i = 0; i < n; ++i) {
        const double r00 = p00 + w, r01 = p01, r11 = p11 + w;
        const double xi = x[i];
        const double q = r00 + 2.0 * xi * r01 + xi * xi * r11 + r.ve;
        const double k0 = (r00 + xi * r01) / q, k1 = (r01 + xi * r11) / q;
        const double err = y[i] - (a + b * xi);
        a += k0 * err;
        b += k1 * err;
        // P = R - K F R, F = (1, x)
        const double fr0 = r00 + xi * r01, fr1 = r01 + xi * r11;
        p00 = r00 - k0 * fr0;
        p01 = r01 - k0 * fr1;
        p11 = r11 - k1 * fr1;
    }
    k.alpha = a;
    k.beta = b;
    return k;
}

struct BankPairStats {
    double eg_t = std::numeric_limits<double>::quiet_NaN(), eg_crit = eg_t, beta = eg_t, mu = eg_t, sigma = eg_t,
           half_life = eg_t, z = eg_t;
    bool eg_pass = false, ou_pass = false;
    [[nodiscard]] bool tradeable() const noexcept { return eg_pass && ou_pass && beta > 0.0 && std::isfinite(z); }
    [[nodiscard]] std::string text() const {
        char b[200];
        std::snprintf(b, sizeof b, "EG t %.2f vs %.2f %s; Kalman beta %.3f; OU half-life %s; zN %+.2f", eg_t, eg_crit,
                      eg_pass ? "cointegrated" : "not cointegrated", beta,
                      ou_pass ? (std::to_string(half_life).substr(0, 4) + "d").c_str() : "out of 1-20d", z);
        return b;
    }
};

/// Rule N's statistics on the closes up to yesterday (oldest first).
[[nodiscard]] inline BankPairStats pair_stats(const std::vector<double>& ca, const std::vector<double>& cb, const PairStatsRule& r = {}) {
    namespace cs = altair;
    BankPairStats st;
    const std::size_t n = std::min(ca.size(), cb.size());
    if (n < std::max(r.eg_window, r.kalman_init) + 1) return st;
    std::vector<double> y(n), x(n);
    for (std::size_t i = 0; i < n; ++i) {
        if (!(ca[i] > 0.0) || !(cb[i] > 0.0)) return st;
        y[i] = std::log(ca[i]);
        x[i] = std::log(cb[i]);
    }
    const std::size_t s0 = n - r.eg_window;
    if (const auto eg = cs::engle_granger(y.data() + s0, x.data() + s0, r.eg_window, 1)) {
        st.eg_t = eg->residual_test.t_stat;
        st.eg_crit = cs::eg_critical(r.eg_window, 10.0);
        st.eg_pass = st.eg_t < st.eg_crit;
    }
    st.beta = pair_kalman(y, x, r).beta;
    if (!(st.beta > 0.0)) return st;
    const std::size_t o0 = n - r.ou_window;
    std::vector<double> sp(r.ou_window);
    for (std::size_t k = 0; k < r.ou_window; ++k) sp[k] = y[o0 + k] - st.beta * x[o0 + k];
    // AR(1): s[k+1] = a + b s[k] + e
    if (const auto ar = cs::ols(sp.data() + 1, sp.data(), r.ou_window - 1); ar && ar->beta > 0.0 && ar->beta < 1.0) {
        const double hl = std::log(2.0) / -std::log(ar->beta);
        st.half_life = hl;
        if (hl >= r.hl_min && hl <= r.hl_max) {
            st.ou_pass = true;
            st.mu = ar->alpha / (1.0 - ar->beta);
            st.sigma = ar->residual_sd / std::sqrt(1.0 - ar->beta * ar->beta);
            st.z = (sp.back() - st.mu) / st.sigma;
        }
    }
    return st;
}

/// Rule N's frozen position: side on A and the hedge, mean and sd from the entry morning.
struct PairShadow {
    int side = 0;
    std::int64_t entry_day = -1;
    double beta = 0.0, mu = 0.0, sigma = 0.0;
};

/// Rule N's decision this morning (`since`: closes from the entry day on). Updates `sh`.
[[nodiscard]] inline BankPairAction pair_shadow_decide(const std::vector<double>& ca, const std::vector<double>& cb,
                                                       PairShadow& sh, int since, const BankPairStats& st,
                                                       const PairStatsRule& r = {}) {
    BankPairAction a;
    char b[200];
    if (sh.side != 0) {
        const std::size_t n = std::min(ca.size(), cb.size());
        a.z = n > 0 && sh.sigma > 0.0 ? (std::log(ca[n - 1]) - sh.beta * std::log(cb[n - 1]) - sh.mu) / sh.sigma
                                      : std::numeric_limits<double>::quiet_NaN();
        if (since >= r.max_closes) {
            a.kind = BankPairAction::Exit;
            std::snprintf(b, sizeof b, "held %d closes (max %d), frozen z %+.2f", since, r.max_closes, a.z);
        } else if (std::isfinite(a.z) && std::fabs(a.z) < r.exit_z) {
            a.kind = BankPairAction::Exit;
            std::snprintf(b, sizeof b, "spread back: frozen |z| %.2f < %.2f", std::fabs(a.z), r.exit_z);
        } else {
            std::snprintf(b, sizeof b, "holding: frozen z %+.2f, %d of %d closes", a.z, since, r.max_closes);
        }
        a.side_a = sh.side;
        a.why = b;
        if (a.kind == BankPairAction::Exit) sh = PairShadow{};
        return a;
    }
    a.z = st.z;
    if (!st.tradeable()) { a.why = "gate shut: " + st.text(); return a; }
    if (std::fabs(st.z) <= r.entry_z) { a.why = "flat: " + st.text(); return a; }
    a.kind = BankPairAction::Enter;
    a.side_a = st.z > 0.0 ? -1 : 1;
    std::snprintf(b, sizeof b, "%s; weights A %.2f / B %.2f -- ", a.side_a < 0 ? "A rich, sell A / buy B" : "A cheap, buy A / sell B",
                  1.0 / (1.0 + st.beta), st.beta / (1.0 + st.beta));
    a.why = b + st.text();
    sh.side = a.side_a;
    sh.beta = st.beta;
    sh.mu = st.mu;
    sh.sigma = st.sigma;
    return a;
}

/// Session closes of the pair legs: FYERS daily warm-up, then the engine's own last trades.
class BankPairsCloses final : public LiveModel {
public:
    using Series = std::map<std::int64_t, double>;   ///< day -> close

    BankPairsCloses(std::map<std::string, Series> warm, std::string dir) : c_(std::move(warm)), dir_(std::move(dir)) {
        load_own();
    }

    [[nodiscard]] std::string name() const override { return "Pair trading closes"; }
    [[nodiscard]] std::string family() const override { return "pairs"; }

    void on_minute(LiveEngine& e, int m) override {
        if (m < 15 * 60 + 25) return;
        bool any = false;
        for (const auto& sym : kBankPairStocks) {
            const LiveInstrument* eq = equity(e, sym);
            const double px = eq ? e.ltp(eq->token) : 0.0;
            if (px > 0.0) { c_[sym][e.today()] = px; own_[sym][e.today()] = px; any = true; }
        }
        if (any) save_own();
    }

    [[nodiscard]] LiveModelView view(const LiveEngine&) const override {
        LiveModelView v;
        v.name = name();
        v.family = family();
        v.state = "recording";
        std::string f;
        for (const auto& sym : kBankPairStocks) {
            const auto it = c_.find(sym);
            f += sym + " " + std::to_string(it == c_.end() ? 0 : it->second.size()) + "  ";
        }
        v.signal = f;
        v.reason = "Closes per stock (FYERS daily + own 15:25+ last trades). 20 are needed.";
        return v;
    }

    /// Both legs' closes on the days both have, before `before`, oldest first; and those days.
    void pair(const std::string& a, const std::string& b, std::int64_t before, std::vector<double>& ca,
              std::vector<double>& cb, std::vector<std::int64_t>& days) const {
        ca.clear(); cb.clear(); days.clear();
        const auto ia = c_.find(a), ib = c_.find(b);
        if (ia == c_.end() || ib == c_.end()) return;
        for (const auto& [d, pa] : ia->second) {
            if (d >= before) break;
            const auto j = ib->second.find(d);
            if (j == ib->second.end()) continue;
            ca.push_back(pa); cb.push_back(j->second); days.push_back(d);
        }
    }

    [[nodiscard]] static const LiveInstrument* equity(const LiveEngine& e, const std::string& sym) {
        for (const auto& in : e.universe())
            if (in.kind == LiveKind::Equity && in.symbol == sym && in.fyers.rfind("NSE:", 0) == 0) return &in;
        return nullptr;
    }

private:
    [[nodiscard]] std::filesystem::path own_path() const { return std::filesystem::path(dir_) / "closes.csv"; }
    void load_own() {
        if (dir_.empty()) return;
        std::ifstream in(own_path());
        std::string line;
        while (std::getline(in, line)) {
            const auto c1 = line.find(','), c2 = line.find(',', c1 + 1);
            if (c1 == std::string::npos || c2 == std::string::npos || line[0] < '0' || line[0] > '9') continue;
            const std::int64_t d = std::atoll(line.substr(0, c1).c_str());
            const std::string sym = line.substr(c1 + 1, c2 - c1 - 1);
            const double px = std::atof(line.c_str() + c2 + 1);
            if (d > 0 && px > 0.0) { c_[sym][d] = px; own_[sym][d] = px; }
        }
    }
    void save_own() const {
        if (dir_.empty()) return;
        std::error_code ec;
        std::filesystem::create_directories(dir_, ec);
        const auto tmp = own_path().string() + ".tmp";
        {
            std::ofstream o(tmp, std::ios::trunc);
            o << "day_index,symbol,close\n";
            for (const auto& [sym, ser] : own_)
                for (const auto& [d, px] : ser) o << d << ',' << sym << ',' << px << '\n';
        }
        std::filesystem::rename(tmp, own_path(), ec);
    }

    std::map<std::string, Series> c_, own_;
    std::string dir_;
};

/// One pair, traded in the two stocks' futures, carried overnight. Paper unless switched.
class LiveBankPairModel final : public LiveModel {
public:
    LiveBankPairModel(std::string a, std::string b, const BankPairsCloses* closes, std::string dir, BankPairRule r = {})
        : a_(std::move(a)), b_(std::move(b)), closes_(closes), dir_(std::move(dir)), r_(r) {
        load_state();
        load_shadow();
    }

    [[nodiscard]] std::string name() const override { return "Pair trading " + a_ + "/" + b_; }
    [[nodiscard]] std::string family() const override { return "pairs"; }
    [[nodiscard]] bool carry() const override { return true; }

    void on_minute(LiveEngine& e, int m) override {
        reopen_after_roll(e, m);
        if (decided_day_ == e.today() || m < r_.decide_minute || m > r_.last_decide_minute) return;
        if (e.stale() || e.paused()) { note_ = "waiting for a fresh feed to decide"; return; }
        decided_day_ = e.today();
        std::vector<double> ca, cb;
        std::vector<std::int64_t> days;
        closes_->pair(a_, b_, e.today(), ca, cb, days);
        const bool in = e.book().engaged(name());
        if (!in && side_ != 0) { side_ = 0; save_state(); }   // the legs were closed elsewhere (by hand)
        int since = 0;
        if (in) {
            // the entry day from the saved state: an expiry roll reopens the legs, so their own
            // timestamps would restart the 10-session count
            std::int64_t entry_day = side_ != 0 ? entry_day_ : e.today();
            if (side_ == 0)
                for (const auto& p : e.book().positions())
                    if (p.model == name()) entry_day = std::min(entry_day, live_day_of(live_ist_minute_index(p.decided_ns ? p.decided_ns : p.entry_ns)));
            for (const auto d : days) since += d >= entry_day ? 1 : 0;
        }
        auto act = bank_pair_decide(ca, cb, in, since, r_);
        const BankPairStats st = pair_stats(ca, cb);
        act.why += " | N: " + st.text();
        z_ = act.z;
        std::string what = "none";
        if (act.kind == BankPairAction::Exit) {
            e.book().close_if([this](const LivePosition& p) { return p.model == name(); }, e.clock_ns(), act.why);
            what = "EXIT";
            side_ = 0;
            save_state();
        } else if (act.kind == BankPairAction::Enter) {
            what = enter(e, act.side_a, name() + " " + act.why) ? "ENTRY" : "ENTRY refused";
            if (what == "ENTRY") { side_ = act.side_a; entry_day_ = e.today(); save_state(); }
        }
        note_ = act.why + (what == "ENTRY refused" ? " -- " + refused_ : "");
        e.note_decision(name(), what + ": " + note_);
        log(e, act, what);
        shadow(e, ca, cb, days, st);
    }

    [[nodiscard]] LiveModelView view(const LiveEngine& e) const override {
        LiveModelView v;
        v.name = name();
        v.family = family();
        v.state = e.book().flat(name()) ? "watching" : "in position";
        v.signal = std::isfinite(z_) ? "z " + live_fmt::num(z_) : "no z yet";
        v.reason = note_.empty() ? "Decides at 09:20 on yesterday's closes: in at |z| > 2, out at |z| < 0.5 or after 10 sessions. Paper forward test (research/equity/PAIRS_RESULTS.md)." : note_;
        return v;
    }

private:
    /// Rule N, no orders: what it would do, logged as a "SHADOW" row of pair "A/B N".
    void shadow(const LiveEngine& e, const std::vector<double>& ca, const std::vector<double>& cb,
                const std::vector<std::int64_t>& days, const BankPairStats& st) {
        int since = 0;
        if (sh_.side != 0)
            for (const auto d : days) since += d >= sh_.entry_day ? 1 : 0;
        const bool was_in = sh_.side != 0;
        const auto act = pair_shadow_decide(ca, cb, sh_, since, st);
        if (act.kind == BankPairAction::Enter) sh_.entry_day = e.today();
        const std::string what = act.kind == BankPairAction::Enter ? "SHADOW ENTRY"
                                 : act.kind == BankPairAction::Exit ? "SHADOW EXIT"
                                 : was_in ? "SHADOW hold" : "SHADOW none";
        if (act.kind != BankPairAction::None) save_shadow();
        if (dir_.empty()) return;
        std::ofstream o(std::filesystem::path(dir_) / "decisions.csv", std::ios::app);
        std::string why = act.why;
        for (auto& ch : why) if (ch == ',' || ch == '\n') ch = ';';
        o << day_text(e.today()) << ',' << a_ << '/' << b_ << " N," << live_fmt::num(act.z, 3) << ',' << what << ','
          << act.side_a << ',' << why << '\n';
    }
    [[nodiscard]] std::filesystem::path shadow_path() const {
        return std::filesystem::path(dir_) / ("shadow_" + a_ + "_" + b_ + ".csv");
    }
    void load_shadow() {
        if (dir_.empty()) return;
        std::ifstream in(shadow_path());
        PairShadow s;
        long long d = -1;
        char c1 = 0, c2 = 0, c3 = 0, c4 = 0;
        if (in >> d >> c1 >> s.side >> c2 >> s.beta >> c3 >> s.mu >> c4 >> s.sigma && c4 == ',' && (s.side == 1 || s.side == -1)
            && d > 0 && s.sigma > 0.0) {
            s.entry_day = d;
            sh_ = s;
        }
    }
    void save_shadow() const {
        if (dir_.empty()) return;
        std::error_code ec;
        std::filesystem::create_directories(dir_, ec);
        const auto tmp = shadow_path().string() + ".tmp";
        {
            std::ofstream o(tmp, std::ios::trunc);
            char b[160];
            std::snprintf(b, sizeof b, "%lld,%d,%.17g,%.17g,%.17g\n", static_cast<long long>(sh_.entry_day), sh_.side, sh_.beta, sh_.mu, sh_.sigma);
            o << b;
        }
        std::filesystem::rename(tmp, shadow_path(), ec);
    }

    /// The 15:15 expiry roll closes legs in a future that expires today; the pair is still open
    /// by the rule, so reopen both legs in the next month's futures (once filled flat, by 15:29).
    void reopen_after_roll(LiveEngine& e, int m) {
        if (side_ == 0 || reopened_day_ == e.today()) return;
        if (m < 15 * 60 + 15) {
            // the roll runs before the models at 15:15, so note beforehand that a leg expires today
            for (const auto& p : e.book().positions())
                if (p.model == name() && p.inst.expiry_day != 0 && p.inst.expiry_day <= e.today()) rolling_day_ = e.today();
            return;
        }
        if (rolling_day_ != e.today() || m > 15 * 60 + 29 || !e.book().flat(name())) return;
        reopened_day_ = e.today();
        const bool ok = enter(e, side_, name() + " reopened in the next futures after the expiry roll");
        const std::string what = ok ? "ROLL" : "ROLL refused";
        note_ = ok ? "rolled into the next month's futures" : "roll refused -- " + refused_;
        e.note_decision(name(), what + ": " + note_);
        BankPairAction a;
        a.side_a = side_;
        a.z = z_;
        a.why = "expiry roll";
        log(e, a, what);
        if (!ok) { side_ = 0; save_state(); }
    }

    [[nodiscard]] std::filesystem::path state_path() const {
        return std::filesystem::path(dir_) / ("state_" + a_ + "_" + b_ + ".csv");
    }
    void load_state() {
        if (dir_.empty()) return;
        std::ifstream in(state_path());
        long long d = -1;
        int sd = 0;
        char comma = 0;
        if (in >> d >> comma >> sd && comma == ',' && (sd == 1 || sd == -1) && d > 0) { entry_day_ = d; side_ = sd; }
    }
    void save_state() const {
        if (dir_.empty()) return;
        std::error_code ec;
        std::filesystem::create_directories(dir_, ec);
        const auto tmp = state_path().string() + ".tmp";
        { std::ofstream o(tmp, std::ios::trunc); o << entry_day_ << ',' << side_ << '\n'; }
        std::filesystem::rename(tmp, state_path(), ec);
    }

    bool enter(LiveEngine& e, int side_a, const std::string& why) {
        const LiveInstrument* fa = e.carry_future(a_);
        const LiveInstrument* fb = e.carry_future(b_);
        if (fa == nullptr || fb == nullptr) { refused_ = "no future of " + std::string(fa ? b_ : a_) + " in the feed"; return false; }
        const double pa = e.mid(fa->token), pb = e.mid(fb->token);
        if (!(pa > 0.0) || !(pb > 0.0)) { refused_ = "a future has no price"; return false; }
        // rupee-matched by whole lots: the bigger lot is one, the other the nearest whole number (>= 1)
        const double na = pa * static_cast<double>(fa->lot), nb = pb * static_cast<double>(fb->lot);
        std::int64_t la = 1, lb = 1;
        if (na >= nb) lb = std::max<std::int64_t>(1, std::llround(na / nb));
        else la = std::max<std::int64_t>(1, std::llround(nb / na));
        std::string w;
        if (!e.book().open(name(), *fa, side_a, la, e.clock_ns(), why, true, &w)
            || !e.book().open(name(), *fb, -side_a, lb, e.clock_ns(), why, true, &w)) {
            e.book().close_if([this](const LivePosition& p) { return p.model == name(); }, e.clock_ns(), "leg refused");
            refused_ = w.empty() ? "a leg was refused" : w;
            return false;
        }
        char b[160];
        std::snprintf(b, sizeof b, " (%lld lot(s) %s Rs %.0f vs %lld lot(s) %s Rs %.0f)", static_cast<long long>(la), a_.c_str(),
                      na * la, static_cast<long long>(lb), b_.c_str(), nb * lb);
        sizing_ = b;
        return true;
    }

    void log(const LiveEngine& e, const BankPairAction& act, const std::string& what) const {
        if (dir_.empty()) return;
        std::error_code ec;
        std::filesystem::create_directories(dir_, ec);
        const auto path = std::filesystem::path(dir_) / "decisions.csv";
        const bool fresh = !std::filesystem::exists(path);
        std::ofstream o(path, std::ios::app);
        if (fresh) o << "day,pair,z,action,side_a,reason\n";
        std::string why = act.why + (what == "ENTRY" || what == "ROLL" ? sizing_
                                     : what == "ENTRY refused" || what == "ROLL refused" ? " -- " + refused_ : "");
        for (auto& ch : why) if (ch == ',' || ch == '\n') ch = ';';
        o << day_text(e.today()) << ',' << a_ << '/' << b_ << ',' << live_fmt::num(act.z, 3) << ',' << what << ','
          << act.side_a << ',' << why << '\n';
    }

    std::string a_, b_;
    const BankPairsCloses* closes_;
    std::string dir_;
    BankPairRule r_;
    std::int64_t decided_day_ = -1, entry_day_ = -1, rolling_day_ = -1, reopened_day_ = -1;
    PairShadow sh_;  ///< rule N's paper-of-paper position (no orders)
    int side_ = 0;   ///< the open pair's side on A (saved: survives restarts and the expiry roll)
    double z_ = std::numeric_limits<double>::quiet_NaN();
    std::string note_, refused_, sizing_;
};

} // namespace altair::live
