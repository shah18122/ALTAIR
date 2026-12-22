// live/straddle.hpp -- the tick-by-tick straddle seller: sells the at-the-money
// straddle of the nearest expiry when its implied vol, on the bid, is at least
// the forecast of the vol the index will realise.
//
// WHAT IT READS, ON EVERY QUOTE OF ITS INDEX OR ITS CHAIN (09:15 to 15:10):
//   * IMPLIED VOL: the forward from put-call parity (F = K + (C - P) e^{rT}, mids; the median over
//     the five quoted strikes nearest the money), the strike nearest that forward, and the
//     straddle's Black-76 vol twice -- at the mid (the reading) and at the
//     bids (what a sale gets, and what the rule uses);
//   * REALISED VOL SO FAR: squared one-minute returns of the index since the
//     previous close (the gap included), plus the minute in progress;
//   * THE REALISED-VOL FORECAST FOR TODAY, updated with every tick: what has
//     been realised so far, plus HAR's forecast of the session's variance
//     (LiveVolInputs: fitted on closes before today) for the share of the
//     session still to run -- annualised, so it compares with the implied;
//   * INDIA VIX now, and HAR's forecast of today's VIX close (shown only: on
//     NSE closes 2016-2026 it does not beat "no change", R2 -1.6 %).
// The implied vol needs no forecast here: the straddle is sold at the bid
// seen on the tick, so the vol it is sold at is observed, not predicted.
//
// ONE CLOCK, ONE WINDOW (NSE review, 2026-11-02). Both sides of the rule are
// a variance per TRADING SESSION, annualised by 252:
//   * the IV is solved on calendar time (to 15:30 IST on the expiry), then
//     restated on trading time: the same total variance spread over the
//     sessions left (the rest of today plus every weekday to the expiry that
//     is not an NSE holiday). On calendar time a Monday read of a Tuesday
//     weekly looks ~1.5x richer and an expiry-day read ~2.4x, which made the
//     old rule pass on nearly every day;
//   * the RV forecast is today's session rate: HAR's sigma for the share of
//     the session still to run, and today's realised intraday variance
//     (from the open, without the overnight gap: a seller entering after
//     09:15 never carries it) scaled up to a full session for the share that
//     has run.
// The calendar-time IV and the old today-only RV are kept in every reading
// and logged beside the gate's values, so the two can be compared.
//
// EXPIRY DAY (Smit, 2026-11-02). On the day the nearest expiry expires, the
// models sell the NEXT expiry (`ExpiryDayRule::Roll`); one extra paper model
// per index keeps selling the contract that expires today (0DTE) so the
// record shows whether the extra gamma pays.
//
// THE RULE (Smit, 2026-10-25): sell when forecast IV >= forecast RV, with no
// fixed margin. One straddle a session, one lot a leg, at the first tick it
// holds; held to the engine's 15:20 square-off. No stop: 1:2 stops in bps of
// spot lowered every variant tested. No futures hedge: on NSE opens and
// closes 2019-2026 the unhedged intraday sale did best (Rs 8.5L per lot
// against 6.0L hedged hourly).
//
// SELLS ONLY. It opens short options and buys them back to close; it never
// opens a long option. Paper only: the real-order bridge sends only the
// strategies switched on in the LIVE arm, and this one has no switch there.
//
// EVERY DECISION HAS ITS REASON: the entry carries the readings that made it
// (the fill's why_in), and a session without a sale records why at 15:10, so
// decisions.csv has one finding per index per day, trade or not.
//
// THE BOOK RULES (options-book study, 2026-10-27; LiveStraddleRules, every
// one off unless a rule set switches it on). The plain model above is the
// control; altair_live_engine runs it beside a "books" variant and a 16-delta
// strangle, so the paper record compares them day by day:
//   * a short STRANGLE at `leg_delta` instead of the ATM straddle (Mullaney:
//     the straddle wins ~58 % held to expiry, 75 % needs ~16-delta legs) --
//     still two SOLD legs, gated on the same ATM IV against the RV forecast;
//   * no sale on a SCHEDULED-NEWS day (Ianieri, Chen & Sebastian);
//   * the MONTHLY LOSS HALT: no sale once this model's closed trades this
//     month have lost the set rupees (Chen & Sebastian's 6 % rule);
//   * sell only while realised vol is CALM OR FALLING, 5-day RV <= 20-day RV
//     (Chen & Sebastian), and only while the index is at or above its 50-day
//     average (Mullaney: no short puts into a downtrend);
//   * a PER-TRADE RISK CAP: no sale when a 3-sd move over the rest of the
//     session would lose more than the set rupees (Chen & Sebastian's 2 %);
//   * PROFIT TAKING: buy both legs back once the trade has earned
//     `take_profit` of the credit, or `quick_profit` inside `quick_minutes`;
//   * the IV's rank in the VOLATILITY CONE (Ianieri) and the model's chance of
//     loss at expiry (Nations) are read on every tick and logged with the
//     entry; `min_cone_rank` can gate on the rank.
//
// HONESTY. The backtest behind the rule sold at NSE's opening prints, the
// first trade of each option; if a seller gets 2 % less than that print, the
// edge falls to t 1.2. This model trades the live bid instead, which is
// exactly what the backtest could not see: its paper record is the test.

#pragma once

#include <analytics/inr_rate.hpp>
#include <analytics/option_math.hpp>
#include <analytics/parity_forward.hpp>
#include <analytics/vol_cone.hpp>
#include <analytics/vol_surface.hpp>
#include <live/engine.hpp>
#include <live/models.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <functional>
#include <cmath>
#include <cstdint>
#include <limits>
#include <iterator>
#include <map>
#include <set>
#include <span>
#include <string>
#include <vector>

