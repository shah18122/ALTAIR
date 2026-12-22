// desktop/oi_engine_view.hpp -- the OI live tab's Details: OI analysis, Order flow and Options analytics
// from each index's "engine" key of live.json (research/oi/engine.py through ops/linux/oi_live.py, a pass
// every minute in market hours). The engine's trend (EMA 9/21), levels and score are not shown: the EMA
// earned nothing (research/oi/RESULTS_TRADES.md) and the score predicts nothing (RESULTS_ENGINE.md).
//
// TICK BY TICK BETWEEN PASSES. The OI analysis moves with the price stream: every contract's OI
// against the previous tick, the previous minute, 5 and 15 minutes back and the open (yesterday's
// close), the price x OI quadrant of its last tick, ITM / ATM / OTM on the live forward (the
// pass's parity forward moved by the future since), the bucket sums and the PCR over strikes
// with both sides known. Those rules are oi_engine_detail below, the same as engine.py's
// bucket(), pcr_from() and positioning.build_up(): research/oi/fixtures/engine_formulas.json pins
// both sides. Who pushed (the OI class) moves with the passes.
//
// Every number says when it is from; a stale or missing contract is marked, never shown as 0. Reads only.
#pragma once

#include "live_market.hpp"
#include "oi_common.hpp"
#include "theme.hpp"

#include <QComboBox>
#include <QHBoxLayout>
#include <QHash>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QLocale>
#include <QSet>
#include <QSplitter>
#include <QTabWidget>
#include <QTableWidget>
#include <QVBoxLayout>
#include <QWidget>

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <utility>
#include <vector>

namespace altair::ui {

namespace oi_engine_detail {

inline constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

/// engine.py bucket(): ATM within `band` strike steps of the ATM strike, else ITM / OTM by right.
inline QString bucket(double strike, bool call, double atm, double step, int band) {
    if (!(std::isfinite(atm) && std::isfinite(step)) || std::abs(strike - atm) <= band * step + 1e-9)
        return QStringLiteral("ATM");
    const bool below = strike < atm;
    return call ? (below ? QStringLiteral("ITM") : QStringLiteral("OTM")) : (below ? QStringLiteral("OTM") : QStringLiteral("ITM"));
}

/// positioning.build_up(): the price x OI quadrant (observed, says nothing of who pushed).
inline QString quadrant(double dp, double doi) {
    if (!std::isfinite(dp) || !std::isfinite(doi) || dp == 0 || doi == 0) return QStringLiteral("flat");
    if (doi > 0) return dp > 0 ? QStringLiteral("long build-up") : QStringLiteral("short build-up");
    return dp > 0 ? QStringLiteral("short covering") : QStringLiteral("long unwinding");
}

inline double ratio(double num, double den) {
    return std::isfinite(num) && std::isfinite(den) && den > 0 ? num / den : kNaN;
}

struct OiRow {
    double strike = 0;
    bool call = true;
    double oi = kNaN;   ///< NaN = unknown (not subscribed, no value): never 0
};
struct Pcr {
    double pcr = kNaN, itm = kNaN, atm = kNaN, otm = kNaN;
    int strikes = 0;
};

/// engine.py pcr_from(): only strikes whose call AND put OI are both known, so both sides cover
/// the same strikes; ITM / ATM / OTM = the bucket's puts over the bucket's calls.
inline Pcr paired_pcr(const std::vector<OiRow>& rows, double atm, double step, int band) {
    std::map<double, std::pair<double, double>> by;   // strike -> (call OI, put OI)
    for (const auto& r : rows) {
        if (!std::isfinite(r.oi)) continue;
        auto& p = by.try_emplace(r.strike, kNaN, kNaN).first->second;
        (r.call ? p.first : p.second) = r.oi;
    }
    Pcr out;
    double ce = 0, pe = 0;
    std::array<double, 3> bc{}, bp{};
    const auto at = [](const QString& b) { return b == QLatin1String("ITM") ? 0 : b == QLatin1String("ATM") ? 1 : 2; };
    for (const auto& [k, v] : by) {
        if (!std::isfinite(v.first) || !std::isfinite(v.second)) continue;
        ++out.strikes;
        ce += v.first;
        pe += v.second;
        bc[static_cast<std::size_t>(at(bucket(k, true, atm, step, band)))] += v.first;
        bp[static_cast<std::size_t>(at(bucket(k, false, atm, step, band)))] += v.second;
    }
    out.pcr = ratio(pe, ce);
    out.itm = ratio(bp[0], bc[0]);
    out.atm = ratio(bp[1], bc[1]);
    out.otm = ratio(bp[2], bc[2]);
    return out;
}

inline QString num(double x, int dp = 0) {
    return std::isfinite(x) ? QLocale(QLocale::English).toString(x, 'f', dp) : QStringLiteral("—");
}
inline QString signed_num(double x, int dp = 0) {
    if (!std::isfinite(x)) return QStringLiteral("—");
    return (x > 0 ? QStringLiteral("+") : QString()) + QLocale(QLocale::English).toString(x, 'f', dp);
}
/// OI and OI changes: "+1.2 L" from a lakh, else with separators.
inline QString units(double x, bool sign = false) {
    if (!std::isfinite(x)) return QStringLiteral("—");
    const QLocale en(QLocale::English);
    const QString s = std::abs(x) >= 1e5 ? en.toString(x / 1e5, 'f', 1) + QStringLiteral(" L") : en.toString(x, 'f', 0);
    return (sign && x > 0 ? QStringLiteral("+") : QString()) + s;
}
inline QString pct(double x, int dp = 0) {
    return std::isfinite(x) ? QString::number(100 * x, 'f', dp) + QStringLiteral("%") : QStringLiteral("—");
}
inline double d(const QJsonObject& o, const char* k) { return o.value(QLatin1String(k)).toDouble(kNaN); }
inline QString s(const QJsonObject& o, const char* k) { return o.value(QLatin1String(k)).toString(); }
/// "25550 CE", "FUT" for a contract row of the engine.
inline QString contract_name(const QJsonObject& c) {
    const QString r = s(c, "right");
    if (r.isEmpty()) return QStringLiteral("FUT");
    return num(d(c, "strike")) + QLatin1Char(' ') + r;
}
inline QColor grey() { return {QLatin1String(theme_token::kTextMuted)}; }
using oi_detail::plain;
inline QColor red() { return oi_detail::bad(); }
inline QColor green() { return oi_detail::good(); }
inline QColor amber() { return {QLatin1String(theme_token::kWarn)}; }
inline QString span(const QColor& c, const QString& t) {
    return QStringLiteral("<span style='color:%1'>%2</span>").arg(c.name(), t);
}
/// The snapshots the engine compares with: previous minute, 5 and 15 minutes back, the open.
inline constexpr std::array<const char*, 4> kWindows{"prev", "5m", "15m", "open"};

} // namespace oi_engine_detail

class OiEngineView final : public QTabWidget {
public:
    enum Tab { OiAnalysis = 0, OrderFlow, OptionsAnalytics };

