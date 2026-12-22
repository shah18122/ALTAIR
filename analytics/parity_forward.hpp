// analytics/parity_forward.hpp -- the forward an expiry's options are priced on, from put-call parity.
//
// NIFTY and BANKNIFTY options are European and cash-settled on the index at their own expiry, so
// they are priced with Black-76 on the forward OF THAT EXPIRY (analytics/greeks.hpp). The market
// sets that forward through C - P: for every strike, F_K = K + (C - P) e^{rT}. ALTAIR used to take
// it from ONE strike (where C and P are closest). One stale or wide leg then moves every IV and
// delta of the expiry: on the recorded BANKNIFTY next-month chain the other strikes missed parity
// by a median Rs 129 (research/pricing/RESULTS.md, 2026-12-22).
//
// This takes the MEDIAN of F_K over the `n` strikes nearest the first guess, dropping any strike
// whose call or put spread is wider than `max_rel_spread` of its mid (when spreads are known). The
// median ignores one bad leg out of five; the spread filter keeps quotes nobody can trade out.
//
// Units are the caller's (paise in the decoder, rupees in the desktop): only differences of prices
// and strikes enter. `years` in years, `rate` continuously compounded, as analytics/greeks.hpp.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <span>
#include <vector>

namespace altair {

struct ForwardQuote {
    double strike = 0.0;
    double call = 0.0;        ///< call price (a mid when spreads are given)
    double put = 0.0;         ///< put price
    double call_spread = -1;  ///< ask - bid of the call; < 0 = unknown (no spread filter on this leg)
    double put_spread = -1;
};

struct ParityForward {
    double forward = std::numeric_limits<double>::quiet_NaN();
    int strikes_used = 0;
    /// Half the range of the F_K that entered the median: how much the strikes disagree.
    double spread = std::numeric_limits<double>::quiet_NaN();
    /// The strike where |C - P| is smallest: the first guess the nearest strikes are counted from.
    double anchor = std::numeric_limits<double>::quiet_NaN();
    [[nodiscard]] bool ok() const noexcept { return strikes_used > 0 && std::isfinite(forward) && forward > 0.0; }
};

namespace parity_detail {
[[nodiscard]] inline bool leg_ok(double px, double spread, double max_rel) noexcept {
    if (!(px > 0.0) || !std::isfinite(px)) return false;
    if (spread < 0.0 || !(max_rel > 0.0)) return true;          // spread unknown or filter off
    return spread <= max_rel * px;
}
} // namespace parity_detail

/// Median parity forward of one expiry. Quotes may come in any order; a strike with a missing or
/// non-positive leg is skipped. Returns !ok() when no strike has both legs.
[[nodiscard]] inline ParityForward parity_forward(std::span<const ForwardQuote> q, double years, double rate,
                                                  std::size_t n = 5, double max_rel_spread = 0.02) {
    ParityForward out;
    if (!(years > 0.0) || !std::isfinite(rate) || q.empty() || n == 0) return out;
    std::vector<const ForwardQuote*> both;
    both.reserve(q.size());
    for (const auto& x : q)
        if (x.strike > 0.0 && parity_detail::leg_ok(x.call, x.call_spread, max_rel_spread)
            && parity_detail::leg_ok(x.put, x.put_spread, max_rel_spread))
            both.push_back(&x);
    if (both.empty()) return out;
    const ForwardQuote* anchor = both.front();
    for (const auto* x : both)
        if (std::fabs(x->call - x->put) < std::fabs(anchor->call - anchor->put)) anchor = x;
    out.anchor = anchor->strike;
    std::sort(both.begin(), both.end(), [&](const ForwardQuote* a, const ForwardQuote* b) {
        const double da = std::fabs(a->strike - anchor->strike), db = std::fabs(b->strike - anchor->strike);
        return da != db ? da < db : a->strike < b->strike;
    });
    if (both.size() > n) both.resize(n);
    const double carry = std::exp(rate * years);
    std::vector<double> f;
    f.reserve(both.size());
    for (const auto* x : both) f.push_back(x->strike + (x->call - x->put) * carry);
    std::sort(f.begin(), f.end());
    const std::size_t m = f.size();
    out.forward = m % 2 == 1 ? f[m / 2] : 0.5 * (f[m / 2 - 1] + f[m / 2]);
    out.strikes_used = static_cast<int>(m);
    out.spread = 0.5 * (f.back() - f.front());
    return out;
}

/// The carry r - q the market implies between spot and this forward: ln(F / S) / T. Lets a caller
/// that loses its option quotes keep pricing on S e^{carry T} instead of assuming no dividend.
[[nodiscard]] inline double implied_carry(double forward, double spot, double years) noexcept {
    if (!(forward > 0.0) || !(spot > 0.0) || !(years > 0.0)) return std::numeric_limits<double>::quiet_NaN();
    return std::log(forward / spot) / years;
}

} // namespace altair