namespace altair::live {

/// What a seller does on the day its nearest expiry expires.
enum class ExpiryDayRule {
    Roll,   ///< sell the next expiry instead (the default)
    Sell,   ///< sell the contract expiring today (0DTE)
    Skip,   ///< no sale on expiry day
};

/// The book rules (see the header). Defaults: all off, the plain straddle.
struct LiveStraddleRules {
    std::string tag;                     ///< in the model's name ("books"); empty for the plain model
    double leg_delta = 0.0;              ///< 0: the ATM straddle; 0.16: a 16-delta short strangle
    /// IV/RV STRIKES (Smit, 2026-12-04): > 0 sells the strangle whose strikes the IV/RV rule picks
    /// (analytics/vol_surface.hpp ivrv_strikes): this many forecast-RV sds from the forward, each leg
    /// only where its own bid IV >= the RV forecast. 0 = off. Overrides leg_delta.
    double ivrv_sd = 0.0;
    std::set<std::int64_t> events;       ///< scheduled-news days (days since 1970): no sale on one
    double take_profit = 0.0;            ///< buy back at this share of the credit earned; 0 = off
    double quick_profit = 0.0;           ///< ...or this share inside `quick_minutes`; 0 = off
    int quick_minutes = 60;
    double monthly_loss_halt = 0.0;      ///< rupees; 0 = off
    double month_closed_pnl = 0.0;       ///< this model's closed P&L earlier this month (the ledger)
    bool calm_trend_only = false;        ///< 5-day RV <= 20-day RV
    bool uptrend_only = false;           ///< previous close >= its 50-day average
    double max_risk = 0.0;               ///< rupees lost at a 3-sd move over the rest of the session; 0 = off
    double min_cone_rank = 0.0;          ///< 0 = off (the rank is logged either way)
    double max_gap_loss = 0.0;           ///< rupees lost a lot if the index gaps `gap_move` either way; 0 = off (logged either way)
    double gap_move = 0.04;              ///< the stress gap, a share of the forward (4 %)
    ExpiryDayRule expiry_day = ExpiryDayRule::Roll;
    /// SANITY GUARDS (2026-12-07, after 18 Nov sold the NIFTY 23300 "straddle" -- a deep ITM call at
    /// 1,901 and a 2.15 put -- with NIFTY near 25,100, off a stale index price on a broken feed):
    /// no sale when the index has not printed or quoted for `max_spot_age_s`, when put-call parity's
    /// forward is more than `max_forward_gap` from the index, or when the ATM strike is more than
    /// `max_atm_gap` from that forward. 0 = that guard off.
    double max_spot_age_s = 60.0;
    double max_forward_gap = 0.015;
    double max_atm_gap = 0.01;
    std::string blocked;                 ///< set by the engine: no sale today, for this reason (stale or non-FYERS history)
    /// A stop on each sold leg, as a share of its sale price: once either
    /// leg's ask is this much above what it was sold for, BOTH legs are bought
    /// back (a bracket group in the paper book, live/paper.hpp). 0 = off.
    double leg_stop_pct = 0.0;
    /// TIMED ENTRY (2026-11-11). When set: once IV >= RV says sell, each leg waits up to
    /// `timing_wait_s` for the 60 s direction forecast to favour it -- the call is sold when the
    /// forecast is down, the put when it is up -- and is sold at the end of the wait regardless.
    /// Returns the forecast in bp, NaN when there is none (live/basket_alpha.hpp). Drive-tick test:
    /// +Rs 0.28 a unit a leg against a random second at a 60 s wait (research/signals/README.md).
    std::function<double(std::int64_t)> direction_60s;
    int timing_wait_s = 60;
    /// The forecast only starts ~09:20 (its features need minutes of prints), while IV >= RV usually
    /// says sell at the open. So the timed entry waits, with IV >= RV checked on every tick, until
    /// a forecast exists -- at most `forecast_wait_s` after IV >= RV first held, then it goes untimed.
    int forecast_wait_s = 600;
    /// With the timed entry: each leg is SOLD RESTING AT ITS ASK (book open_passive, filled only through
    /// the queue model) instead of hitting the bid, so the spread is earned rather than paid. A resting
    /// leg is pulled while the forecast turns against it (the call on an up forecast, the put on a down
    /// one) and quoted again when it does not; one that is still unfilled `passive_deadline_s` after
    /// the IV >= RV signal is sold at the bid.
    bool passive_quotes = false;
    int passive_deadline_s = 300;
};

/// What the straddle seller knows before the session.
struct LiveStraddleInputs {
    LiveVolInputs vol;                ///< HAR's sigma of today, the session's share, the previous close
    double vix_close = 0.0;           ///< INDIA VIX's last close before today
    double vix_forecast = 0.0;        ///< HAR's forecast of today's VIX close; 0 when none
    std::vector<double> closes;       ///< the index's daily closes before today, oldest first (cone, trend)
    std::set<std::int64_t> holidays;  ///< NSE trading holidays (config/nse_holidays.csv), for the sessions to expiry
    LiveStraddleRules rules;
};

namespace live_straddle_detail {

inline constexpr double kRate = kInrRiskFreeRate;
inline constexpr double kYearSec = 365.0 * 86400.0;
/// 15:30 IST, the options' expiry time, as UTC seconds into the day.
inline constexpr std::int64_t kExpiryUtcSec = 15 * 3600 + 30 * 60 - 19800;

[[nodiscard]] inline double ncdf(double x) noexcept { return 0.5 * std::erfc(-x / std::sqrt(2.0)); }

/// Black-76 straddle price (call + put) at vol `s`.
[[nodiscard]] inline double straddle_price(double F, double K, double T, double s) noexcept {
    const double df = std::exp(-kRate * T);
    const double sd = s * std::sqrt(T);
    const double d1 = (std::log(F / K) + 0.5 * sd * sd) / sd, d2 = d1 - sd;
    return df * (F * (2.0 * ncdf(d1) - 1.0) - K * (2.0 * ncdf(d2) - 1.0));
}

/// The vol that prices the straddle at `price`; NaN when no vol does
/// (below intrinsic, or above any sane vol). Bisection: the straddle is
/// increasing in vol, so it cannot miss.
[[nodiscard]] inline double straddle_iv(double price, double F, double K, double T) noexcept {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    if (!(price > 0.0) || !(F > 0.0) || !(K > 0.0) || !(T > 0.0)) return nan;
    double lo = 1e-4, hi = 5.0;
    if (straddle_price(F, K, T, lo) > price || straddle_price(F, K, T, hi) < price) return nan;
    for (int i = 0; i < 100; ++i) {
        const double mid = 0.5 * (lo + hi);
        (straddle_price(F, K, T, mid) < price ? lo : hi) = mid;
    }
    return 0.5 * (lo + hi);
}

/// Years from `ns` to 15:30 IST on `expiry_day`; at least one minute.
[[nodiscard]] inline double years_to(std::int64_t ns, std::int64_t expiry_day) noexcept {
    const double left = static_cast<double>(expiry_day * 86400 + kExpiryUtcSec) - static_cast<double>(ns) / 1e9;
    return std::max(left, 60.0) / kYearSec;
}

/// Trading sessions from minute `m` of `today` to the 15:30 close of
/// `expiry_day`: what is left of today, plus every weekday after it up to and
/// including the expiry that is not a holiday. At least one minute.
[[nodiscard]] inline double sessions_to(std::int64_t today, int m, std::int64_t expiry_day, const std::set<std::int64_t>& holidays) {
    double s = live_model_detail::remaining_fraction(m);
    for (std::int64_t d = today + 1; d <= expiry_day; ++d) {
        const std::int64_t wd = (d + 4) % 7;   // 1970-01-01 was a Thursday: 0 = Sunday
        if (wd >= 1 && wd <= 5 && !holidays.contains(d)) s += 1.0;
    }
    return std::max(s, 1.0 / 375.0);
}

/// A calendar-time vol over `years` restated on trading time over `sessions`:
/// the same total variance.
[[nodiscard]] inline double to_trading_vol(double vol_calendar, double years, double sessions) noexcept {
    return vol_calendar * std::sqrt(years * 252.0 / sessions);
}

/// 5-day over 20-day realised vol of the last closes; NaN with too few.
[[nodiscard]] inline double vol_trend(const std::vector<double>& c) noexcept {
    if (c.size() < 21) return std::numeric_limits<double>::quiet_NaN();
    double s5 = 0.0, s20 = 0.0;
    for (std::size_t k = c.size() - 20; k < c.size(); ++k) {
        if (!(c[k] > 0.0) || !(c[k - 1] > 0.0)) return std::numeric_limits<double>::quiet_NaN();
        const double r = std::log(c[k] / c[k - 1]);
        s20 += r * r;
        if (k + 5 >= c.size()) s5 += r * r;
    }
    return s20 > 0.0 ? std::sqrt((s5 / 5.0) / (s20 / 20.0)) : std::numeric_limits<double>::quiet_NaN();
}

/// The last close over its 50-day average; NaN with too few.
[[nodiscard]] inline double over_ma50(const std::vector<double>& c) noexcept {
    if (c.size() < 50) return std::numeric_limits<double>::quiet_NaN();
    double s = 0.0;
    for (std::size_t k = c.size() - 50; k < c.size(); ++k) s += c[k];
    return s > 0.0 ? c.back() / (s / 50.0) : std::numeric_limits<double>::quiet_NaN();
}

/// Calendar month of a day count, as year * 12 + month.
[[nodiscard]] inline int month_of(std::int64_t day) noexcept {
    const std::chrono::year_month_day ymd{std::chrono::sys_days{std::chrono::days{day}}};
    return static_cast<int>(ymd.year()) * 12 + static_cast<int>(static_cast<unsigned>(ymd.month()));
}

/// Rupees per unit a short strangle (straddle when kp == kc) sold for
/// `credit` loses if the index ends `move` points either way: the worse side.
[[nodiscard]] inline double loss_at_move(double F, double kp, double kc, double credit, double move) noexcept {
    const double up = std::max(F + move - kc, 0.0) + std::max(kp - (F + move), 0.0);
    const double dn = std::max(F - move - kc, 0.0) + std::max(kp - (F - move), 0.0);
    return std::max(up, dn) - credit;
}

/// Today's realised-vol forecast as a session rate, annualised (the S1 rule's RV side):
/// HAR's sigma for the share of the session still to run, plus today's intraday realised
/// variance (one-minute closes from the open, no gap, plus the minute in progress) scaled
/// up to a session for the share that has run. `intraday_out` gets the raw intraday sum.
[[nodiscard]] inline double session_rv_forecast(const LiveEngine& e, std::uint32_t index_token, double spot, const LiveVolInputs& vol,
                                                int minute, double* intraday_out = nullptr) {
    const auto& bars = e.bars(index_token);
    double intraday = live_model_detail::realised_so_far(bars, 0.0);
    const double last = bars.empty() ? 0.0 : bars.back().c;
    if (last > 0.0 && spot > 0.0) { const double x = std::log(spot / last); intraday += x * x; }
    if (intraday_out != nullptr) *intraday_out = intraday;
    const double left = live_model_detail::remaining_fraction(minute);
    const double share = vol.intraday_share > 0.0 ? vol.intraday_share : 0.75;
    const double sig2 = vol.sigma_day * vol.sigma_day;
    return std::sqrt((sig2 * left + intraday / share) * 252.0);
}

} // namespace live_straddle_detail

/// One reading of the straddle and the vols, as of a tick.
struct LiveStraddleReading {
    bool ok = false;
    std::string why;                         ///< when not ok
    const LiveInstrument* call = nullptr;
    const LiveInstrument* put = nullptr;
    double spot = 0.0, forward = 0.0, strike = 0.0, years = 0.0;
    double bid = 0.0, mid = 0.0;             ///< straddle, rupees
    double iv_mid = 0.0, iv_bid = 0.0;       ///< annualised, fractions
    double iv_bid_calendar = 0.0;            ///< the bid IV on calendar time (the pre-2026-11-02 reading), for the log
    double sessions = 0.0;                   ///< trading sessions to the expiry, today's remainder included
    double rv_so_far = 0.0;                  ///< today's intraday realised vol so far (no gap), as a session rate, annualised
    double rv_forecast = 0.0;                ///< today's session rate: HAR for the rest, realised for what has run, annualised
    double rv_today_old = 0.0;               ///< the pre-2026-11-02 forecast (gap + so far + HAR rest), for the log
    double gap_loss = std::numeric_limits<double>::quiet_NaN();    ///< rupees lost a lot at a `gap_move` gap
    double vix = 0.0;
    double atm_strike = 0.0;                 ///< the ATM strike the IV gate reads (== strike for the straddle)
    double p_loss = std::numeric_limits<double>::quiet_NaN();      ///< model chance of a loss held to expiry
    double cone_rank = std::numeric_limits<double>::quiet_NaN();   ///< IV (bid) among past same-horizon realised vols
    double risk = std::numeric_limits<double>::quiet_NaN();        ///< rupees lost at a 3-sd move, rest of session, one lot
    std::string surface;                     ///< the smile of the expiry sold (IV/RV strikes only): RR, fly, skew, var swap, legs' IVs
};

class LiveStraddleModel final : public LiveModel {
public:
    explicit LiveStraddleModel(LiveStraddleInputs in) : in_(std::move(in)) {}