    explicit OiEngineView(QWidget* parent = nullptr) : QTabWidget(parent) {
        setObjectName(QStringLiteral("oiEngine"));
        setDocumentMode(true);
        // OI analysis.
        auto* oi = new QWidget(this);
        auto* oil = new QVBoxLayout(oi);
        oil->setContentsMargins(0, 4, 0, 0);
        auto* oibar = new QHBoxLayout;
        oi_head_ = rich(oi);
        oibar->addWidget(oi_head_, 1);
        window_ = new QComboBox(oi);
        window_->addItems({QStringLiteral("Class: previous minute"), QStringLiteral("Class: 5 min"), QStringLiteral("Class: 15 min"),
                           QStringLiteral("Class: since open")});
        window_->setCurrentIndex(2);
        window_->setToolTip(QStringLiteral("Which snapshot the OI class (who pushed) compares with"));
        oibar->addWidget(window_, 0, Qt::AlignTop);
        oil->addLayout(oibar);
        auto* ois = new QSplitter(Qt::Vertical, oi);
        contracts_ = make_live_table(13, {QStringLiteral("Contract"), QStringLiteral("Bucket"), QStringLiteral("OI"),
                                          QStringLiteral("Δ tick"), QStringLiteral("Δ 1m"), QStringLiteral("Δ 5m"),
                                          QStringLiteral("Δ 15m"), QStringLiteral("Δ open"), QStringLiteral("Class"),
                                          QStringLiteral("From"), QStringLiteral("Conf."), QStringLiteral("z"),
                                          QStringLiteral("Price×OI tick")},
                                     ois);
        contracts_->setToolTip(QStringLiteral("OI and its change against each snapshot, every tick (open = yesterday's close: "
                                              "the tape's pre-open snapshot, * = the NSE close). Class (inferred, per pass): "
                                              "new OI with buyers pushing = long build-up, sellers = short build-up; OI falling "
                                              "with buyers = short covering, sellers = long unwinding; who pushed from the "
                                              "aggressor, else IV, else premium. |z| < 2 = uncertain. Green = bullish for the index."));
        buckets_ = make_live_table(11, {QStringLiteral("Bucket"), QStringLiteral("OI"), QStringLiteral("Δ 1m"), QStringLiteral("Δ 5m"),
                                        QStringLiteral("Δ 15m"), QStringLiteral("Δ open"), QStringLiteral("Δ% 15m"),
                                        QStringLiteral("Volume 15m"), QStringLiteral("IV chg 15m"), QStringLiteral("Book OBI"),
                                        QStringLiteral("Trades buy−sell")},
                                    ois);
        buckets_->setToolTip(QStringLiteral("ITM / ATM / OTM on the live forward (ATM = within one strike step); OI columns "
                                            "every tick, volume / IV / book / trades from the last pass (15 min)"));
        ois->addWidget(contracts_);
        ois->addWidget(buckets_);
        ois->setStretchFactor(0, 65);
        ois->setStretchFactor(1, 35);
        oil->addWidget(ois, 1);
        addTab(oi, QStringLiteral("OI analysis"));
        // Order flow.
        auto* of = new QWidget(this);
        auto* ofl = new QVBoxLayout(of);
        ofl->setContentsMargins(0, 4, 0, 0);
        flow_head_ = rich(of);
        ofl->addWidget(flow_head_);
        flow_ = make_live_table(10, {QStringLiteral("Near future"), QStringLiteral("Price chg"), QStringLiteral("Volume"),
                                     QStringLiteral("Book OBI (5 lvl)"), QStringLiteral("Touch OBI"), QStringLiteral("Book OFI"),
                                     QStringLiteral("Trades buy−sell"), QStringLiteral("Buy share"), QStringLiteral("Bought"),
                                     QStringLiteral("Sold")},
                                of);
        flow_->setToolTip(QStringLiteral("Book = resting liquidity (bid vs ask size, five levels; OFI = change in it). Trades = "
                                         "executed volume, buyer- vs seller-initiated (Lee-Ready against the book before each print)."));
        ofl->addWidget(flow_, 1);
        addTab(of, QStringLiteral("Order flow"));
        // Options analytics.
        auto* oa = new QWidget(this);
        auto* oal = new QVBoxLayout(oa);
        oal->setContentsMargins(0, 4, 0, 0);
        opt_head_ = rich(oa);
        oal->addWidget(opt_head_);
        auto* oas = new QSplitter(Qt::Horizontal, oa);
        pcr_ = make_live_table(2, {QStringLiteral("PCR"), QStringLiteral("Value")}, oas);
        pcr_->setToolTip(QStringLiteral("Over strikes with both call and put OI known (a side not subscribed is unknown, not 0)"));
        parity_ = make_live_table(5, {QStringLiteral("Strike"), QStringLiteral("PCR"), QStringLiteral("Parity dev ₹"),
                                      QStringLiteral("Minutes"), QStringLiteral("Flag")},
                                  oas);
        parity_->setToolTip(QStringLiteral("(C - P) - e^-rT (F - K) on the expiry's parity forward; flagged when outside the "
                                           "half-spreads + Rs 0.5 for 3 minutes running"));
        oas->addWidget(pcr_);
        oas->addWidget(parity_);
        oal->addWidget(oas, 1);
        addTab(oa, QStringLiteral("Options analytics"));
        QObject::connect(window_, &QComboBox::currentIndexChanged, this, [this] { paint_contracts(); });
        set_engine({});
    }

