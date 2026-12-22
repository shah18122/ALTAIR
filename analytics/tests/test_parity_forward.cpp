// Tests for analytics/parity_forward.hpp: the median parity forward recovers the forward a
// Black-76 chain was priced on, ignores one bad leg, honours the spread filter, and refuses an
// expiry with no strike quoted on both sides.

#include <analytics/greeks.hpp>
#include <analytics/parity_forward.hpp>

#include <cmath>
#include <cstdio>
#include <vector>

namespace {

using namespace altair;

int failures = 0;
void check(bool ok, const char* what) {
    if (!ok) { ++failures; std::printf("FAIL: %s\n", what); }
    else { std::printf("  ok  : %s\n", what); }
}

std::vector<ForwardQuote> chain(double F, double T, double r, double vol) {
    std::vector<ForwardQuote> q;
    for (double k = 25000; k <= 26000; k += 50) {
        const auto c = detail::black76_unchecked(OptionRight::Call, F, k, T, vol, r);
        const auto p = detail::black76_unchecked(OptionRight::Put, F, k, T, vol, r);
        q.push_back({k, c.price, p.price, 0.5, 0.5});
    }
    return q;
}

} // namespace

int main() {
    const double F = 25612.4, T = 6.0 / 365.0, r = 0.0557;
    auto q = chain(F, T, r, 0.13);
    const auto f = parity_forward(q, T, r);
    check(f.ok() && std::fabs(f.forward - F) < 1e-6, "recovers the Black-76 forward exactly");
    check(f.strikes_used == 5, "uses the 5 strikes nearest the first guess");
    check(f.anchor == 25600.0, "first guess = strike where |C - P| is smallest");

    // Black-Scholes on spot with dividend q prices the same chain: F = S e^{(r-q)T}.
    const double S = F / std::exp((r - 0.013) * T);
    check(std::fabs(implied_carry(f.forward, S, T) - (r - 0.013)) < 1e-9, "implied carry = r - q");

    // One stale put two strikes away: the old one-strike rule is fine here, the median too;
    // a stale put AT the anchor would move a one-strike forward by the whole error.
    auto bad = q;
    for (auto& x : bad) if (x.strike == 25600.0) x.put += 40.0;     // the put lags a 40-rupee fall
    const auto fb = parity_forward(bad, T, r);
    const double one_strike = 25600.0 + (bad[12].call - bad[12].put) * std::exp(r * T);
    check(std::fabs(one_strike - F) > 35.0, "one-strike forward is off by the stale leg");
    check(std::fabs(fb.forward - F) < 1e-6, "median ignores one stale leg out of five");
    check(fb.spread > 19.0, "the disagreement is reported");

    // Spread filter: a strike with a 10 % wide call is not used.
    auto wide = q;
    for (auto& x : wide) if (x.strike == 25600.0) { x.call_spread = 0.10 * x.call; x.call += 30.0; }
    const auto fw = parity_forward(wide, T, r);
    check(std::fabs(fw.forward - F) < 1e-6 && fw.anchor != 25600.0, "a wide leg is dropped, not used");
    const auto fnofilter = parity_forward(wide, T, r, 1, 0.0);
    check(fnofilter.ok(), "filter off: every quoted strike may be used");

    // No strike with both legs: refuse.
    std::vector<ForwardQuote> one_sided{{25600.0, 120.0, 0.0}, {25650.0, 0.0, 110.0}};
    check(!parity_forward(one_sided, T, r).ok(), "no strike quoted on both sides: no forward");
    check(!parity_forward(q, 0.0, r).ok(), "expired: no forward");
    check(std::isnan(implied_carry(F, 0.0, T)), "no spot: no carry");

    if (failures == 0) std::printf("all parity forward checks passed\n");
    return failures == 0 ? 0 : 1;
}