    static constexpr int kFirstMinute = kLiveOpenMinute;          ///< 09:15
    static constexpr int kLastEntryMinute = 15 * 60 + 10;         ///< 15:10
    /// A leg whose spread is wider than this share of its mid (or 1 rupee, if more) is not read.
    static constexpr double kMaxSpread = 0.05;

    [[nodiscard]] std::string name() const override {
        const auto& R = in_.rules;
        const std::string what = R.ivrv_sd > 0.0    ? "Strangle IV/RV " + live_fmt::num(R.ivrv_sd, 1) + "sd"
                               : R.leg_delta > 0.0 ? "Strangle " + live_fmt::num(100 * R.leg_delta, 0) + "d"
                                                   : std::string("Straddle");
        return what + " IV>=RV " + (R.tag.empty() ? std::string() : R.tag + " ") + in_.vol.under;
    }
    [[nodiscard]] std::string family() const override { return "option selling"; }

    void on_new_day(LiveEngine&) override {
        traded_ = false; closed_note_ = false; resumed_checked_ = false; taken_ = false;
        note_.clear(); last_ = {}; call_ = put_ = nullptr; ticks_ = 0; credit_ = 0.0; entry_ns_ = 0; gate_.clear();
        armed_ns_ = 0; first_ok_ns_ = 0; armed_ = {}; resting_.clear();
    }

    void on_quote(LiveEngine& e, std::uint32_t token) override {
        // A restart: what this model holds or sold today is known before any
        // quote can lead to a sale.
        if (!resumed_checked_) resume(e, live_minute_of_day(live_ist_minute_index(e.quote_ns())));
        if (traded_) {
            if ((call_ != nullptr && token == call_->token) || (put_ != nullptr && token == put_->token)) manage(e, e.quote_ns());
            return;
        }
        const LiveInstrument* in = e.instrument(token);
        if (in == nullptr || in->underlying != in_.vol.under) return;
        if (armed_ns_ != 0) { timed_step(e, e.quote_ns(), live_minute_of_day(live_ist_minute_index(e.quote_ns()))); return; }
        consider(e, e.quote_ns());
    }

    void on_minute(LiveEngine& e, int m) override {
        if (!resumed_checked_) resume(e, m);
        if (traded_) { manage(e, e.clock_ns()); return; }
        if (m > kLastEntryMinute) {
            if (!closed_note_) {
                closed_note_ = true;
                note_ = "No sale today: " + (!gate_.empty() ? gate_
                                             : last_.ok ? reading_text(last_) + "; forecast IV stayed below forecast RV"
                                                        : (last_.why.empty() ? std::string("no reading") : last_.why))
                      + " (" + std::to_string(ticks_) + " ticks read).";
                e.note_decision(name(), note_);
            }
            return;
        }
        if (armed_ns_ != 0) { timed_step(e, e.clock_ns(), m); return; }
        consider(e, e.clock_ns());   // the minute's close is a tick too, for a quiet chain
    }