    /// A pass: everything from the engine's reading of one index. Empty = none in the file.
    void set_engine(const QJsonObject& e) {
        using namespace oi_engine_detail;
        e_ = e;
        legs_.clear();
        leg_of_.clear();
        if (e.isEmpty()) {
            for (QLabel* l : {oi_head_, flow_head_, opt_head_}) l->setText(QStringLiteral("Nothing yet: the monitor writes it every minute in market hours."));
            for (QTableWidget* t : {contracts_, buckets_, flow_, pcr_, parity_}) t->setRowCount(0);
            return;
        }
        const QJsonObject oi = e.value(QStringLiteral("oi")).toObject();
        const QJsonObject ov = e.value(QStringLiteral("overview")).toObject();
        step_ = d(ov, "step");
        fwd_pass_ = d(ov, "forward");
        fut_pass_ = d(ov, "future");
        band_ = oi.value(QStringLiteral("band")).toInt(1);
        stale_.clear();
        for (const auto& x : e.value(QStringLiteral("integrity")).toObject().value(QStringLiteral("stale")).toArray())
            stale_.insert(s(x.toObject(), "sym"), d(x.toObject(), "age_min"));
        missing_.clear();
        for (const auto& x : e.value(QStringLiteral("integrity")).toObject().value(QStringLiteral("missing")).toArray())
            missing_.insert(x.toString());
        // The contracts the tab follows: every option of the chain, and the future.
        for (const auto& x : oi.value(QStringLiteral("chain")).toArray()) {
            const QJsonObject c = x.toObject();
            Leg L;
            L.sym = s(c, "sym");
            L.strike = d(c, "strike");
            L.call = s(c, "right") == QLatin1String("CE");
            L.option = true;
            const QJsonObject o = c.value(QStringLiteral("oi")).toObject();
            L.oi_pass = d(o, "now");
            for (std::size_t w = 0; w < kWindows.size(); ++w) L.ref[w] = d(o, kWindows[w]);
            L.px_pass = d(c, "px");
            L.open_nse = s(c, "open_src") == QLatin1String("NSE close");
            add_leg(std::move(L));
        }
        for (const auto& x : oi.value(QStringLiteral("contracts")).toArray()) {
            const QJsonObject c = x.toObject();
            if (!s(c, "right").isEmpty()) continue;
            Leg L;
            L.sym = s(c, "sym");
            L.option = false;
            const QJsonObject w = c.value(QStringLiteral("w")).toObject();
            L.oi_pass = d(w.value(QStringLiteral("prev")).toObject(), "oi");
            for (std::size_t i = 0; i < kWindows.size(); ++i) {
                const QJsonObject x2 = w.value(QLatin1String(kWindows[i])).toObject();
                L.ref[i] = d(x2, "oi") - d(x2, "doi");
            }
            L.px_pass = d(w.value(QStringLiteral("prev")).toObject(), "px");
            L.open_nse = s(c, "open_src") == QLatin1String("NSE close");
            fut_sym_ = L.sym;
            add_leg(std::move(L));
        }
        paint_flow();
        paint_options();
        paint_live();
    }

