// analytics/vol_surface.hpp -- the vol-surface toolkit for an option SELLER:
// the smile of one expiry, its skew, risk reversal and butterfly, the
// model-free variance-swap rate, the term structure across expiries,
// whether the smile moves sticky-strike or sticky-delta, and the strike
// picker that sells only where implied vol pays for the realised vol we
// forecast (Smit, 2026-12-04: "use IV and RV for strike selection always,
// we are always option sellers").
//
// Everything here is plain arithmetic on one chain snapshot (plus, for the
// sticky test, a run of snapshots). Nothing is fitted to past P&L, so nothing
// here can be overfitted to a backtest.
//
// UNITS. Prices in rupees, strikes and forwards in index points, `years` in
// CALENDAR years to the 15:30 expiry (what the option is priced on). Every vol
// that comes out is multiplied by `scale` first: pass
// sqrt(years * 252 / sessions) to restate it on trading time, the clock the
// realised-vol forecast uses (live/straddle.hpp), or 1 to keep calendar time.
// Deltas need no scale: they depend on total variance only.
//
// DEFINITIONS (all on the OTM side: puts below the forward, calls at/above):
//   ATM IV        the smile interpolated at k = ln(K/F) = 0
//   25d RR        IV(25-delta call) - IV(25-delta put); negative = puts richer
//   25d FLY       (IV(25d call) + IV(25d put)) / 2 - ATM IV; the smile's wings
//   skew          dIV/dk, least squares on |k| <= 0.10 (vol per unit log-moneyness)
//   curvature     the quadratic term of the same fit
//   var swap      CBOE/NSE VIX replication on OTM mids: the fair variance rate,
//                 reported as a vol; minus the RV forecast it is the variance
//                 risk premium a seller collects
//   term          ATM IV and var-swap vol per expiry; slope = far - near
//   sticky        on each new snapshot, the change in ATM IV against the change
//                 in ln F. Sticky strike (the smile fixed in strike) predicts
//                 dATM = skew * dlnF; sticky delta (fixed in moneyness)
//                 predicts dATM = 0. ratio = beta / skew: ~1 strike, ~0 delta.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <string>
#include <vector>