    [[nodiscard]] LiveModelView view(const LiveEngine& e) const override {
        LiveModelView v;
        v.name = name();
        v.family = family();
        v.state = !e.book().flat(name()) ? "in position" : (traded_ || closed_note_ ? "done today" : "watching");
        v.signal = last_.ok ? "IV " + live_fmt::num(100 * last_.iv_bid, 2) + " vs RV fc " + live_fmt::num(100 * last_.rv_forecast, 2)
                                  + (last_.iv_bid >= last_.rv_forecast ? " → SELL" : " → wait")
                            : std::string();
        v.reason = !note_.empty() ? note_
                                  : "On every tick 09:15-15:10: sells the "
                                        + (in_.rules.leg_delta > 0.0 ? live_fmt::num(100 * in_.rules.leg_delta, 0) + "-delta strangle"
                                                                     : std::string("ATM straddle"))
                                        + " of the nearest " + in_.vol.under
                                        + (in_.rules.expiry_day == ExpiryDayRule::Roll ? " expiry (the next one on expiry day)"
                                           : in_.rules.expiry_day == ExpiryDayRule::Sell ? " expiry (0DTE on expiry day)"
                                                                                          : " expiry (none on expiry day)")
                                        + ", one lot a leg, once forecast IV (the ATM bid) >= forecast RV; bought back by 15:20.";
        if (last_.ok) {
            v.fields.push_back({"straddle", live_fmt::num(last_.strike, 0) + ": bid " + live_fmt::num(last_.bid) + ", mid " + live_fmt::num(last_.mid)});
            v.fields.push_back({"implied vol (trading time)", "mid " + live_fmt::num(100 * last_.iv_mid, 2) + ", bid " + live_fmt::num(100 * last_.iv_bid, 2)
                                                                   + " over " + live_fmt::num(last_.sessions, 2) + " sessions (calendar bid "
                                                                   + live_fmt::num(100 * last_.iv_bid_calendar, 2) + ")"});
            v.fields.push_back({"realised vol", "intraday so far " + live_fmt::num(100 * last_.rv_so_far, 2) + ", session forecast "
                                                    + live_fmt::num(100 * last_.rv_forecast, 2) + " (old " + live_fmt::num(100 * last_.rv_today_old, 2) + ")"});
            v.fields.push_back({"books", books_text(last_)});
            if (!last_.surface.empty()) v.fields.push_back({"IV/RV strikes", last_.surface});
        } else if (!last_.why.empty()) {
            v.fields.push_back({"reading", last_.why});
        }
        v.fields.push_back({"INDIA VIX", vix_text(last_.vix)});
        v.fields.push_back({"HAR sigma today", live_fmt::num(100 * in_.vol.sigma_day, 3) + " % (" + live_fmt::num(100 * in_.vol.sigma_day * std::sqrt(252.0), 2) + " annualised)"});
        return v;
    }

    /// The newest reading (for tests and the page).
    [[nodiscard]] const LiveStraddleReading& reading() const noexcept { return last_; }