    /// The feed's state of one contract (OI and last price, NaN = none); paint_live() shows it.
    void live(const QString& sym, double oi, double px) {
        const auto it = leg_of_.find(sym);
        if (it == leg_of_.end()) return;
        Leg& L = legs_[static_cast<std::size_t>(it.value())];
        const double oi0 = std::isfinite(L.oi_live) ? L.oi_live : L.oi_pass;
        const double px0 = std::isfinite(L.px_live) ? L.px_live : L.px_pass;
        if (std::isfinite(oi)) L.oi_live = oi;
        if (std::isfinite(px)) L.px_live = px;
        const double doi = std::isfinite(oi) && std::isfinite(oi0) ? oi - oi0 : 0.0;
        const double dp = std::isfinite(px) && std::isfinite(px0) ? px - px0 : 0.0;
        if (doi != 0 || dp != 0) {
            L.tick_doi = doi;
            L.tick_dp = dp;
            L.ticked = true;
        }
    }

    /// Everything that follows the feed, from the contracts' latest state.
    void paint_live() {
        using namespace oi_engine_detail;
        if (e_.isEmpty()) return;
        // The forward moves with the future between passes; ATM is the strike nearest it.
        double fwd = fwd_pass_;
        if (const auto it = leg_of_.find(fut_sym_); it != leg_of_.end()) {
            const Leg& F = legs_[static_cast<std::size_t>(it.value())];
            if (std::isfinite(F.px_live) && std::isfinite(fut_pass_) && std::isfinite(fwd)) fwd += F.px_live - fut_pass_;
        }
        atm_live_ = std::isfinite(fwd) && std::isfinite(step_) && step_ > 0 ? std::round(fwd / step_) * step_ : oi_engine_detail::kNaN;
        fwd_live_ = fwd;
        std::vector<OiRow> rows;
        rows.reserve(legs_.size());
        for (const auto& L : legs_)
            if (L.option) rows.push_back({L.strike, L.call, L.oi()});
        pcr_live_ = paired_pcr(rows, atm_live_, step_, band_);
        paint_head();
        paint_contracts();
        paint_buckets();
        if (pcr_->rowCount() > 0) {
            live_set(pcr_, 0, 1, num(pcr_live_.pcr, 2) + QStringLiteral(" (%1 strikes)").arg(pcr_live_.strikes));
            live_set(pcr_, 1, 1, num(pcr_live_.itm, 2) + QStringLiteral(" / ") + num(pcr_live_.atm, 2) + QStringLiteral(" / ")
                                     + num(pcr_live_.otm, 2));
        }
    }

    /// The contracts to follow on the feed (every option of the chain and the future).
    [[nodiscard]] QStringList symbols() const {
        QStringList out;
        for (const auto& L : legs_) out << L.sym;
        return out;
    }
    [[nodiscard]] double live_atm() const noexcept { return atm_live_; }
    [[nodiscard]] oi_engine_detail::Pcr live_pcr() const noexcept { return pcr_live_; }
    [[nodiscard]] QString oi_text() const { return oi_head_->text(); }
    [[nodiscard]] QString flow_text() const { return flow_head_->text(); }
    [[nodiscard]] QString options_text() const { return opt_head_->text(); }
    [[nodiscard]] QTableWidget* contracts() const noexcept { return contracts_; }
    [[nodiscard]] QTableWidget* buckets() const noexcept { return buckets_; }
    [[nodiscard]] QTableWidget* flow() const noexcept { return flow_; }
    [[nodiscard]] QTableWidget* pcr() const noexcept { return pcr_; }
    [[nodiscard]] QTableWidget* parity() const noexcept { return parity_; }
    void set_window(int i) { window_->setCurrentIndex(i); }

    /// Why this pass should not be trusted ("" = nothing wrong): a stale feed, or index, future and options
    /// from different minutes.
    [[nodiscard]] QString warning() const {
        using namespace oi_engine_detail;
        const QJsonObject in = e_.value(QStringLiteral("integrity")).toObject();
        QStringList w;
        if (in.value(QStringLiteral("feed_stale")).toBool())
            w << QStringLiteral("Feed stale: last tick %1 min ago").arg(num(d(in, "feed_age_min"), 0));
        if (in.value(QStringLiteral("unsynchronized")).toBool()) w << QStringLiteral("Prices from different minutes: ") + s(in, "why");
        return w.join(QStringLiteral(" · "));
    }