namespace altair::vs {

inline constexpr double kVsNaN = std::numeric_limits<double>::quiet_NaN();

namespace detail {

[[nodiscard]] inline double ncdf(double x) noexcept { return 0.5 * std::erfc(-x / std::sqrt(2.0)); }

/// Black-76 price of one option, discounted at `rate`.
[[nodiscard]] inline double b76(bool call, double F, double K, double T, double s, double rate) noexcept {
    const double df = std::exp(-rate * T);
    const double sd = s * std::sqrt(T);
    if (!(sd > 0.0)) return df * std::max(call ? F - K : K - F, 0.0);
    const double d1 = (std::log(F / K) + 0.5 * sd * sd) / sd, d2 = d1 - sd;
    return call ? df * (F * ncdf(d1) - K * ncdf(d2)) : df * (K * ncdf(-d2) - F * ncdf(-d1));
}

/// The Black-76 vol that prices one option at `price`; NaN when none does.
/// Bisection: the price rises with vol, so it cannot miss.
[[nodiscard]] inline double iv(bool call, double price, double F, double K, double T, double rate) noexcept {
    if (!(price > 0.0) || !(F > 0.0) || !(K > 0.0) || !(T > 0.0)) return kVsNaN;
    double lo = 1e-4, hi = 5.0;
    if (b76(call, F, K, T, lo, rate) > price || b76(call, F, K, T, hi, rate) < price) return kVsNaN;
    for (int i = 0; i < 80; ++i) {
        const double mid = 0.5 * (lo + hi);
        (b76(call, F, K, T, mid, rate) < price ? lo : hi) = mid;
    }
    return 0.5 * (lo + hi);
}

/// Undiscounted Black-76 |delta| from total variance.
[[nodiscard]] inline double delta_abs(bool call, double F, double K, double total_sd) noexcept {
    if (!(total_sd > 0.0)) return kVsNaN;
    const double d1 = (std::log(F / K) + 0.5 * total_sd * total_sd) / total_sd;
    return call ? ncdf(d1) : ncdf(-d1);
}

} // namespace detail

/// One listed strike of one expiry; a side with no quote has 0 bid and ask.
struct VsQuote {
    double strike = 0.0;
    double call_bid = 0.0, call_ask = 0.0;
    double put_bid = 0.0, put_ask = 0.0;
};

/// One strike on the OTM side of the smile.
struct VsPoint {
    double strike = 0.0;
    double k = 0.0;            ///< ln(K/F)
    bool call = false;         ///< the OTM side read: call at/above F, put below
    double bid = 0.0, ask = 0.0;
    double iv_mid = kVsNaN;      ///< scaled
    double iv_bid = kVsNaN;      ///< scaled: what a seller is paid
    double delta = kVsNaN;       ///< |delta| at the mid vol
};

struct Smile {
    double forward = 0.0;
    double years = 0.0;        ///< calendar
    double scale = 1.0;
    double rate = 0.0;
    std::vector<VsPoint> points;   ///< by strike
};

/// The OTM smile of one expiry. A side is read only with a two-sided quote
/// whose spread is at most `max_spread` of its mid (or 1 rupee, if more).
[[nodiscard]] inline Smile build_smile(const std::vector<VsQuote>& q, double F, double years, double rate, double scale = 1.0,
                                       double max_spread = 0.10) {
    Smile s;
    s.forward = F; s.years = years; s.scale = scale; s.rate = rate;
    if (!(F > 0.0) || !(years > 0.0)) return s;
    for (const auto& x : q) {
        if (!(x.strike > 0.0)) continue;
        VsPoint p;
        p.strike = x.strike;
        p.k = std::log(x.strike / F);
        p.call = x.strike >= F;
        p.bid = p.call ? x.call_bid : x.put_bid;
        p.ask = p.call ? x.call_ask : x.put_ask;
        if (!(p.bid > 0.0) || !(p.ask > p.bid) || p.ask - p.bid > std::max(1.0, max_spread * 0.5 * (p.ask + p.bid))) continue;
        const double ivm = detail::iv(p.call, 0.5 * (p.bid + p.ask), F, x.strike, years, rate);
        if (!std::isfinite(ivm)) continue;
        const double ivb = detail::iv(p.call, p.bid, F, x.strike, years, rate);
        p.iv_mid = ivm * scale;
        p.iv_bid = std::isfinite(ivb) ? ivb * scale : kVsNaN;
        p.delta = detail::delta_abs(p.call, F, x.strike, ivm * std::sqrt(years));
        s.points.push_back(p);
    }
    std::sort(s.points.begin(), s.points.end(), [](const VsPoint& a, const VsPoint& b) { return a.strike < b.strike; });
    return s;
}

/// The smile's mid IV at log-moneyness `k`, linear between strikes; NaN outside.
[[nodiscard]] inline double iv_at_k(const Smile& s, double k) noexcept {
    const auto& p = s.points;
    for (std::size_t i = 1; i < p.size(); ++i)
        if (p[i - 1].k <= k && k <= p[i].k) {
            const double w = p[i].k > p[i - 1].k ? (k - p[i - 1].k) / (p[i].k - p[i - 1].k) : 0.0;
            return p[i - 1].iv_mid + w * (p[i].iv_mid - p[i - 1].iv_mid);
        }
    return kVsNaN;
}

/// The mid IV of the OTM `call`/put side at |delta| `d`, linear in delta; NaN
/// when the side does not span it.
[[nodiscard]] inline double iv_at_delta(const Smile& s, bool call, double d) noexcept {
    std::vector<std::pair<double, double>> v;   // (delta, iv)
    for (const auto& p : s.points) if (p.call == call && std::isfinite(p.delta)) v.emplace_back(p.delta, p.iv_mid);
    std::sort(v.begin(), v.end());
    for (std::size_t i = 1; i < v.size(); ++i)
        if (v[i - 1].first <= d && d <= v[i].first) {
            const double w = v[i].first > v[i - 1].first ? (d - v[i - 1].first) / (v[i].first - v[i - 1].first) : 0.0;
            return v[i - 1].second + w * (v[i].second - v[i - 1].second);
        }
    return kVsNaN;
}

/// The model-free variance rate of one expiry (NSE/CBOE VIX strip: OTM mids
/// weighted dK/K^2, the average of call and put at K0, the first strike at or
/// below F), as a vol, times `scale`. Uses every strike with a two-sided quote
/// on its OTM side; NaN with fewer than 3.
[[nodiscard]] inline double var_swap_vol(const std::vector<VsQuote>& q0, double F, double years, double rate, double scale = 1.0) {
    if (!(F > 0.0) || !(years > 0.0)) return kVsNaN;
    std::vector<VsQuote> q = q0;
    std::sort(q.begin(), q.end(), [](const VsQuote& a, const VsQuote& b) { return a.strike < b.strike; });
    double k0 = 0.0;
    for (const auto& x : q) if (x.strike <= F) k0 = x.strike;
    if (!(k0 > 0.0)) return kVsNaN;
    const auto mid = [](double b, double a) { return b > 0.0 && a > b ? 0.5 * (a + b) : 0.0; };
    std::vector<std::pair<double, double>> strip;   // (K, Q)
    for (const auto& x : q) {
        const double c = mid(x.call_bid, x.call_ask), p = mid(x.put_bid, x.put_ask);
        double v = 0.0;
        if (x.strike < k0) v = p;
        else if (x.strike > k0) v = c;
        else v = c > 0.0 && p > 0.0 ? 0.5 * (c + p) : 0.0;
        if (v > 0.0) strip.emplace_back(x.strike, v);
    }
    if (strip.size() < 3) return kVsNaN;
    double sum = 0.0;
    for (std::size_t i = 0; i < strip.size(); ++i) {
        const double dk = i == 0 ? strip[1].first - strip[0].first
                        : i + 1 == strip.size() ? strip[i].first - strip[i - 1].first
                                                : 0.5 * (strip[i + 1].first - strip[i - 1].first);
        sum += dk / (strip[i].first * strip[i].first) * strip[i].second;
    }
    const double var = 2.0 * std::exp(rate * years) / years * sum - (F / k0 - 1.0) * (F / k0 - 1.0) / years;
    return var > 0.0 ? std::sqrt(var) * scale : kVsNaN;
}

struct SmileStats {
    int n = 0;
    double atm_iv = kVsNaN;
    double iv25c = kVsNaN, iv25p = kVsNaN, rr25 = kVsNaN, fly25 = kVsNaN;
    double iv10c = kVsNaN, iv10p = kVsNaN, rr10 = kVsNaN, fly10 = kVsNaN;
    double skew = kVsNaN;        ///< dIV/dk near the money
    double curvature = kVsNaN;   ///< d2IV/dk2 / 2 near the money
    double var_swap = kVsNaN;    ///< vol
};

/// Skew and curvature: least squares IV = a + b k + c k^2 over |k| <= `band`.
inline void fit_skew(const Smile& s, double band, double& b_out, double& c_out) {
    double S[5] = {0, 0, 0, 0, 0}, T[3] = {0, 0, 0};   // sums of k^0..k^4, iv*k^0..2
    int n = 0;
    for (const auto& p : s.points) {
        if (std::fabs(p.k) > band || !std::isfinite(p.iv_mid)) continue;
        double kp = 1.0;
        for (int j = 0; j < 5; ++j) { S[j] += kp; if (j < 3) T[j] += p.iv_mid * kp; kp *= p.k; }
        ++n;
    }
    b_out = c_out = kVsNaN;
    if (n < 3) return;
    // Solve the 3x3 normal equations by Cramer's rule.
    const double m[3][3] = {{S[0], S[1], S[2]}, {S[1], S[2], S[3]}, {S[2], S[3], S[4]}};
    const auto det3 = [](const double a[3][3]) {
        return a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
             + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]);
    };
    const double d = det3(m);
    if (!(std::fabs(d) > 1e-18)) return;
    double mb[3][3], mc[3][3];
    for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) { mb[i][j] = m[i][j]; mc[i][j] = m[i][j]; }
    for (int i = 0; i < 3; ++i) { mb[i][1] = T[i]; mc[i][2] = T[i]; }
    b_out = det3(mb) / d;
    c_out = det3(mc) / d;
}