    /// Read the straddle and the vols as they stand at `ns`.
    [[nodiscard]] LiveStraddleReading read(const LiveEngine& e, std::int64_t ns) const {
        namespace d = live_straddle_detail;
        LiveStraddleReading r;
        const LiveInstrument* vix = e.index_of("INDIAVIX");
        r.vix = vix ? e.mid(vix->token) : 0.0;
        const LiveInstrument* idx = e.index_of(in_.vol.under);
        r.spot = idx ? e.mid(idx->token) : 0.0;
        if (!(r.spot > 0.0)) { r.why = "no " + in_.vol.under + " index price"; return r; }
        if (in_.rules.max_spot_age_s > 0.0) {
            const LiveState* is = e.state(idx->token);
            const std::int64_t seen = is ? std::max(is->last_ns, is->quote_ns) : 0;
            if (seen <= 0 || static_cast<double>(ns - seen) > in_.rules.max_spot_age_s * 1e9) {
                r.why = "the " + in_.vol.under + " index price is stale (no print or quote for over "
                      + live_fmt::num(in_.rules.max_spot_age_s, 0) + " s): no sale";
                return r;
            }
        }
        if (!(in_.vol.sigma_day > 0.0)) { r.why = "no HAR forecast of today's realised vol"; return r; }
        const std::int64_t today = live_day_of(live_ist_minute_index(ns));
        const int minute = live_minute_of_day(live_ist_minute_index(ns));
        if (!live_model_detail::bars_cover_open(e.bars(idx->token), minute)) {
            r.why = "this run started mid-session: today's realised vol before " + start_text(e.bars(idx->token))
                  + " is not in it, so IV >= RV cannot be read; no sale";
            return r;
        }
        const bool roll = in_.rules.expiry_day == ExpiryDayRule::Roll;
        if (in_.rules.expiry_day == ExpiryDayRule::Skip) {
            const auto nearest = e.chain(in_.vol.under, LiveKind::Call);
            if (!nearest.empty() && nearest.front()->expiry_day == today) { r.why = "expiry day: this model does not sell on expiry day"; return r; }
        }
        const auto calls = e.chain(in_.vol.under, LiveKind::Call, roll);
        const auto puts = e.chain(in_.vol.under, LiveKind::Put, roll);
        if (calls.empty() || puts.empty()) {
            r.why = roll ? "no " + in_.vol.under + " chain beyond an expiry that ends today" : "no " + in_.vol.under + " option chain";
            return r;
        }
        // The pair at strike k, with both legs quoted sanely now. chain() sorts by strike, so a binary
        // search finds the last instrument at exactly k (what a scan from the front would end on), and
        // reading the forward off every strike stays O(n log n) a tick, not O(n^2).
        struct Leg { const LiveInstrument* c = nullptr; const LiveInstrument* p = nullptr; double cb = 0, ca = 0, pb = 0, pa = 0; };
        const auto at_strike = [](const std::vector<const LiveInstrument*>& v, double k) -> const LiveInstrument* {
            const auto it = std::upper_bound(v.begin(), v.end(), k, [](double x, const LiveInstrument* i) { return x < i->strike; });
            return it != v.begin() && (*std::prev(it))->strike == k ? *std::prev(it) : nullptr;
        };
        const auto pair_at = [&](double k, Leg& out) {
            const LiveInstrument* c = at_strike(calls, k);
            const LiveInstrument* p = at_strike(puts, k);
            if (c == nullptr || p == nullptr) return false;
            const LiveTop tc = e.top(c->token), tp = e.top(p->token);
            if (!e.book().fresh(tc.quote_ns, ns) || !e.book().fresh(tp.quote_ns, ns)) return false;
            out = {c, p, static_cast<double>(tc.bid) / 100.0, static_cast<double>(tc.ask) / 100.0,
                   static_cast<double>(tp.bid) / 100.0, static_cast<double>(tp.ask) / 100.0};
            for (const auto& [b, a] : {std::pair{out.cb, out.ca}, std::pair{out.pb, out.pa}}) {
                if (!(b > 0.0) || !(a > b)) return false;
                if (a - b > std::max(1.0, kMaxSpread * 0.5 * (a + b))) return false;
            }
            return true;
        };
        const auto nearest = [&](double x, Leg& out) {
            double best = std::numeric_limits<double>::infinity();
            bool found = false;
            for (const auto* c : calls) {
                Leg l;
                if (std::fabs(c->strike - x) >= best || !pair_at(c->strike, l)) continue;
                best = std::fabs(c->strike - x);
                out = l;
                found = true;
            }
            return found;
        };
        Leg at;
        if (!nearest(r.spot, at)) { r.why = "no strike near " + live_fmt::num(r.spot, 0) + " with both legs quoted within 5 %"; return r; }
        // Put-call parity gives the expiry's forward: the median over the five quoted strikes nearest the
        // money (analytics/parity_forward.hpp), so one stale leg cannot move it. The ATM strike is the one
        // nearest that forward. (Was K + (C - P) e^{rT} at the one strike nearest the index.) This runs on
        // every quote, so it reads only the kForwardPairs quoted pairs nearest S e^{rT}, not the whole chain:
        // the forward sits within a few strikes of that guess (dividends move it by tens of points), so the
        // smallest |C - P| and the five strikes around it are among them. Sorted by strike as the chain is.
        const double years_cal = d::years_to(ns, at.c->expiry_day);
        constexpr std::size_t kForwardPairs = 15;
        std::array<::altair::ForwardQuote, kForwardPairs> fq{};   // no allocation on the quote path
        std::size_t nfq = 0;
        {
            const double guess = r.spot * std::exp(d::kRate * years_cal);
            const auto first_up = std::lower_bound(calls.begin(), calls.end(), guess,
                                                   [](const LiveInstrument* i, double k) { return i->strike < k; });
            auto up = first_up;
            auto down = first_up;                 // the next strike below is std::prev(down)
            while (nfq < kForwardPairs && (down != calls.begin() || up != calls.end())) {
                const bool take_up = down == calls.begin()
                                     || (up != calls.end() && (*up)->strike - guess <= guess - (*std::prev(down))->strike);
                const LiveInstrument* c = take_up ? *up++ : *--down;
                Leg l;
                if (pair_at(c->strike, l))
                    fq[nfq++] = {c->strike, 0.5 * (l.ca + l.cb), 0.5 * (l.pa + l.pb), l.ca - l.cb, l.pa - l.pb};
            }
            std::sort(fq.begin(), fq.begin() + static_cast<std::ptrdiff_t>(nfq),
                      [](const ::altair::ForwardQuote& x, const ::altair::ForwardQuote& y) { return x.strike < y.strike; });
        }
        const auto pf = ::altair::parity_forward(std::span<const ::altair::ForwardQuote>(fq.data(), nfq), years_cal, d::kRate, 5,
                                                 0.0);   // pair_at already capped spreads
        r.forward = pf.ok() ? pf.forward
                            : at.c->strike + (0.5 * (at.ca + at.cb) - 0.5 * (at.pa + at.pb)) * std::exp(d::kRate * years_cal);
        if (in_.rules.max_forward_gap > 0.0 && std::fabs(r.forward / r.spot - 1.0) > in_.rules.max_forward_gap) {
            r.why = "the chain's forward " + live_fmt::num(r.forward, 1) + " is more than " + live_fmt::num(100 * in_.rules.max_forward_gap, 1)
                  + " % from the index " + live_fmt::num(r.spot, 1) + ": one of the two prices is wrong, no sale";
            return r;
        }
        Leg atm = at;
        (void)nearest(r.forward, atm);
        r.call = atm.c; r.put = atm.p; r.strike = atm.c->strike;
        if (in_.rules.max_atm_gap > 0.0 && std::fabs(r.strike / r.forward - 1.0) > in_.rules.max_atm_gap) {
            r.why = "the nearest strike quoted on both legs, " + live_fmt::num(r.strike, 0) + ", is more than "
                  + live_fmt::num(100 * in_.rules.max_atm_gap, 1) + " % from the forward " + live_fmt::num(r.forward, 1) + ": no sale";
            return r;
        }
        r.bid = atm.cb + atm.pb;
        r.mid = 0.5 * (atm.ca + atm.cb + atm.pa + atm.pb);
        const double iv_mid_cal = d::straddle_iv(r.mid, r.forward, r.strike, years_cal);
        r.iv_bid_calendar = d::straddle_iv(r.bid, r.forward, r.strike, years_cal);
        if (!std::isfinite(r.iv_bid_calendar) || !std::isfinite(iv_mid_cal)) { r.why = "the straddle at " + live_fmt::num(r.strike, 0) + " has no implied vol"; return r; }
        // Trading time from here on: years = sessions / 252, and the vols restated to match.
        r.sessions = d::sessions_to(today, minute, at.c->expiry_day, in_.holidays);
        r.iv_mid = d::to_trading_vol(iv_mid_cal, years_cal, r.sessions);
        r.iv_bid = d::to_trading_vol(r.iv_bid_calendar, years_cal, r.sessions);
        r.years = r.sessions / 252.0;
        r.atm_strike = r.strike;
        // Realised so far: one-minute closes since the open (no gap), plus the minute in progress.
        const auto& bars = e.bars(idx->token);
        double intraday = 0.0;
        // Today's session rate: HAR for the share still to run, today's intraday realised scaled to a session for the share run.
        r.rv_forecast = d::session_rv_forecast(e, idx->token, r.spot, in_.vol, minute, &intraday);
        const double last = bars.empty() ? 0.0 : bars.back().c;
        const int m = minute;
        const double left = live_model_detail::remaining_fraction(m), ran = 1.0 - left;
        const double share = in_.vol.intraday_share > 0.0 ? in_.vol.intraday_share : 0.75;
        const double sig2 = in_.vol.sigma_day * in_.vol.sigma_day;
        r.rv_so_far = ran > 0.0 ? std::sqrt(intraday / (share * ran) * 252.0) : 0.0;
        {
            // The old reading, kept for the log: the gap, plus so far, plus HAR's rest, as one day.
            double old = live_model_detail::realised_so_far(bars, in_.vol.prev_close);
            if (last > 0.0) { const double x = std::log(r.spot / last); old += x * x; }
            r.rv_today_old = std::sqrt((old + share * sig2 * left) * 252.0);
        }
        double k_put = r.strike, k_call = r.strike;
        if (in_.rules.ivrv_sd > 0.0) {
            // IV/RV strikes: the smile of this expiry, read at the bids a sale gets. Solving every
            // strike's IV is the costly part, so the strike pick is refreshed at most once a second
            // (engine time); the legs' bids below are read fresh on every tick.
            const std::int64_t expiry = r.call->expiry_day;
            if (smile_.ns < 0 || ns < smile_.ns || ns - smile_.ns >= kSmileEveryNs || smile_.expiry != expiry) {
                std::map<double, const LiveInstrument*> put_at;
                for (const auto* p : puts) put_at.emplace(p->strike, p);
                std::vector<altair::vs::VsQuote> q;
                q.reserve(calls.size());
                for (const auto* c : calls) {
                    altair::vs::VsQuote x;
                    x.strike = c->strike;
                    const LiveTop t = e.top(c->token);
                    if (e.book().fresh(t.quote_ns, ns)) { x.call_bid = static_cast<double>(t.bid) / 100.0; x.call_ask = static_cast<double>(t.ask) / 100.0; }
                    if (const auto it = put_at.find(c->strike); it != put_at.end()) {
                        const LiveTop tp = e.top(it->second->token);
                        if (e.book().fresh(tp.quote_ns, ns)) { x.put_bid = static_cast<double>(tp.bid) / 100.0; x.put_ask = static_cast<double>(tp.ask) / 100.0; }
                    }
                    q.push_back(x);
                }
                const double scale = std::sqrt(years_cal * 252.0 / r.sessions);
                const auto smile = altair::vs::build_smile(q, r.forward, years_cal, d::kRate, scale, kMaxSpread);
                const auto st = altair::vs::smile_stats(smile, q);
                const auto pick = altair::vs::ivrv_strikes(smile, r.rv_forecast, r.years, in_.rules.ivrv_sd);
                const auto pct = [](double x) { return std::isfinite(x) ? live_fmt::num(100 * x, 2) : std::string("—"); };
                SmilePick sp;
                sp.ns = ns;
                sp.expiry = expiry;
                sp.surface = "smile: ATM " + pct(st.atm_iv) + ", 25d RR " + pct(st.rr25) + ", 25d fly " + pct(st.fly25) + ", skew "
                           + (std::isfinite(st.skew) ? live_fmt::num(st.skew, 2) : std::string("—")) + ", var swap " + pct(st.var_swap)
                           + "; RV targets " + live_fmt::num(pick.put_target, 0) + "/" + live_fmt::num(pick.call_target, 0);
                sp.ok = pick.ok;
                if (!pick.ok) {
                    sp.why = pick.why + " (" + sp.surface + ")";
                } else {
                    sp.call_strike = pick.call->strike;
                    sp.put_strike = pick.put->strike;
                    sp.legs = "; put " + live_fmt::num(sp.put_strike, 0) + " bid IV " + pct(pick.put->iv_bid) + ", call "
                            + live_fmt::num(sp.call_strike, 0) + " bid IV " + pct(pick.call->iv_bid) + " vs RV fc " + pct(r.rv_forecast);
                }
                smile_ = std::move(sp);
            }
            r.surface = smile_.surface;
            if (!smile_.ok) { r.why = smile_.why; return r; }
            const LiveInstrument* c = nullptr;
            const LiveInstrument* p = nullptr;
            for (const auto* i : calls) if (i->strike == smile_.call_strike) c = i;
            for (const auto* i : puts) if (i->strike == smile_.put_strike) p = i;
            if (c == nullptr || p == nullptr) { r.why = "IV/RV strikes not in the chain"; return r; }
            const LiveTop tc = e.top(c->token), tp = e.top(p->token);
            if (!e.book().fresh(tc.quote_ns, ns) || !e.book().fresh(tp.quote_ns, ns) || tc.bid <= 0 || tp.bid <= 0) {
                r.why = "IV/RV strikes have no fresh bid (" + r.surface + ")";
                return r;
            }
            r.surface += smile_.legs;
            r.call = c; r.put = p; r.strike = c->strike;
            k_put = p->strike; k_call = c->strike;
            r.bid = static_cast<double>(tc.bid + tp.bid) / 100.0;
            r.mid = static_cast<double>(tc.bid + tc.ask + tp.bid + tp.ask) / 200.0;
        } else if (in_.rules.leg_delta > 0.0) {
            // The strangle: each leg at the listed strike nearest the one whose
            // delta (at the ATM mid vol) is leg_delta, quoted sanely now.
            const auto leg_near = [&](const std::vector<const LiveInstrument*>& side, double x, const LiveInstrument*& out, double& bid, double& ask) {
                double best = std::numeric_limits<double>::infinity();
                for (const auto* i : side) {
                    if (std::fabs(i->strike - x) >= best || i->expiry_day != r.call->expiry_day) continue;
                    const LiveTop t = e.top(i->token);
                    if (!e.book().fresh(t.quote_ns, ns)) continue;
                    const double b = static_cast<double>(t.bid) / 100.0, a = static_cast<double>(t.ask) / 100.0;
                    if (!(b > 0.0) || !(a > b) || a - b > std::max(1.0, kMaxSpread * 0.5 * (a + b))) continue;
                    best = std::fabs(i->strike - x); out = i; bid = b; ask = a;
                }
                return out != nullptr;
            };
            const double kc_want = altair::strike_for_delta(true, r.forward, r.years, r.iv_mid, in_.rules.leg_delta);
            const double kp_want = altair::strike_for_delta(false, r.forward, r.years, r.iv_mid, in_.rules.leg_delta);
            const LiveInstrument* c = nullptr;
            const LiveInstrument* p = nullptr;
            double cb = 0, ca = 0, pb = 0, pa = 0;
            if (!std::isfinite(kc_want) || !std::isfinite(kp_want) || !leg_near(calls, kc_want, c, cb, ca) || !leg_near(puts, kp_want, p, pb, pa)
                || !(p->strike <= c->strike)) {
                r.why = "no " + live_fmt::num(100 * in_.rules.leg_delta, 0) + "-delta legs quoted within 5 %";
                return r;
            }
            r.call = c; r.put = p; r.strike = c->strike;
            k_put = p->strike; k_call = c->strike;
            r.bid = cb + pb;
            r.mid = 0.5 * (ca + cb + pa + pb);
        }
        r.p_loss = 1.0 - altair::short_strangle_pop(r.forward, k_put, k_call, r.years, r.iv_mid, r.bid);
        r.gap_loss = d::loss_at_move(r.forward, k_put, k_call, r.bid, in_.rules.gap_move * r.forward)
                   * static_cast<double>(r.call->lot > 0 ? r.call->lot : 1);
        if (!in_.closes.empty()) {
            const auto h = static_cast<std::size_t>(std::max(1.0, std::round(r.sessions)));
            r.cone_rank = altair::cone_rank(in_.closes, in_.closes.size() - 1, h, r.iv_bid);
        }
        {
            const double sd = r.forward * r.iv_bid * std::sqrt(std::max(live_model_detail::remaining_fraction(m), 1.0 / 375.0) / 252.0);
            r.risk = d::loss_at_move(r.forward, k_put, k_call, r.bid, 3.0 * sd) * static_cast<double>(r.call->lot > 0 ? r.call->lot : 1);
        }
        r.ok = true;
        return r;
    }

private:
    void consider(LiveEngine& e, std::int64_t ns) {
        const int m = live_minute_of_day(live_ist_minute_index(ns));
        if (m < kFirstMinute || m > kLastEntryMinute) return;
        ++ticks_;
        if (!gate_.empty()) return;   // a day-level book rule already said no
        if (const std::string g = day_gate(live_day_of(live_ist_minute_index(ns))); !g.empty()) {
            gate_ = g;
            e.note_decision(name(), "No sale today: " + g);
            return;
        }
        last_ = read(e, ns);
        if (!last_.ok || last_.iv_bid < last_.rv_forecast) return;
        if (e.stale()) { last_.why = "the feed is stale"; return; }
        const auto& R = in_.rules;
        if (R.min_cone_rank > 0.0 && !(last_.cone_rank >= R.min_cone_rank)) return;   // watch on: the rank moves with the IV
        if (R.max_risk > 0.0 && !(last_.risk <= R.max_risk)) return;
        if (R.max_gap_loss > 0.0 && !(last_.gap_loss <= R.max_gap_loss)) return;
        if (R.direction_60s) {
            if (armed_ns_ == 0 && !std::isfinite(R.direction_60s(ns))) {
                if (first_ok_ns_ == 0) {
                    first_ok_ns_ = ns;
                    e.note_decision(name(), live_fmt::hhmm(m) + " forecast IV >= forecast RV; waiting for the 60 s forecast (up to "
                                                + std::to_string(R.forecast_wait_s) + " s, IV >= RV rechecked each tick)");
                }
                if (ns - first_ok_ns_ < static_cast<std::int64_t>(R.forecast_wait_s) * 1'000'000'000) return;
            }
            timed(e, ns, m);
            return;
        }
        traded_ = true;
        const std::string reason = live_fmt::hhmm(m) + " " + reading_text(last_) + "; " + books_text(last_) + ": forecast IV >= forecast RV, SELL";
        LiveDecisionScope log(e, name(), [this] { return note_; });
        std::string why;
        if (!e.book().open(name(), *last_.call, -1, 1, ns, reason, false, &why)) { note_ = "Could not sell the call: " + why; return; }
        if (!e.book().open(name(), *last_.put, -1, 1, ns, reason, false, &why)) {
            (void)e.book().close(name(), last_.call->token, ns, "put leg refused");
            note_ = "Could not sell the put: " + why;
            return;
        }
        call_ = last_.call; put_ = last_.put;
        entry_ns_ = ns;
        arm_stops(e);
        note_ = "Sold " + call_->symbol + " + " + put_->symbol + " at " + reason
              + (R.leg_stop_pct > 0.0 ? "; stop: both legs bought back once either leg's ask is " + live_fmt::num(100 * R.leg_stop_pct, 0)
                                            + " % above its sale price"
                                      : std::string());
    }

    /// The timed entry (LiveStraddleRules::direction_60s): the gate said sell at `armed_ns_`; each
    /// leg of that reading is sold once the forecast favours it or the wait is over.
    void timed(LiveEngine& e, std::int64_t ns, int m) {
        const auto& R = in_.rules;
        if (armed_ns_ == 0) {
            armed_ns_ = ns;
            armed_ = last_;
            e.note_decision(name(), live_fmt::hhmm(m) + " " + reading_text(armed_) + ": forecast IV >= forecast RV; timing each leg on the 60 s forecast (up to "
                                        + std::to_string(R.timing_wait_s) + " s)");
        }
        timed_step(e, ns, m);
    }
    void timed_step(LiveEngine& e, std::int64_t ns, int m) {
        const auto& R = in_.rules;
        const double f = R.direction_60s(ns);
        const std::int64_t since = ns - armed_ns_;
        const bool over = since >= static_cast<std::int64_t>(R.timing_wait_s) * 1'000'000'000;
        const bool deadline = !R.passive_quotes || since >= static_cast<std::int64_t>(R.passive_deadline_s) * 1'000'000'000;
        const std::string base = reading_text(armed_) + "; " + books_text(armed_) + ": forecast IV >= forecast RV, SELL";
        // leg: the instrument; held: set once it is sold (or resting); good/bad: the forecast favours / opposes it
        const auto step_leg = [&](const LiveInstrument* leg, const LiveInstrument*& held, bool good, bool bad) {
            if (leg == nullptr) return;
            if (held != nullptr) {
                const LivePosition* p = e.book().position(name(), held->token);
                if (p == nullptr) { held = nullptr; }                       // a resting sale timed out unfilled: quote again
                else if (p->filled() || !resting_.contains(held->token)) return;   // sold, or a market sale on its way
                else if (deadline) {                                        // still resting at the deadline: cross
                    (void)e.book().close(name(), held->token, ns, "unfilled at the deadline: selling at the bid");
                    resting_.erase(held->token);
                    held = nullptr;
                } else if (bad) {                                           // the forecast turned against it: pull
                    (void)e.book().close(name(), held->token, ns, "pulled: 60 s forecast " + live_fmt::num(f) + " bp against it");
                    e.note_decision(name(), "Pulled the resting " + leg->symbol + ": forecast " + live_fmt::num(f) + " bp against it");
                    resting_.erase(held->token);
                    held = nullptr;
                    return;
                } else return;                                              // resting, still fine
            }
            if (!(good || over)) return;
            if (R.passive_quotes && !deadline && bad) return;               // never quote into an adverse forecast
            const bool cross = !R.passive_quotes || deadline;
            const std::string why_now = (good ? "60 s forecast " + live_fmt::num(f) + " bp favours it"
                                              : "no favourable forecast in " + std::to_string(R.timing_wait_s) + " s")
                                      + (cross ? (R.passive_quotes ? ", deadline: at the bid" : "") : ", resting at the ask");
            std::string why;
            const std::string reason = live_fmt::hhmm(m) + " " + base + " (" + why_now + ")";
            const bool ok = cross ? e.book().open(name(), *leg, -1, 1, ns, reason, false, &why)
                                  : e.book().open_passive(name(), *leg, -1, 1, ns, reason, &why);
            if (!ok) { note_ = "Could not sell " + leg->symbol + ": " + why; return; }
            held = leg;
            if (cross) resting_.erase(leg->token); else resting_.insert(leg->token);
            e.note_decision(name(), (cross ? "Sold " : "Quoting ") + leg->symbol + ": " + why_now);
        };
        step_leg(armed_.call, call_, std::isfinite(f) && f < 0.0, std::isfinite(f) && f > 0.0);
        step_leg(armed_.put, put_, std::isfinite(f) && f > 0.0, std::isfinite(f) && f < 0.0);
        const auto sold = [&](const LiveInstrument* leg) {
            if (leg == nullptr) return false;
            const LivePosition* p = e.book().position(name(), leg->token);
            return p != nullptr && p->filled();
        };
        if (sold(call_) && sold(put_)) {
            traded_ = true;
            entry_ns_ = ns;
            last_ = armed_;
            arm_stops(e);
            note_ = "Sold " + call_->symbol + " + " + put_->symbol + ", each leg timed on the 60 s forecast"
                  + (R.passive_quotes ? " (resting at the ask where it filled)" : "");
        } else if (deadline && over && (call_ == nullptr || put_ == nullptr)) {
            traded_ = true;   // a leg refused at the end: no second attempt today
        }
    }

    /// The per-leg stop, watched by the paper book (both legs in one group).
    void arm_stops(LiveEngine& e) {
        if (!(in_.rules.leg_stop_pct > 0.0)) return;
        LiveBracket b;
        b.stop_pct = in_.rules.leg_stop_pct;
        b.group = "straddle legs";
        for (const LiveInstrument* leg : {call_, put_})
            if (leg != nullptr) (void)e.book().set_bracket(name(), leg->token, b);
    }

    /// The day-level book rules; empty when none says no.
    [[nodiscard]] std::string day_gate(std::int64_t day) const {
        namespace d = live_straddle_detail;
        const auto& R = in_.rules;
        if (!R.blocked.empty()) return R.blocked;
        if (R.events.contains(day)) return "scheduled news today (config/scheduled_events.csv)";
        if (R.monthly_loss_halt > 0.0 && R.month_closed_pnl <= -R.monthly_loss_halt)
            return "monthly loss halt: closed trades this month " + live_fmt::num(R.month_closed_pnl, 0) + " against a limit of -"
                 + live_fmt::num(R.monthly_loss_halt, 0);
        if (R.calm_trend_only) {
            const double t = d::vol_trend(in_.closes);
            if (!(t <= 1.0)) return "realised vol rising (5-day/20-day RV " + live_fmt::num(t, 2) + " > 1)";
        }
        if (R.uptrend_only) {
            const double t = d::over_ma50(in_.closes);
            if (!(t >= 1.0)) return "below its 50-day average (close/MA50 " + live_fmt::num(t, 3) + ")";
        }
        return {};
    }

    /// Profit taking on the sold legs, read on every quote of a leg and every minute.
    void manage(LiveEngine& e, std::int64_t ns) {
        const auto& R = in_.rules;
        if (taken_ || !(R.take_profit > 0.0 || R.quick_profit > 0.0) || call_ == nullptr || put_ == nullptr) return;
        const LivePosition* pc = e.book().position(name(), call_->token);
        const LivePosition* pp = e.book().position(name(), put_->token);
        if (pc == nullptr || pp == nullptr || !pc->filled() || !pp->filled() || pc->state == LivePosState::Closing
            || pp->state == LivePosState::Closing)
            return;
        const LiveTop tc = e.top(call_->token), tp = e.top(put_->token);
        if (tc.ask <= 0 || tp.ask <= 0 || !e.book().fresh(tc.quote_ns, ns) || !e.book().fresh(tp.quote_ns, ns)) return;
        credit_ = pc->entry + pp->entry;
        const double cost = static_cast<double>(tc.ask + tp.ask) / 100.0;
        const double earned = credit_ - cost;
        const double minutes = static_cast<double>(ns - entry_ns_) / 60e9;
        std::string why;
        if (R.quick_profit > 0.0 && entry_ns_ > 0 && minutes <= R.quick_minutes && earned >= R.quick_profit * credit_)
            why = "quick profit: " + live_fmt::num(100 * earned / credit_, 0) + " % of the credit in " + live_fmt::num(minutes, 0) + " min";
        else if (R.take_profit > 0.0 && earned >= R.take_profit * credit_)
            why = "profit target: " + live_fmt::num(100 * earned / credit_, 0) + " % of the credit earned";
        if (why.empty()) return;
        taken_ = true;
        const std::string text = why + " (sold " + live_fmt::num(credit_) + ", buy back at the asks " + live_fmt::num(cost) + ")";
        (void)e.book().close(name(), call_->token, ns, text);
        (void)e.book().close(name(), put_->token, ns, text);
        note_ = "Bought back: " + text;
        e.note_decision(name(), note_);
    }

    [[nodiscard]] static std::string start_text(const std::vector<LiveBar>& bars) {
        return bars.empty() ? std::string("now") : live_fmt::hhmm(bars.front().start_of_day());
    }
    /// A restart: legs this model sold earlier today are in the book. Hold them; never sell twice.
    void resume(LiveEngine& e, int m) {
        resumed_checked_ = true;
        if (traded_) return;   // this session sold already: nothing to resume
        for (const auto& p : e.book().positions()) {
            if (p.model != name()) continue;
            const LiveInstrument* in = e.instrument(p.inst.token);
            if (in == nullptr) continue;
            if (in->kind == LiveKind::Call) call_ = in;
            if (in->kind == LiveKind::Put) put_ = in;
        }
        if (call_ == nullptr && put_ == nullptr) {
            // Sold earlier today and already bought back (a stop, a profit
            // take): one sale a day, so nothing more to watch or sell.
            if (const std::int64_t t = e.book().last_open_ns(name()); t > 0 && live_day_of(live_ist_minute_index(t)) == e.today() && !traded_) {
                traded_ = true;
                taken_ = true;
                note_ = "Resumed at " + live_fmt::hhmm(m) + ": the straddle sold earlier today is already bought back; no second sale.";
                e.note_decision(name(), note_);
            }
            return;
        }
        traded_ = true;
        entry_ns_ = 0;   // the entry time is the journal's; a quick-profit window does not survive a restart
        arm_stops(e);    // the book's brackets are not journaled: set them again
        note_ = "Resumed at " + live_fmt::hhmm(m) + ": holding the straddle sold earlier today.";
        e.note_decision(name(), note_);
    }

    [[nodiscard]] std::string vix_text(double now) const {
        return (now > 0.0 ? live_fmt::num(now) : std::string("—")) + " (close " + live_fmt::num(in_.vix_close) + ", HAR forecast "
             + (in_.vix_forecast > 0.0 ? live_fmt::num(in_.vix_forecast) : std::string("—")) + ": shown only, no skill)";
    }
    [[nodiscard]] std::string books_text(const LiveStraddleReading& r) const {
        namespace d = live_straddle_detail;
        const auto opt = [](double x, int dp) { return std::isfinite(x) ? live_fmt::num(x, dp) : std::string("—"); };
        return "P(loss at expiry) " + opt(r.p_loss, 3) + ", IV cone rank " + opt(r.cone_rank, 2) + ", 3-sd risk Rs "
             + opt(r.risk, 0) + ", " + opt(100 * in_.rules.gap_move, 0) + "% gap loss Rs " + opt(r.gap_loss, 0) + ", 5d/20d RV " + opt(d::vol_trend(in_.closes), 2) + ", close/MA50 " + opt(d::over_ma50(in_.closes), 3);
    }
    [[nodiscard]] std::string reading_text(const LiveStraddleReading& r) const {
        return "spot " + live_fmt::num(r.spot, 1) + ", fwd " + live_fmt::num(r.forward, 1) + ", "
             + (r.put != nullptr && r.put->strike != r.strike ? live_fmt::num(r.put->strike, 0) + "/" : std::string()) + live_fmt::num(r.strike, 0)
             + (r.put != nullptr && r.put->strike != r.strike ? " strangle bid " : " straddle bid ")
             + live_fmt::num(r.bid) + " (ATM " + live_fmt::num(r.atm_strike, 0) + " IV bid " + live_fmt::num(100 * r.iv_bid, 2) + ", mid "
             + live_fmt::num(100 * r.iv_mid, 2) + " on " + live_fmt::num(r.sessions, 2) + " sessions; calendar-time bid "
             + live_fmt::num(100 * r.iv_bid_calendar, 2) + ") vs RV forecast " + live_fmt::num(100 * r.rv_forecast, 2) + " (intraday so far "
             + live_fmt::num(100 * r.rv_so_far, 2) + "; old today-only forecast " + live_fmt::num(100 * r.rv_today_old, 2) + "), VIX "
             + vix_text(r.vix)
             + (r.surface.empty() ? std::string() : "; " + r.surface);
    }

    LiveStraddleInputs in_;
    bool traded_ = false, closed_note_ = false, resumed_checked_ = false, taken_ = false;
    std::int64_t armed_ns_ = 0;   ///< timed entry: when the gate said sell (0 = not armed)
    LiveStraddleReading armed_;   ///< timed entry: the reading whose legs are being sold
    std::int64_t first_ok_ns_ = 0;      ///< timed entry: when IV >= RV first held while no forecast existed
    std::set<std::uint32_t> resting_;   ///< timed entry: legs whose sale rests at the ask (not a market sale)
    std::uint64_t ticks_ = 0;
    double credit_ = 0.0;
    std::int64_t entry_ns_ = 0;
    std::string note_, gate_;
    LiveStraddleReading last_;
    const LiveInstrument* call_ = nullptr;
    const LiveInstrument* put_ = nullptr;
    /// IV/RV strikes: the last smile's pick, refreshed at most every kSmileEveryNs of engine time.
    struct SmilePick {
        std::int64_t ns = -1, expiry = 0;
        bool ok = false;
        double call_strike = 0.0, put_strike = 0.0;
        std::string surface, why, legs;
    };
    static constexpr std::int64_t kSmileEveryNs = 1'000'000'000;
    mutable SmilePick smile_;
};

} // namespace altair::live