    /// The pass's data quality and its market numbers, two lines of rich text ("" = no reading).
    [[nodiscard]] QString snapshot_text() const {
        using namespace oi_engine_detail;
        if (e_.isEmpty()) return {};
        const QJsonObject in = e_.value(QStringLiteral("integrity")).toObject();
        const QJsonObject ov = e_.value(QStringLiteral("overview")).toObject();
        QStringList l1{QStringLiteral("Snapshot %1").arg(as_of()),
                       QStringLiteral("index %1 · future %2").arg(s(in, "index_at"), s(in, "future_at"))};
        if (std::isfinite(d(in, "feed_age_min"))) l1 << QStringLiteral("feed %1 min old").arg(num(d(in, "feed_age_min"), 1));
        const int ns = in.value(QStringLiteral("stale_n")).toInt();
        if (ns > 0) {
            QStringList top;
            const QJsonArray st = in.value(QStringLiteral("stale")).toArray();
            for (int i = 0; i < std::min<int>(3, static_cast<int>(st.size())); ++i)
                top << s(st[i].toObject(), "sym").section(QLatin1Char(':'), -1) + QLatin1Char(' ')
                           + num(d(st[i].toObject(), "age_min"), 0) + QStringLiteral("m");
            l1 << QStringLiteral("%1 contract%2 stale (%3)").arg(ns).arg(QLatin1String(ns == 1 ? "" : "s")).arg(top.join(QStringLiteral(", ")));
        }
        if (!missing_.isEmpty()) l1 << QStringLiteral("%1 with no trade today").arg(missing_.size());
        const int from_nse = in.value(QStringLiteral("open_from_nse")).toInt();
        const qsizetype unknown = in.value(QStringLiteral("open_unknown")).toArray().size();
        if (from_nse > 0 || unknown > 0)
            l1 << QStringLiteral("open: %1 from the NSE close%2 (*), %3 unknown")
                      .arg(from_nse)
                      .arg(in.value(QStringLiteral("open_nse_day")).isString()
                               ? QStringLiteral(" of ") + in.value(QStringLiteral("open_nse_day")).toString()
                               : QString())
                      .arg(unknown);
        const QStringList l2{
            QStringLiteral("Future %1 (basis %2)").arg(num(d(ov, "future"), 1), signed_num(d(ov, "basis"), 1)),
            QStringLiteral("Forward %1 (%2)").arg(num(d(ov, "forward"), 1), s(ov, "forward_source").toHtmlEscaped()),
            QStringLiteral("VIX %1 · ATM IV %2 · RV 15m %3").arg(num(d(ov, "vix"), 2), pct(d(ov, "atm_iv"), 1), pct(d(ov, "rv_15m"), 1)),
            QStringLiteral("expiry %1 (%2 d) · ATM %3").arg(s(ov, "expiry"), num(d(ov, "days_to_expiry"), 1), num(d(ov, "atm")))};
        return l1.join(QStringLiteral(" · ")) + QStringLiteral("<br>") + l2.join(QStringLiteral(" · "));
    }

private:
    struct Leg {
        QString sym;
        double strike = 0;
        bool call = true, option = true;
        bool open_nse = false;                             ///< the open snapshot is the NSE close (no pre-open row on the tape)
        double oi_pass = oi_engine_detail::kNaN, px_pass = oi_engine_detail::kNaN;               ///< at the pass's snapshot
        std::array<double, 4> ref{oi_engine_detail::kNaN, oi_engine_detail::kNaN, oi_engine_detail::kNaN, oi_engine_detail::kNaN};     ///< OI at prev, 5m, 15m, open
        double oi_live = oi_engine_detail::kNaN, px_live = oi_engine_detail::kNaN;               ///< the feed since (NaN = no tick yet)
        double tick_doi = 0, tick_dp = 0;                  ///< the last tick that moved OI or price
        bool ticked = false;
        [[nodiscard]] double oi() const { return std::isfinite(oi_live) ? oi_live : oi_pass; }
        [[nodiscard]] double change(std::size_t w) const {
            const double a = oi(), b = ref[w];
            return std::isfinite(a) && std::isfinite(b) ? a - b : oi_engine_detail::kNaN;
        }
    };

    static QLabel* rich(QWidget* parent) {
        auto* l = new QLabel(parent);
        l->setWordWrap(true);
        l->setTextFormat(Qt::RichText);
        return l;
    }
    void add_leg(Leg&& L) {
        if (L.sym.isEmpty() || leg_of_.contains(L.sym)) return;
        leg_of_.insert(L.sym, static_cast<int>(legs_.size()));
        legs_.push_back(std::move(L));
    }
    [[nodiscard]] QString as_of() const { return e_.value(QStringLiteral("as_of")).toString(); }

    void paint_head() {
        using namespace oi_engine_detail;
        const QJsonObject oi = e_.value(QStringLiteral("oi")).toObject();
        const QJsonObject acc = oi.value(QStringLiteral("accumulation")).toObject();
        const QString st = s(acc, "state");
        const QColor c = st.startsWith(QLatin1String("bullish")) ? green() : st.startsWith(QLatin1String("bearish")) ? red() : grey();
        QString t = QStringLiteral("Near ATM, 15m (pass %1): %2 · bull %3 / bear %4 of the confident OI change · %5 confident of %6")
                        .arg(as_of(), span(c, QStringLiteral("<b>%1</b>").arg(st.toHtmlEscaped())), pct(d(acc, "bull")), pct(d(acc, "bear")))
                        .arg(acc.value(QStringLiteral("contracts")).toInt())
                        .arg(acc.value(QStringLiteral("contracts_known")).toInt());
        const QJsonObject sh = oi.value(QStringLiteral("shift")).toObject();
        if (!s(sh, "flag").isEmpty()) t += QStringLiteral("<br>") + span(amber(), s(sh, "flag").toHtmlEscaped());
        t += QStringLiteral("<br>Live: forward %1 · ATM %2 · PCR %3 over %4 strikes with both sides (ITM %5 · ATM %6 · OTM %7)")
                 .arg(num(fwd_live_, 1), num(atm_live_), num(pcr_live_.pcr, 2))
                 .arg(pcr_live_.strikes)
                 .arg(num(pcr_live_.itm, 2), num(pcr_live_.atm, 2), num(pcr_live_.otm, 2));
        oi_head_->setText(t);
    }

