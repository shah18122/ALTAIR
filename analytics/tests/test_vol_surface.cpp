// Tests for analytics/vol_surface.hpp -- smile, RR/fly, skew, variance swap,
// term slope, sticky strike/delta, and the IV/RV strike pick.

#include <analytics/vol_surface.hpp>

#include <cmath>
#include <cstdio>
#include <vector>

namespace {

using namespace altair::vs;

int failures = 0;
void check(bool ok, const char* what) {
    if (!ok) { ++failures; std::printf("FAIL: %s\n", what); }
    else { std::printf("  ok  : %s\n", what); }
}
bool near(double a, double b, double tol) { return std::fabs(a - b) <= tol; }

constexpr double kF = 24000.0, kT = 7.0 / 365.0, kR = 0.0;

// A chain priced on vol(k) = a + b k + c k^2, half-rupee spread around the price.
std::vector<VsQuote> chain(double F, double a, double b, double c, double step = 50.0, int each = 40) {
    std::vector<VsQuote> q;
    const double k0 = std::round(F / step) * step;
    for (int i = -each; i <= each; ++i) {
        const double K = k0 + i * step;
        const double k = std::log(K / F);
        const double v = a + b * k + c * k * k;
        const double cp = detail::b76(true, F, K, kT, v, kR), pp = detail::b76(false, F, K, kT, v, kR);
        VsQuote x{K, 0, 0, 0, 0};
        if (cp > 0.6) { x.call_bid = cp - 0.25; x.call_ask = cp + 0.25; }
        if (pp > 0.6) { x.put_bid = pp - 0.25; x.put_ask = pp + 0.25; }
        q.push_back(x);
    }
    return q;
}

void test_flat() {
    const auto q = chain(kF, 0.15, 0.0, 0.0);
    const Smile s = build_smile(q, kF, kT, kR);
    const SmileStats st = smile_stats(s, q);
    check(st.n > 20, "flat: smile has points");
    check(near(st.atm_iv, 0.15, 0.002), "flat: ATM IV 15");
    check(near(st.rr25, 0.0, 0.002), "flat: 25d RR ~0");
    check(near(st.fly25, 0.0, 0.002), "flat: 25d fly ~0");
    check(near(st.skew, 0.0, 0.02), "flat: skew ~0");
    check(near(st.var_swap, 0.15, 0.005), "flat: var swap vol ~15");
}

void test_skewed() {
    // Put skew and a smile: puts richer, both wings up.
    const auto q = chain(kF, 0.15, -0.8, 6.0);
    const Smile s = build_smile(q, kF, kT, kR);
    const SmileStats st = smile_stats(s, q);
    check(st.rr25 < -0.005, "skewed: 25d RR negative (puts rich)");
    check(st.fly25 > 0.0, "skewed: 25d fly positive (smile)");
    check(near(st.skew, -0.8, 0.1), "skewed: skew fit ~ -0.8");
    check(st.curvature > 2.0, "skewed: curvature positive");
    check(st.var_swap > st.atm_iv, "skewed: var swap above ATM (wings priced in)");
    // Trading-time scale multiplies every vol.
    const Smile s2 = build_smile(q, kF, kT, kR, 1.2);
    check(near(smile_stats(s2, q).atm_iv, 1.2 * st.atm_iv, 1e-6), "scale restates vols");
}

void test_term_and_sticky() {
    std::vector<TermPoint> t{{1, 7.0 / 365, 0.14, 0.15}, {2, 35.0 / 365, 0.16, 0.17}};
    check(near(term_slope(t), 0.02, 1e-12), "term slope far - near");
    StickyTracker strike, delta;
    const double skew = -0.8;
    for (int i = 0; i < 20; ++i) {
        const double lf = std::log(kF) + 0.001 * ((i % 3) - 1) * (i + 1);
        strike.add(lf, 0.15 + skew * (lf - std::log(kF)), skew);
        delta.add(lf, 0.15, skew);
    }
    check(strike.label() == "sticky strike" && near(strike.ratio(), 1.0, 1e-6), "sticky strike detected");
    check(delta.label() == "sticky delta" && near(delta.ratio(), 0.0, 1e-6), "sticky delta detected");
}

void test_pick() {
    const auto q = chain(kF, 0.15, -0.8, 6.0);
    const Smile s = build_smile(q, kF, kT, kR);
    const double ty = 5.0 / 252.0;
    // RV forecast 11: every wing pays more than that.
    const StrikePick p = ivrv_strikes(s, 0.11, ty, 1.0);
    check(p.ok, "pick: both legs found when IV > RV");
    if (p.ok) {
        check(p.put->strike < kF && p.call->strike > kF, "pick: put below, call above");
        check(p.put->iv_bid >= 0.11 && p.call->iv_bid >= 0.11, "pick: each leg bid IV >= RV");
        const double sd = 0.11 * std::sqrt(ty);
        check(near(p.call->strike, kF * std::exp(sd), 50.0) && near(p.put->strike, kF * std::exp(-sd), 50.0),
              "pick: strikes at 1 forecast sd");
    }
    // RV forecast 30: nothing pays, no sale.
    const StrikePick n = ivrv_strikes(s, 0.30, ty, 1.0);
    check(!n.ok && !n.why.empty(), "pick: no sale when RV > IV");
}

} // namespace

int main() {
    test_flat();
    test_skewed();
    test_term_and_sticky();
    test_pick();
    std::printf("%s (%d failures)\n", failures == 0 ? "PASS" : "FAIL", failures);
    return failures == 0 ? 0 : 1;
}