[[nodiscard]] inline SmileStats smile_stats(const Smile& s, const std::vector<VsQuote>& q) {
    SmileStats r;
    r.n = static_cast<int>(s.points.size());
    if (r.n == 0) return r;
    r.atm_iv = iv_at_k(s, 0.0);
    r.iv25c = iv_at_delta(s, true, 0.25);
    r.iv25p = iv_at_delta(s, false, 0.25);
    r.iv10c = iv_at_delta(s, true, 0.10);
    r.iv10p = iv_at_delta(s, false, 0.10);
    r.rr25 = r.iv25c - r.iv25p;
    r.fly25 = 0.5 * (r.iv25c + r.iv25p) - r.atm_iv;
    r.rr10 = r.iv10c - r.iv10p;
    r.fly10 = 0.5 * (r.iv10c + r.iv10p) - r.atm_iv;
    fit_skew(s, 0.10, r.skew, r.curvature);
    r.var_swap = var_swap_vol(q, s.forward, s.years, s.rate, s.scale);
    return r;
}

/// One expiry on the term structure.
struct TermPoint {
    std::int64_t expiry_day = 0;
    double years = 0.0;     ///< calendar
    double atm_iv = kVsNaN;
    double var_swap = kVsNaN;
};

/// Far minus near ATM IV (vol points as a fraction); NaN with fewer than two.
/// Positive is contango (the usual calm state), negative is backwardation
/// (near-term fear: a seller of the near expiry is paid for an event).
[[nodiscard]] inline double term_slope(const std::vector<TermPoint>& t) noexcept {
    const TermPoint* lo = nullptr;
    const TermPoint* hi = nullptr;
    for (const auto& p : t) {
        if (!std::isfinite(p.atm_iv)) continue;
        if (lo == nullptr || p.years < lo->years) lo = &p;
        if (hi == nullptr || p.years > hi->years) hi = &p;
    }
    return lo != nullptr && hi != nullptr && hi != lo ? hi->atm_iv - lo->atm_iv : kVsNaN;
}