    void paint_contracts() {
        using namespace oi_engine_detail;
        if (e_.isEmpty()) return;
        const QString w = QLatin1String(kWindows[static_cast<std::size_t>(std::clamp(window_->currentIndex(), 0, 3))]);
        const QJsonArray cs = e_.value(QStringLiteral("oi")).toObject().value(QStringLiteral("contracts")).toArray();
        contracts_->setRowCount(static_cast<int>(cs.size()));
        for (int i = 0; i < cs.size(); ++i) {
            const QJsonObject c = cs[i].toObject();
            const QString sym = s(c, "sym");
            const bool put = s(c, "right") == QLatin1String("PE");
            const QJsonObject x = c.value(QStringLiteral("w")).toObject().value(w).toObject();
            const auto it = leg_of_.find(sym);
            const Leg* L = it != leg_of_.end() ? &legs_[static_cast<std::size_t>(it.value())] : nullptr;
            QString name = contract_name(c);
            QColor nc = plain();
            if (stale_.contains(sym)) {
                name += QStringLiteral(" · stale %1m").arg(num(stale_.value(sym), 0));
                nc = grey();
            } else if (missing_.contains(sym)) {
                name += QStringLiteral(" · no trade today");
                nc = grey();
            }
            live_set(contracts_, i, 0, name, nc);
            const QString b = L != nullptr && L->option ? bucket(L->strike, L->call, atm_live_, step_, band_) : QStringLiteral("—");
            live_set(contracts_, i, 1, b);
            live_set(contracts_, i, 2, L != nullptr ? units(L->oi()) : units(d(x, "oi")));
            live_set(contracts_, i, 3, L != nullptr && L->ticked ? units(L->tick_doi, true) : QStringLiteral("—"),
                     oi_detail::tone(L != nullptr && L->ticked ? L->tick_doi : oi_engine_detail::kNaN));
            for (std::size_t k = 0; k < kWindows.size(); ++k) {
                const double dv = L != nullptr ? L->change(k) : oi_engine_detail::kNaN;
                const bool nse = k == 3 && L != nullptr && L->open_nse && std::isfinite(dv);
                live_set(contracts_, i, 4 + static_cast<int>(k), units(dv, true) + (nse ? QStringLiteral("*") : QString()),
                         oi_detail::tone(dv));
            }
            const QString cl = s(x, "class");
            const bool certain = x.value(QStringLiteral("certain")).toBool();
            const QColor cc = certain ? oi_detail::build_tone(cl, put) : grey();
            live_set(contracts_, i, 8, cl == QLatin1String("flat") ? QString() : cl + (certain ? QString() : QStringLiteral("?")), cc);
            live_set(contracts_, i, 9, s(x, "side_from"));
            live_set(contracts_, i, 10, pct(d(x, "confidence")));
            live_set(contracts_, i, 11, signed_num(d(x, "z"), 1));
            const QString q = L != nullptr && L->ticked ? quadrant(L->tick_dp, L->tick_doi) : QString();
            live_set(contracts_, i, 12, q == QLatin1String("flat") ? QString() : q, oi_detail::build_tone(q, put));
            const QString why = s(x, "why") + (s(c, "last").isEmpty() ? QString() : QStringLiteral(" · last trade %1").arg(s(c, "last")));
            for (int col = 0; col < contracts_->columnCount(); ++col)
                if (auto* item = contracts_->item(i, col)) item->setToolTip(why);
        }
    }

    void paint_buckets() {
        using namespace oi_engine_detail;
        static const std::array<std::pair<const char*, bool>, 6> rows{
            {{"ITM", true}, {"ATM", true}, {"OTM", true}, {"ITM", false}, {"ATM", false}, {"OTM", false}}};
        const QJsonObject b15 = e_.value(QStringLiteral("oi")).toObject().value(QStringLiteral("buckets")).toObject()
                                    .value(QStringLiteral("15m")).toObject();
        buckets_->setRowCount(static_cast<int>(rows.size()));
        for (int i = 0; i < static_cast<int>(rows.size()); ++i) {
            const auto& [b, call] = rows[static_cast<std::size_t>(i)];
            double oi = 0;
            int n_oi = 0;
            std::array<double, 4> dsum{}, rsum{};
            std::array<int, 4> nd{};
            for (const auto& L : legs_) {
                if (!L.option || L.call != call || bucket(L.strike, L.call, atm_live_, step_, band_) != QLatin1String(b)) continue;
                if (std::isfinite(L.oi())) { oi += L.oi(); ++n_oi; }
                for (std::size_t k = 0; k < kWindows.size(); ++k)
                    if (std::isfinite(L.change(k))) { dsum[k] += L.change(k); rsum[k] += L.ref[k]; ++nd[k]; }
            }
            const QJsonObject p = b15.value(QStringLiteral("%1_%2").arg(QLatin1String(b), call ? QStringLiteral("CE") : QStringLiteral("PE"))).toObject();
            live_set(buckets_, i, 0, QStringLiteral("%1 %2").arg(QLatin1String(b), call ? QStringLiteral("calls") : QStringLiteral("puts")));
            live_set(buckets_, i, 1, n_oi > 0 ? units(oi) : QStringLiteral("—"));
            for (std::size_t k = 0; k < kWindows.size(); ++k) {
                const double dv = nd[k] > 0 ? dsum[k] : oi_engine_detail::kNaN;
                live_set(buckets_, i, 2 + static_cast<int>(k), units(dv, true), oi_detail::tone(dv));
            }
            const double dp = nd[2] > 0 && rsum[2] > 0 ? dsum[2] / rsum[2] : oi_engine_detail::kNaN;
            live_set(buckets_, i, 6, std::isfinite(dp) ? signed_num(100 * dp, 1) + QLatin1Char('%') : QStringLiteral("—"), oi_detail::tone(dp));
            live_set(buckets_, i, 7, units(d(p, "volume")));
            live_set(buckets_, i, 8, std::isfinite(d(p, "div")) ? signed_num(100 * d(p, "div"), 2) + QStringLiteral(" pts") : QStringLiteral("—"),
                     oi_detail::tone(d(p, "div")));
            live_set(buckets_, i, 9, signed_num(d(p, "obi"), 2), oi_detail::tone(d(p, "obi")));
            live_set(buckets_, i, 10, signed_num(d(p, "aggressor"), 2), oi_detail::tone(d(p, "aggressor")));
        }
    }

    void paint_flow() {
        using namespace oi_engine_detail;
        const QJsonObject fl = e_.value(QStringLiteral("flow")).toObject();
        const QString st = s(fl, "state");
        const QColor c = st == QLatin1String("aggressive buying") ? green() : st == QLatin1String("aggressive selling") ? red() : grey();
        QString t = QStringLiteral("Near future (pass %1): %2 · 5m volume median %3 · ATM calls trades buy−sell %4 · ATM puts %5")
                        .arg(as_of(), span(c, QStringLiteral("<b>%1</b>").arg(st.isEmpty() ? QStringLiteral("no future") : st.toHtmlEscaped())),
                             units(d(fl, "volume_median_5m")), signed_num(d(fl, "atm_calls_aggressor"), 2),
                             signed_num(d(fl, "atm_puts_aggressor"), 2));
        if (st == QLatin1String("no book or trade-side data"))
            t += QStringLiteral("<br>") + span(grey(), QStringLiteral("This pass had no depth_1m / flow_1m (the decoder writes them from "
                                                                     "2026-12-22): order flow is left out of the score, not counted as 0."));
        t += QStringLiteral("<br>") + span(grey(), QStringLiteral("Book = resting liquidity; trades = executed volume. A big bid that "
                                                                 "does not trade is not buying."));
        flow_head_->setText(t);
        flow_->setRowCount(0);
        for (const char* w : {"5m", "15m"}) {
            const QJsonObject x = fl.value(QLatin1String(w)).toObject();
            if (x.isEmpty()) continue;
            const int i = flow_->rowCount();
            flow_->setRowCount(i + 1);
            live_set(flow_, i, 0, QLatin1String(w));
            live_set(flow_, i, 1, signed_num(d(x, "dp"), 1), oi_detail::tone(d(x, "dp")));
            live_set(flow_, i, 2, units(d(x, "volume")));
            live_set(flow_, i, 3, signed_num(d(x, "obi"), 2), oi_detail::tone(d(x, "obi")));
            live_set(flow_, i, 4, signed_num(d(x, "obi_touch"), 2), oi_detail::tone(d(x, "obi_touch")));
            live_set(flow_, i, 5, signed_num(d(x, "ofi"), 2), oi_detail::tone(d(x, "ofi")));
            live_set(flow_, i, 6, signed_num(d(x, "aggressor"), 2), oi_detail::tone(d(x, "aggressor")));
            live_set(flow_, i, 7, pct(d(x, "buy_share")));
            live_set(flow_, i, 8, units(d(x, "buy")));
            live_set(flow_, i, 9, units(d(x, "sell")));
        }
    }