/// Sticky strike or sticky delta, from snapshots of (ln F, ATM IV, skew).
class StickyTracker {
public:
    void add(double ln_f, double atm_iv, double skew) {
        if (!std::isfinite(ln_f) || !std::isfinite(atm_iv)) return;
        if (has_) {
            const double dx = ln_f - lf_, dy = atm_iv - atm_;
            if (std::fabs(dx) > 1e-6) { sxx_ += dx * dx; sxy_ += dx * dy; ++n_; }
        }
        if (std::isfinite(skew)) { skew_sum_ += skew; ++skew_n_; }
        lf_ = ln_f; atm_ = atm_iv; has_ = true;
    }
    void reset() { *this = StickyTracker{}; }
    [[nodiscard]] int n() const noexcept { return n_; }
    /// dATM / dlnF over the snapshots.
    [[nodiscard]] double beta() const noexcept { return n_ >= 5 && sxx_ > 0.0 ? sxy_ / sxx_ : kVsNaN; }
    [[nodiscard]] double skew() const noexcept { return skew_n_ > 0 ? skew_sum_ / skew_n_ : kVsNaN; }
    /// beta / skew: ~1 sticky strike, ~0 sticky delta.
    /// Below this |skew| the smile is flat and the two rules predict the same move: no test.
    static constexpr double kFlatSkew = 0.05;
    [[nodiscard]] double ratio() const noexcept {
        const double b = beta(), k = skew();
        return std::isfinite(b) && std::isfinite(k) && std::fabs(k) >= kFlatSkew ? b / k : kVsNaN;
    }
    [[nodiscard]] std::string label() const {
        const double r = ratio();
        if (!std::isfinite(beta())) return "too few moves";
        if (!std::isfinite(r)) return "flat smile";
        return r >= 0.5 ? "sticky strike" : "sticky delta";
    }

private:
    bool has_ = false;
    double lf_ = 0.0, atm_ = 0.0, sxx_ = 0.0, sxy_ = 0.0, skew_sum_ = 0.0;
    int n_ = 0, skew_n_ = 0;
};

/// The IV/RV strike pick for a short strangle.
struct StrikePick {
    bool ok = false;
    std::string why;
    double put_target = kVsNaN, call_target = kVsNaN;   ///< F * exp(-/+ z * RV * sqrt(T_trading))
    const VsPoint* put = nullptr;
    const VsPoint* call = nullptr;
};

/// THE RULE (pre-registered 2026-12-04, not tuned on any P&L):
///   * the realised-vol forecast sets the DISTANCE: target strikes
///     F * exp(-/+ z * rv_fc * sqrt(T)), T on trading time (sessions / 252),
///     i.e. z forecast standard deviations of the move to expiry;
///   * the implied vol checks the PAY: a leg is sold only where its own bid
///     IV >= rv_fc (the premium pays for the vol we expect to realise);
///   * on each side, the OTM strike nearest its target that passes, within
///     half a forecast sd of the target; both legs or none.
[[nodiscard]] inline StrikePick ivrv_strikes(const Smile& s, double rv_fc, double trading_years, double z = 1.0) {
    StrikePick r;
    if (!(rv_fc > 0.0) || !(trading_years > 0.0) || !(s.forward > 0.0)) { r.why = "no RV forecast or forward"; return r; }
    const double sd = rv_fc * std::sqrt(trading_years);
    r.put_target = s.forward * std::exp(-z * sd);
    r.call_target = s.forward * std::exp(z * sd);
    const auto pick = [&](bool call, double target) -> const VsPoint* {
        const VsPoint* best = nullptr;
        for (const auto& p : s.points) {
            if (p.call != call || !std::isfinite(p.iv_bid) || p.iv_bid < rv_fc) continue;
            if (std::fabs(std::log(p.strike / target)) > 0.5 * sd) continue;
            if (best == nullptr || std::fabs(p.strike - target) < std::fabs(best->strike - target)) best = &p;
        }
        return best;
    };
    r.put = pick(false, r.put_target);
    r.call = pick(true, r.call_target);
    if (r.put == nullptr || r.call == nullptr) {
        r.why = std::string("no ") + (r.put == nullptr ? "put" : "call") + " near its RV target pays bid IV >= RV forecast";
        r.put = r.call = nullptr;
        return r;
    }
    r.ok = true;
    return r;
}

} // namespace altair::vs