    void paint_options() {
        using namespace oi_engine_detail;
        const QJsonObject dw = e_.value(QStringLiteral("dwoi")).toObject();
        const QJsonObject now = dw.value(QStringLiteral("now")).toObject();
        const QJsonObject m15 = dw.value(QStringLiteral("15m")).toObject();
        const QJsonObject gm = e_.value(QStringLiteral("gamma")).toObject();
        const QJsonObject par = e_.value(QStringLiteral("parity")).toObject();
        QStringList top;
        for (const auto& k : gm.value(QStringLiteral("top_strikes")).toArray()) top << num(k.toDouble(oi_engine_detail::kNaN));
        opt_head_->setText(
            QStringLiteral("Pass %1 · Delta-weighted OI (Black-76): calls %2 · puts %3 · net %4 · 15m: positions %5, delta drift %6 · "
                           "directional 15m %7 (inferred)<br>Dealer gamma: %8 index units per 1% move (top %9) %10<br>Forward %11 %12")
                .arg(as_of(), units(d(now, "calls"), true), units(d(now, "puts"), true), units(d(now, "net"), true),
                     units(d(m15, "from_positions"), true), units(d(m15, "from_market"), true), signed_num(d(dw, "directional_15m"), 2),
                     units(d(gm, "hedge_per_1pct"), true), top.join(QStringLiteral(", ")))
                .arg(span(grey(), QStringLiteral("(%1)").arg(s(gm, "note").toHtmlEscaped())), num(d(par, "forward"), 1),
                     span(grey(), QStringLiteral("(%1; strikes spread ±%2)")
                                      .arg(s(par, "forward_source").toHtmlEscaped(), num(d(par, "forward_spread"), 2)))));
        const QJsonObject pc = e_.value(QStringLiteral("pcr")).toObject();
        const QJsonObject pn = pc.value(QStringLiteral("now")).toObject();
        const std::vector<std::pair<QString, QString>> rows{
            {QStringLiteral("OI PCR, live"), QString()},
            {QStringLiteral("ITM / ATM / OTM, live"), QString()},
            {QStringLiteral("OI PCR at the pass"), num(d(pn, "pcr"), 2) + QStringLiteral(" (%1 strikes)").arg(pn.value(QStringLiteral("strikes")).toInt())},
            {QStringLiteral("Volume PCR today / 15m"), num(d(pn, "volume_pcr"), 2) + QStringLiteral(" / ") + num(d(pc, "volume_15m"), 2)},
            {QStringLiteral("Change 1m / 15m / open"), signed_num(d(pc, "change_prev"), 3) + QStringLiteral(" / ") + signed_num(d(pc, "change_15m"), 3)
                                                          + QStringLiteral(" / ") + signed_num(d(pc, "change_open"), 3)},
            {QStringLiteral("Percentile"), std::isfinite(d(pc, "percentile"))
                                               ? num(d(pc, "percentile"), 0) + QStringLiteral(" of %1 sessions").arg(pc.value(QStringLiteral("sessions")).toInt())
                                               : QStringLiteral("— (%1 sessions of history)").arg(pc.value(QStringLiteral("sessions")).toInt())},
            {QStringLiteral("Reading"), s(pc, "reading").isEmpty() ? QStringLiteral("—") : s(pc, "reading")},
        };
        pcr_->setRowCount(static_cast<int>(rows.size()) + (s(pc, "extreme").isEmpty() ? 0 : 1));
        for (int i = 0; i < static_cast<int>(rows.size()); ++i) {
            live_set(pcr_, i, 0, rows[static_cast<std::size_t>(i)].first);
            live_set(pcr_, i, 1, rows[static_cast<std::size_t>(i)].second);
        }
        if (!s(pc, "extreme").isEmpty()) {
            live_set(pcr_, static_cast<int>(rows.size()), 0, QStringLiteral("Extreme"));
            live_set(pcr_, static_cast<int>(rows.size()), 1, s(pc, "extreme"), amber());
        }
        // Strikes: PCR and parity, by strike.
        std::map<double, std::pair<double, QJsonObject>> by;
        for (const auto& x : pc.value(QStringLiteral("strikes")).toArray())
            by[d(x.toObject(), "strike")].first = d(x.toObject(), "pcr");
        for (const auto& x : par.value(QStringLiteral("strikes")).toArray()) {
            auto& e = by.try_emplace(d(x.toObject(), "strike"), oi_engine_detail::kNaN, QJsonObject{}).first->second;
            e.second = x.toObject();
        }
        QHash<QString, QString> why;
        for (const auto& x : par.value(QStringLiteral("flags")).toArray()) {
            QStringList w;
            for (const auto& y : x.toObject().value(QStringLiteral("why")).toArray()) w << y.toString();
            why.insert(num(d(x.toObject(), "strike")), w.join(QStringLiteral(", ")));
        }
        parity_->setRowCount(static_cast<int>(by.size()));
        int i = 0;
        for (const auto& [k, v] : by) {
            const bool flag = v.second.value(QStringLiteral("flag")).toBool();
            live_set(parity_, i, 0, num(k));
            live_set(parity_, i, 1, num(v.first, 2));
            live_set(parity_, i, 2, signed_num(d(v.second, "dev"), 2), flag ? red() : plain());
            live_set(parity_, i, 3, v.second.isEmpty() ? QStringLiteral("—") : QString::number(v.second.value(QStringLiteral("minutes")).toInt()));
            live_set(parity_, i, 4, flag ? QStringLiteral("off parity: ") + why.value(num(k)) : QString(), flag ? red() : plain());
            ++i;
        }
    }

    QLabel* oi_head_ = nullptr;
    QLabel* flow_head_ = nullptr;
    QLabel* opt_head_ = nullptr;
    QComboBox* window_ = nullptr;
    QTableWidget* contracts_ = nullptr;
    QTableWidget* buckets_ = nullptr;
    QTableWidget* flow_ = nullptr;
    QTableWidget* pcr_ = nullptr;
    QTableWidget* parity_ = nullptr;
    QJsonObject e_;
    std::vector<Leg> legs_;
    QHash<QString, int> leg_of_;
    QHash<QString, double> stale_;
    QSet<QString> missing_;
    QString fut_sym_;
    double step_ = oi_engine_detail::kNaN, fwd_pass_ = oi_engine_detail::kNaN, fut_pass_ = oi_engine_detail::kNaN, fwd_live_ = oi_engine_detail::kNaN, atm_live_ = oi_engine_detail::kNaN;
    int band_ = 1;
    oi_engine_detail::Pcr pcr_live_;
};

} // namespace altair::ui
