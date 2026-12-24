// desktop/oi_live_panel.hpp -- Market > OI Live (page 48), the only OI view. One page from
// data/live/oi_monitor/live.json (ops/linux/oi_live.py, every minute 09:15-15:31 IST from the recorder's
// tape, the trade ideas already at 09:14), top to bottom:
//   1. today's option-selling trade idea for NIFTY and BANKNIFTY, with its live result (oi_trade_card.hpp);
//   2. what the OI is used for, both indices: straddles, strangles, hedges, naked (oi_uses_table.hpp);
//   3. the market in three lines: spot and OI walls, the 30-minute direction call with its record
//      (research/oi/HYPOTHESES_LIVE.md), and who is doing what;
//   4. who holds what: each group's position, entry and Rs mark to market;
//   5. OI by strike.
// "Details" adds the rest: closed / booked and fresh / squared columns, intraday share, straddle rolls, and
// the engine's OI analysis, order flow and options analytics (oi_engine_view.hpp). Every group is inferred:
// OI is anonymous.
//
// TICK BY TICK BETWEEN PASSES. With the Terminal's price stream (set_stream) every tick moves
// what follows the feed: each trade idea's result, each strike's price, OI, OI change and fresh/squared
// units, the spot, each group's "now" and MTM, and the sellers' profit or loss of each use of the OI. The
// base is the feed as it stood when the monitor read the tape (live.json "as_of", from the ticks this tab
// kept), so a new pass lands where the ticks already were. Units, entries and closed positions move only
// with the passes. Reads a file and the stream; places nothing.
#pragma once

#include "live_market.hpp"
#include "oi_common.hpp"
#include "oi_engine_view.hpp"
#include "oi_trade_card.hpp"
#include "oi_uses_table.hpp"

#include <QComboBox>
#include <QDateTime>
#include <QFile>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QHash>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLocale>
#include <QPushButton>
#include <QSet>
#include <QSplitter>
#include <QTableWidget>
#include <QTimeZone>
#include <QTimer>
#include <QVBoxLayout>
#include <QWidget>

#include <algorithm>
#include <array>
#include <cmath>
#include <deque>
#include <functional>
#include <tuple>
#include <unordered_map>
#include <vector>

namespace altair::ui {

inline constexpr const char* kOiLiveJson = "data/live/oi_monitor/live.json";

namespace oi_live_detail {
/// "+13.4 cr", "-2.1 L": rupees in crore from 1 cr, else lakh.
inline QString rupees(const QJsonValue& v) {
    if (!v.isDouble()) return QStringLiteral("—");
    const double x = v.toDouble();
    const QString s = std::abs(x) >= 1e7 ? QString::number(x / 1e7, 'f', 1) + QStringLiteral(" cr")
                                         : QString::number(x / 1e5, 'f', 1) + QStringLiteral(" L");
    return (x > 0 ? QStringLiteral("+") : QString()) + s;
}
/// Units: "36.7 L" from a lakh, else with separators.
inline QString units(const QJsonValue& v) {
    if (!v.isDouble() || v.toDouble() <= 0) return QStringLiteral("—");
    const double x = v.toDouble();
    const QLocale en(QLocale::English);
    return x >= 1e5 ? en.toString(x / 1e5, 'f', 1) + QStringLiteral(" L") : en.toString(x, 'f', 0);
}
inline QString signed_units(const QJsonValue& v) {
    if (!v.isDouble()) return QStringLiteral("—");
    const double x = v.toDouble();
    const QLocale en(QLocale::English);
    const QString s = std::abs(x) >= 1e5 ? en.toString(x / 1e5, 'f', 1) + QStringLiteral(" L") : en.toString(x, 'f', 0);
    return (x > 0 ? QStringLiteral("+") : QString()) + s;
}
/// "49/51": fresh and squared shares of the volume (fresh - squared = OI change, fresh + squared = volume).
inline QString fs_share(const QJsonValue& fresh, const QJsonValue& squared) {
    const double f = fresh.toDouble(0), q = squared.toDouble(0);
    if (!(f + q > 0)) return QStringLiteral("—");
    const int a = static_cast<int>(std::lround(100 * f / (f + q)));
    return QString::number(a) + QLatin1Char('/') + QString::number(100 - a);
}
/// Units opened and units closed by a change of volume and OI (research/oi/live.py fresh_squared):
/// an OI move bigger than the volume (a late OI update) is all fresh or all squared.
inline std::pair<double, double> fresh_squared(double volume, double doi) {
    const double v = std::max(std::isfinite(volume) ? volume : 0.0, std::isfinite(doi) ? std::abs(doi) : 0.0);
    const double d = std::isfinite(doi) ? doi : 0.0;
    return {(v + d) / 2, (v - d) / 2};
}
/// "2026-12-21T14:52:05" (IST, as ops/linux/oi_live.py writes it) -> ms since the epoch; 0 if none.
inline qint64 ist_ms(const QString& s) {
    if (s.size() < 19) return 0;
    QDateTime t = QDateTime::fromString(s.left(19), Qt::ISODate);
    if (!t.isValid()) return 0;
    t.setTimeZone(QTimeZone(19800));
    return t.toMSecsSinceEpoch();
}
/// ms since the epoch -> "14:52:05" IST.
inline QString ist_clock(qint64 ms) {
    return QDateTime::fromMSecsSinceEpoch(ms, QTimeZone(19800)).toString(QStringLiteral("HH:mm:ss"));
}
inline QString pct(const QJsonValue& v) {
    return v.isDouble() ? QString::number(100 * v.toDouble(), 'f', 0) + QStringLiteral("%") : QStringLiteral("—");
}
inline QString call_text(const QJsonValue& d) {
    if (!d.isDouble()) return QStringLiteral("no call");
    const int x = d.toInt();
    if (x == 0) return QStringLiteral("no call");
    return QStringLiteral("<span style='color:%1'><b>%2</b></span>")
        .arg(QLatin1String(x > 0 ? theme_token::kUp : theme_token::kDown), x > 0 ? QStringLiteral("UP") : QStringLiteral("DOWN"));
}
} // namespace oi_live_detail

class OiLivePanel final : public QWidget {
public:
    explicit OiLivePanel(QString root, QWidget* parent = nullptr) : QWidget(parent), root_(std::move(root)) {
        setObjectName(QStringLiteral("oiLive"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(0, 6, 0, 0);
        // 1. Today's trade ideas, both indices.
        auto* ideas = new QHBoxLayout;
        for (std::size_t i = 0; i < kIndices.size(); ++i) {
            cards_[i] = new OiTradeCard(QLatin1String(kIndices[i]), this);
            ideas->addWidget(cards_[i], 1);
        }
        v->addLayout(ideas);
        // 2. What the OI is used for, both indices.
        uses_ = new OiUsesTable(kIndices, this);
        v->addWidget(uses_);
        // 3. The market of one index.
        auto* bar = new QHBoxLayout;
        index_ = new QComboBox(this);
        for (const char* u : kIndices) index_->addItem(QLatin1String(u));
        bar->addWidget(index_, 0, Qt::AlignTop);
        market_ = new QLabel(this);
        market_->setWordWrap(true);
        market_->setTextFormat(Qt::RichText);
        bar->addWidget(market_, 1);
        auto* right = new QVBoxLayout;
        details_ = new QPushButton(QStringLiteral("Details"), this);
        details_->setCheckable(true);
        details_->setToolTip(QStringLiteral("OI analysis, order flow, options analytics and every column"));
        right->addWidget(details_, 0, Qt::AlignRight);
        stamp_label_ = new QLabel(this);
        set_role(stamp_label_, QStringLiteral("note"));
        stamp_label_->setToolTip(QStringLiteral("live: the newest tick applied · groups: when the monitor last read the tape "
                                                "(who holds what moves with its passes)"));
        right->addWidget(stamp_label_, 0, Qt::AlignRight);
        bar->addLayout(right);
        v->addLayout(bar);
        // 4 and 5. Who holds what, and OI by strike.
        auto* split = new QSplitter(Qt::Vertical, this);
        groups_ = make_live_table(8, {QStringLiteral("Who (inferred)"), QStringLiteral("Units"), QStringLiteral("Entry"),
                                      QStringLiteral("Now"), QStringLiteral("MTM ₹"), QStringLiteral("Closed"),
                                      QStringLiteral("Realized ₹"), QStringLiteral("Where")},
                                  split);
        groups_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        groups_->setToolTip(QStringLiteral("Writers/buyers: new OI by its trades, sold into the bid / bought at the ask. Closed: units the group closed today "
                                           "(OI that fell), Realized: what that booked. Red = losing (trapped). "
                                           "Now and MTM move every tick."));
        split->addWidget(groups_);
        strikes_ = make_live_table(15, {QStringLiteral("CE 15m"), QStringLiteral("CE today"), QStringLiteral("CE fresh/sq"),
                                        QStringLiteral("CE ΔOI"), QStringLiteral("CE OI"), QStringLiteral("CE avg"),
                                        QStringLiteral("CE now"), QStringLiteral("Strike"), QStringLiteral("PE now"),
                                        QStringLiteral("PE avg"), QStringLiteral("PE OI"), QStringLiteral("PE ΔOI"),
                                        QStringLiteral("PE fresh/sq"), QStringLiteral("PE today"), QStringLiteral("PE 15m")},
                                   split);
        strikes_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        strikes_->setToolTip(QStringLiteral("OI in red = its writers are losing. fresh/sq = units opened / closed in the 15 min to the "
                                            "monitor's last pass, plus every tick since; avg = average entry of all open OI "
                                            "(writers' price)"));
        split->addWidget(strikes_);
        // Details, off until asked for.
        more_ = new QWidget(split);
        auto* ml = new QVBoxLayout(more_);
        ml->setContentsMargins(0, 4, 0, 0);
        detail_ = new QLabel(more_);
        detail_->setWordWrap(true);
        detail_->setTextFormat(Qt::RichText);
        ml->addWidget(detail_);
        engine_ = new OiEngineView(more_);
        ml->addWidget(engine_, 1);
        split->addWidget(more_);
        split->setStretchFactor(0, 35);
        split->setStretchFactor(1, 40);
        split->setStretchFactor(2, 45);
        v->addWidget(split, 1);
        status_ = new QLabel(this);
        status_->setWordWrap(true);
        set_role(status_, QStringLiteral("faint"));
        v->addWidget(status_);
        QObject::connect(details_, &QPushButton::toggled, this, [this](bool on) { show_details(on); });
        show_details(false);
        QObject::connect(index_, &QComboBox::currentIndexChanged, this, [this] { show_index(); });
        timer_.setInterval(2000);
        QObject::connect(&timer_, &QTimer::timeout, this, [this] { if (isVisible()) refresh(); });
        timer_.start();
        refresh();
    }

    /// The live feed (the Terminal's price stream): every tick moves the numbers that follow the
    /// price between the monitor's passes. Without it the tab shows the file alone.
    void set_stream(const PriceClient* client) {
        if (client == nullptr) return;
        set_price_source([client](quint32 t) { return client->price(t); });
        QObject::connect(client, &PriceClient::priceUpdated, this, [this](unsigned t) { tick(t); });
    }
    /// Tests: the feed's latest state by token, and the clock (ms since the epoch).
    void set_price_source(std::function<const LivePrice*(quint32)> f) {
        price_of_ = std::move(f);
        show_index();
    }
    void set_clock(std::function<qint64()> f) {
        clock_ = std::move(f);
        show_index();
    }

    /// One feed update: kept as the base for the next pass, on screen within 200 ms.
    void tick(quint32 token) {
        const LivePrice* p = live_price(token);
        if (p == nullptr) return;
        const qint64 now = clock();
        const qint64 vol = p->has_volume ? p->volume : -1, oi = p->has_oi ? p->oi : -1;
        auto& h = hist_[token];
        if (h.empty() || h.back().vol != vol || h.back().oi != oi) h.push_back({now, vol, oi});
        // Ten minutes is far behind the slowest pass; the newest older sample stays as a base.
        while (h.size() > 1 && h[1].ms < now - 10 * 60 * 1000) h.pop_front();
        if (!watched_.contains(token)) return;
        last_tick_ms_ = now;
        if (paint_pending_) return;
        paint_pending_ = true;
        QTimer::singleShot(200, this, [this] { paint_ticks(false); });
    }
    /// Tests: paint the ticks now, shown or not.
    void flush_ticks() { paint_ticks(true); }
    /// True while ticks are moving the tab (one in the last 30 s).
    [[nodiscard]] bool ticking() const { return last_paint_ms_ > 0 && clock() - last_paint_ms_ < 30000; }

    void refresh() {
        const QString path = root_ + QLatin1Char('/') + QLatin1String(kOiLiveJson);
        const QFileInfo fi(path);
        const qint64 stamp = fi.exists() ? fi.lastModified().toMSecsSinceEpoch() + fi.size() : 0;
        if (stamp != stamp_) {
            stamp_ = stamp;
            QFile f(path);
            doc_ = {};
            if (f.open(QIODevice::ReadOnly)) doc_ = QJsonDocument::fromJson(f.readAll()).object();
            show_index();
        } else if (shown_on_ != today()) {
            show_index();   // past midnight: yesterday's idea says which day it is from
        }
        if (doc_.isEmpty()) {
            stamp_label_->setText(QStringLiteral("not running yet (ops/linux/oi_live.py)"));
        } else if (!ticking()) {
            const qint64 age = fi.lastModified().secsTo(QDateTime::currentDateTime());
            stamp_label_->setText(doc_.value(QStringLiteral("day")).toString() + QStringLiteral(" · updated ")
                                  + (age < 120 ? QString::number(std::max<qint64>(age, 0)) + QStringLiteral(" s ago")
                                               : QString::number(age / 60) + QStringLiteral(" min ago")));
        }
    }

    [[nodiscard]] QTableWidget* groups() const noexcept { return groups_; }
    [[nodiscard]] OiEngineView* engine() const noexcept { return engine_; }
    [[nodiscard]] QTableWidget* strikes() const noexcept { return strikes_; }
    [[nodiscard]] const OiTradeCard* card(int i) const { return cards_[static_cast<std::size_t>(i)]; }
    [[nodiscard]] const OiUsesTable* uses() const noexcept { return uses_; }
    [[nodiscard]] QString market() const { return market_->text(); }
    [[nodiscard]] QString detail() const { return detail_->text(); }
    /// Details on: every column and the engine's sections.
    void set_details(bool on) { details_->setChecked(on); }
    [[nodiscard]] QString stamp() const { return stamp_label_->text(); }
    void set_index(const QString& name) { index_->setCurrentText(name); }

protected:
    void showEvent(QShowEvent* e) override {
        QWidget::showEvent(e);
        paint_ticks(false);
        QTimer::singleShot(0, this, [this] { centre_atm(); });   // once the table has its size
    }

private:
    static constexpr std::array<const char*, 2> kIndices{"NIFTY", "BANKNIFTY"};
    struct TickSample { qint64 ms = 0, vol = -1, oi = -1; };
    /// One contract on screen: what the file said at the pass, and the feed at the pass.
    struct TickLeg {
        quint32 token = 0;
        int row = -1;              ///< strikes row; -1 = the future
        bool call = true;
        double oi = NAN, doi = NAN, fresh15 = 0, squared15 = 0, avg = NAN;
        qint64 base_vol = -1, base_oi = -1;
        double dfresh = 0, dsquared = 0;
    };
    struct TickGroup {
        int row = 0;
        QString name;
        double mtm = 0, now = NAN;
        std::vector<std::tuple<quint32, double, double>> d;   ///< token, MTM per rupee, weight in now
    };

    [[nodiscard]] qint64 clock() const { return clock_ ? clock_() : QDateTime::currentMSecsSinceEpoch(); }
    [[nodiscard]] QDate today() const { return QDateTime::fromMSecsSinceEpoch(clock(), QTimeZone(19800)).date(); }

    void show_details(bool on) {
        more_->setVisible(on);
        for (int c : {5, 6}) groups_->setColumnHidden(c, !on);              // closed, realized
        for (int c : {1, 2, 5, 9, 12, 13}) strikes_->setColumnHidden(c, !on);   // today's build-up, fresh/sq, average entry
        if (on) paint_ticks(false);
    }
    /// The feed's state for a token: never a simulated or replayed one.
    [[nodiscard]] const LivePrice* live_price(quint32 token) const {
        const LivePrice* p = price_of_ ? price_of_(token) : nullptr;
        return p != nullptr && !p->simulated && !p->replay ? p : nullptr;
    }

    /// The market in three lines: spot and OI walls, the 30-minute call, who is doing what.
    [[nodiscard]] QString market_text(const QJsonObject& s) const {
        using namespace oi_detail;
        using namespace oi_live_detail;
        if (doc_.value(QStringLiteral("pre_open")).toBool()) return QStringLiteral("The market's numbers start at 09:15.");
        const double spot = s.value(QStringLiteral("spot")).toDouble(NAN);
        const double first = s.value(QStringLiteral("spot_open")).toDouble(NAN);
        const double chg = std::isfinite(spot) && std::isfinite(first) && first > 0 ? 100 * (spot / first - 1) : NAN;
        QString t;
        if (const QString w = engine_->warning(); !w.isEmpty())
            t = QStringLiteral("<span style='color:%1'><b>%2</b></span><br>").arg(QLatin1String(theme_token::kDown), w.toHtmlEscaped());
        t += QStringLiteral("%1 · Spot <b>%2</b> <span style='color:%3'>%4</span> · Support %5 · Resistance %6 · PCR %7")
                 .arg(s.value(QStringLiteral("time")).toString(), num(s.value(QStringLiteral("spot")), 1), tone(chg).name(),
                      std::isfinite(chg) ? (chg > 0 ? QStringLiteral("+") : QString()) + QString::number(chg, 'f', 2) + QStringLiteral("%")
                                         : QString(),
                      num(s.value(QStringLiteral("put_wall"))), num(s.value(QStringLiteral("call_wall"))),
                      num(s.value(QStringLiteral("pcr")), 2));
        if (s.value(QStringLiteral("trapped_rs")).toDouble() > 0)
            t += QStringLiteral(" · <span style='color:%1'>Trapped %2</span>")
                     .arg(QLatin1String(theme_token::kDown), rupees(QJsonValue(-s.value(QStringLiteral("trapped_rs")).toDouble())));
        const QJsonObject fc = s.value(QStringLiteral("forecast")).toObject();
        const QJsonObject lv = fc.value(QStringLiteral("live")).toObject().value(QStringLiteral("today")).toObject();
        const QJsonObject ts = fc.value(QStringLiteral("tested")).toObject();
        t += QStringLiteral("<br>Next 30 min: %1").arg(call_text(fc.value(QStringLiteral("D"))));
        if (lv.value(QStringLiteral("n")).toInt() > 0)
            t += QStringLiteral(" · today %1/%2 right").arg(lv.value(QStringLiteral("hits")).toInt()).arg(lv.value(QStringLiteral("n")).toInt());
        if (!ts.isEmpty())
            t += QStringLiteral(" · %1 right over %2 days%3")
                     .arg(pct(ts.value(QStringLiteral("hit"))))
                     .arg(ts.value(QStringLiteral("days")).toInt())
                     .arg(ts.value(QStringLiteral("passes")).toBool() ? QString() : QStringLiteral(", no proven edge"));
        const QString rd = s.value(QStringLiteral("reading")).toString();
        if (!rd.isEmpty()) t += QStringLiteral("<br>") + QString(rd.left(1).toUpper() + rd.mid(1)).toHtmlEscaped();
        return t;
    }

    /// Details: the numbers behind the page, one line each.
    [[nodiscard]] QString detail_text(const QJsonObject& s) const {
        using namespace oi_detail;
        using namespace oi_live_detail;
        const QJsonObject fut = s.value(QStringLiteral("future")).toObject();
        const QString b = fut.value(QStringLiteral("build")).toString(QStringLiteral("—"));
        const QString b15 = fut.value(QStringLiteral("build_15m")).toString(QStringLiteral("—"));
        QStringList l1{QStringLiteral("Future <span style='color:%1'>%2</span> (15m <span style='color:%3'>%4</span>)")
                           .arg(build_tone(b).name(), b, build_tone(b15).name(), b15),
                       QStringLiteral("PCR at the open %1 · Max pain %2").arg(num(s.value(QStringLiteral("pcr_open")), 2), num(s.value(QStringLiteral("max_pain"))))};
        const QJsonObject st = s.value(QStringLiteral("straddle")).toObject();
        const QJsonArray rolls = st.value(QStringLiteral("rolls")).toArray();
        if (st.value(QStringLiteral("centre")).isDouble()) {
            const QJsonValue now_at = st.value(QStringLiteral("latest"));
            l1 << (now_at.isDouble() && now_at.toDouble() != st.value(QStringLiteral("centre")).toDouble()
                       ? QStringLiteral("Straddle sellers: most at %1, now writing %2").arg(num(st.value(QStringLiteral("centre"))), num(now_at))
                       : QStringLiteral("Straddle sellers at %1").arg(num(st.value(QStringLiteral("centre")))));
        }
        if (!rolls.isEmpty()) {
            const QJsonObject r = rolls.last().toObject();
            l1 << QStringLiteral("rolled %1→%2 at %3 (%4 rolls today)")
                      .arg(num(r.value(QStringLiteral("from"))), num(r.value(QStringLiteral("to"))), r.value(QStringLiteral("time")).toString())
                      .arg(rolls.size());
        }
        const QJsonObject in = s.value(QStringLiteral("intraday")).toObject();
        l1 << QStringLiteral("Intraday: options %1 (15m %2), futures %3")
                  .arg(pct(in.value(QStringLiteral("options_day"))), pct(in.value(QStringLiteral("options_15m"))),
                       pct(in.value(QStringLiteral("futures_day"))));
        QStringList out{l1.join(QStringLiteral(" · "))};
        const QJsonObject fl = s.value(QStringLiteral("flows")).toObject();
        if (!fl.isEmpty()) {
            const auto share = [&](const char* seg, bool m15) {
                const QJsonObject o = fl.value(QLatin1String(seg)).toObject();
                return m15 ? fs_share(o.value(QStringLiteral("fresh_15m")), o.value(QStringLiteral("squared_15m")))
                           : fs_share(o.value(QStringLiteral("fresh")), o.value(QStringLiteral("squared")));
            };
            out << QStringLiteral("Fresh/squared 15m: calls %1 · puts %2 · futures %3 (today %4 · %5 · %6)")
                       .arg(share("calls", true), share("puts", true), share("futures", true), share("calls", false),
                            share("puts", false), share("futures", false));
        }
        if (const QString e = engine_->snapshot_text(); !e.isEmpty()) out << e;
        return out.join(QStringLiteral("<br>"));
    }

    void show_index() {
        using namespace oi_detail;
        using namespace oi_live_detail;
        QJsonObject s;
        for (const auto& x : doc_.value(QStringLiteral("indices")).toArray())
            if (x.toObject().value(QStringLiteral("symbol")).toString() == index_->currentText()) s = x.toObject();
        cur_ = s;
        legs_.clear();
        tgroups_.clear();
        watched_.clear();
        eng_tok_.clear();
        card_tok_.clear();
        uses_tok_.clear();
        shown_on_ = today();
        status_->setText(doc_.isEmpty() ? QString()
                                        : QStringLiteral("Who holds what is inferred from OI, volume and IV. Trade ideas are paper: nothing is ordered."));
        for (std::size_t i = 0; i < kIndices.size(); ++i) {
            QJsonObject x;
            for (const auto& o : doc_.value(QStringLiteral("indices")).toArray())
                if (o.toObject().value(QStringLiteral("symbol")).toString() == QLatin1String(kIndices[i])) x = o.toObject();
            cards_[i]->set_trade(x.value(QStringLiteral("trade")).toObject(), doc_.value(QStringLiteral("day")).toString(), shown_on_);
            uses_->set_uses(i, x.value(QStringLiteral("uses")).toObject(), x.value(QStringLiteral("px")).toObject());
        }
        engine_->set_engine(s.value(QStringLiteral("engine")).toObject());
        if (s.isEmpty()) {
            market_->setText(QStringLiteral("—"));
            detail_->clear();
            groups_->setRowCount(0);
            strikes_->setRowCount(0);
            return;
        }
        market_->setText(market_text(s));
        detail_->setText(detail_text(s));
        // Groups with something open.
        const QJsonArray gs = s.value(QStringLiteral("groups")).toArray();
        QList<QJsonObject> rows;
        for (const auto& g : gs)
            if (g.toObject().value(QStringLiteral("units")).toDouble() > 0 || g.toObject().value(QStringLiteral("closed")).toDouble() > 0)
                rows << g.toObject();
        groups_->setRowCount(static_cast<int>(rows.size()));
        const QColor red = bad(), plain = oi_detail::plain();
        for (int i = 0; i < rows.size(); ++i) {
            const QJsonObject g = rows[i];
            const double m = g.value(QStringLiteral("mtm")).toDouble(NAN);
            QStringList where;
            for (const auto& w : g.value(QStringLiteral("where")).toArray()) {
                const QJsonValue k = w.toObject().value(QStringLiteral("strike"));
                where << (k.isString() ? k.toString() : num(k));
            }
            live_set(groups_, i, 0, g.value(QStringLiteral("name")).toString(), m < 0 ? red : plain);
            live_set(groups_, i, 1, units(g.value(QStringLiteral("units"))));
            live_set(groups_, i, 2, num(g.value(QStringLiteral("entry")), 1));
            live_set(groups_, i, 3, num(g.value(QStringLiteral("now")), 1));
            live_set(groups_, i, 4, rupees(g.value(QStringLiteral("mtm"))), tone(m));
            live_set(groups_, i, 5, units(g.value(QStringLiteral("closed"))));
            const QJsonValue rz = g.value(QStringLiteral("realized"));
            live_set(groups_, i, 6, g.value(QStringLiteral("closed")).toDouble() > 0 ? rupees(rz) : QStringLiteral("—"),
                     tone(rz.toDouble(NAN)));
            live_set(groups_, i, 7, where.join(QStringLiteral(" · ")));
            for (int c : {0, 7}) groups_->item(i, c)->setTextAlignment(Qt::AlignLeft | Qt::AlignVCenter);
        }
        // Strikes, ATM marked.
        const QJsonArray ks = s.value(QStringLiteral("strikes")).toArray();
        const double atm = s.value(QStringLiteral("atm")).toDouble(NAN);
        atm_row_ = -1;
        strikes_->setRowCount(static_cast<int>(ks.size()));
        for (int i = 0; i < ks.size(); ++i) {
            const QJsonObject r = ks[i].toObject();
            const auto side = [&](const char* sd, int c15, int cday, int cfs, int cdoi, int coi, int cavg, int cnow) {
                const QString k = QLatin1String(sd);
                const QString b15 = r.value(QStringLiteral("build15_") + k).toString();
                const QString bd = r.value(QStringLiteral("build_") + k).toString();
                const bool put = k == QLatin1String("pe");          // put classes lean the other way for the index
                live_set(strikes_, i, c15, b15 == QLatin1String("flat") ? QString() : b15, build_tone(b15, put));
                live_set(strikes_, i, cday, bd == QLatin1String("flat") ? QString() : bd, build_tone(bd, put));
                const QJsonValue fr = r.value(QStringLiteral("fresh15_") + k), sq = r.value(QStringLiteral("squared15_") + k);
                live_set(strikes_, i, cfs, fr.isDouble() || sq.isDouble() ? QString(units(fr) + QLatin1Char('/') + units(sq)) : QString(),
                         tone(fr.toDouble(0) - sq.toDouble(0)));
                live_set(strikes_, i, cdoi, signed_units(r.value(QStringLiteral("doi_") + k)),
                         tone(r.value(QStringLiteral("doi_") + k).toDouble(NAN)));
                const QColor under = r.value(QStringLiteral("under_") + k).toBool() ? red : plain;
                live_set(strikes_, i, coi, units(r.value(QStringLiteral("oi_") + k)), under);
                live_set(strikes_, i, cavg, num(r.value(QStringLiteral("avg_") + k), 1), under);
                live_set(strikes_, i, cnow, num(r.value(QStringLiteral("price_") + k), 1));
            };
            side("ce", 0, 1, 2, 3, 4, 5, 6);
            if (std::isfinite(atm) && std::abs(r.value(QStringLiteral("strike")).toDouble() - atm) < 1e-6) atm_row_ = i;
            live_set(strikes_, i, 7, (atm_row_ == i ? QStringLiteral("▶ ") : QString()) + num(r.value(QStringLiteral("strike"))));
            side("pe", 14, 13, 12, 11, 10, 9, 8);
        }
        atm_at_ = index_->currentText() + QString::number(atm);
        centre_atm();
        arm_ticks(s, rows, ks);
        paint_ticks(false);
    }

    /// The ATM strike in the middle of its table, once for each index and ATM: the scroll is the user's after that.
    void centre_atm() {
        if (atm_row_ < 0 || centred_ == atm_at_ || !isVisible()) return;
        centred_ = atm_at_;
        strikes_->scrollToItem(strikes_->item(atm_row_, 7), QAbstractItemView::PositionAtCenter);
    }

    /// The contracts on screen, by feed token (data/live/universe.csv), with the feed as it stood
    /// when the monitor read the tape: the ticks this tab kept, else the first tick from now.
    void arm_ticks(const QJsonObject& s, const QList<QJsonObject>& rows, const QJsonArray& ks) {
        using namespace oi_live_detail;
        if (!price_of_) return;
        const qint64 as_of = ist_ms(doc_.value(QStringLiteral("as_of")).toString());
        if (as_of == 0) return;   // a replay, or a monitor from before the ticks
        const QString upath = root_ + QStringLiteral("/data/live/universe.csv");
        const QFileInfo ui(upath);
        const qint64 ustamp = ui.exists() ? ui.lastModified().toMSecsSinceEpoch() + ui.size() : 0;
        if (ustamp != universe_stamp_) {
            universe_stamp_ = ustamp;
            token_of_.clear();
            for (const auto& r : load_live_universe(upath)) token_of_.insert(r.fyers, r.token);
        }
        const auto base = [&](TickLeg& L) {
            const auto it = hist_.find(L.token);
            if (it == hist_.end()) return;
            for (auto j = it->second.rbegin(); j != it->second.rend(); ++j)
                if (j->ms <= as_of) { L.base_vol = j->vol; L.base_oi = j->oi; return; }
        };
        const auto leg = [&](const QString& sym, int row, bool call, const QJsonObject& r, const QString& k) {
            const quint32 t = token_of_.value(sym, 0u);
            if (t == 0) return;
            TickLeg L;
            L.token = t;
            L.row = row;
            L.call = call;
            L.oi = r.value(QStringLiteral("oi") + k).toDouble(NAN);
            L.doi = r.value(QStringLiteral("doi") + k).toDouble(NAN);
            L.fresh15 = r.value(QStringLiteral("fresh15") + k).toDouble(0);
            L.squared15 = r.value(QStringLiteral("squared15") + k).toDouble(0);
            L.avg = r.value(QStringLiteral("avg") + k).toDouble(NAN);
            base(L);
            legs_.push_back(L);
            watched_.insert(t);
        };
        for (int i = 0; i < ks.size(); ++i) {
            const QJsonObject r = ks[i].toObject();
            leg(r.value(QStringLiteral("sym_ce")).toString(), i, true, r, QStringLiteral("_ce"));
            leg(r.value(QStringLiteral("sym_pe")).toString(), i, false, r, QStringLiteral("_pe"));
        }
        const QJsonObject fut = s.value(QStringLiteral("future")).toObject();
        leg(fut.value(QStringLiteral("fyers")).toString(), -1, true, fut, QString());
        spot_token_ = token_of_.value(s.value(QStringLiteral("spot_fyers")).toString(), 0u);
        if (spot_token_ != 0) watched_.insert(spot_token_);
        for (const QString& sym : engine_->symbols())
            if (const quint32 t = token_of_.value(sym, 0u); t != 0) {
                eng_tok_.insert(t, sym);
                watched_.insert(t);
            }
        for (std::size_t i = 0; i < cards_.size(); ++i)
            for (const QString& sym : cards_[i]->symbols())
                if (const quint32 t = token_of_.value(sym, 0u); t != 0) {
                    card_tok_.insert(t, {i, sym});
                    watched_.insert(t);
                }
        for (const QString& sym : uses_->symbols())
            if (const quint32 t = token_of_.value(sym, 0u); t != 0) {
                uses_tok_.insert(t, sym);
                watched_.insert(t);
            }
        px_.clear();
        const QJsonObject px = s.value(QStringLiteral("px")).toObject();
        for (auto it = px.begin(); it != px.end(); ++it)
            if (const quint32 t = token_of_.value(it.key(), 0u); t != 0) px_.insert(t, it.value().toDouble());
        for (int i = 0; i < rows.size(); ++i) {
            const QJsonObject g = rows[i];
            TickGroup G;
            G.row = i;
            G.name = g.value(QStringLiteral("name")).toString();
            G.mtm = g.value(QStringLiteral("mtm")).toDouble(0);
            G.now = g.value(QStringLiteral("now")).toDouble(NAN);
            const QJsonObject d = g.value(QStringLiteral("d")).toObject();
            for (auto it = d.begin(); it != d.end(); ++it) {
                const quint32 t = token_of_.value(it.key(), 0u);
                const QJsonArray kw = it.value().toArray();
                if (t == 0 || kw.size() < 2 || !px_.contains(t)) continue;
                G.d.emplace_back(t, kw[0].toDouble(), kw[1].toDouble());
                watched_.insert(t);
            }
            if (!G.d.empty()) tgroups_.push_back(std::move(G));
        }
    }

    /// Every contract's change since the monitor's pass, on screen.
    void paint_ticks(bool force) {
        using namespace oi_detail;
        using namespace oi_live_detail;
        paint_pending_ = false;
        if ((!force && !isVisible()) || (legs_.empty() && eng_tok_.isEmpty() && card_tok_.isEmpty() && uses_tok_.isEmpty()) || cur_.isEmpty())
            return;
        const QColor red = bad(), plain = oi_detail::plain();
        double cf = 0, cq = 0, pf = 0, pq = 0, ff = 0, fq = 0;   // since the pass: calls, puts, future
        std::int64_t newest = 0;
        for (auto it = card_tok_.cbegin(); it != card_tok_.cend(); ++it) {
            const LivePrice* p = live_price(it.key());
            if (p == nullptr || p->last_paise <= 0) continue;
            newest = std::max(newest, p->exchange_ts_ns);
            cards_[it.value().first]->live(it.value().second, static_cast<double>(p->last_paise) / 100.0);
        }
        for (OiTradeCard* c : cards_) c->paint();
        for (auto it = uses_tok_.cbegin(); it != uses_tok_.cend(); ++it)
            if (const LivePrice* p = live_price(it.key()); p != nullptr && p->last_paise > 0)
                uses_->live(it.value(), static_cast<double>(p->last_paise) / 100.0);
        uses_->paint();
        for (auto& L : legs_) {
            const LivePrice* p = live_price(L.token);
            if (p == nullptr) continue;
            newest = std::max(newest, p->exchange_ts_ns);
            const qint64 vol = p->has_volume ? p->volume : -1, oi = p->has_oi ? p->oi : -1;
            if (L.base_vol < 0) L.base_vol = vol;   // no tick kept from before the pass: count from now
            if (L.base_oi < 0) L.base_oi = oi;
            const double dv = vol >= 0 && L.base_vol >= 0 ? static_cast<double>(std::max<qint64>(vol - L.base_vol, 0)) : 0.0;
            const double doi = oi >= 0 && L.base_oi >= 0 ? static_cast<double>(oi - L.base_oi) : 0.0;
            std::tie(L.dfresh, L.dsquared) = fresh_squared(dv, doi);
            if (L.row < 0) { ff += L.dfresh; fq += L.dsquared; continue; }
            (L.call ? cf : pf) += L.dfresh;
            (L.call ? cq : pq) += L.dsquared;
            const int c_fs = L.call ? 2 : 12, c_doi = L.call ? 3 : 11, c_oi = L.call ? 4 : 10, c_avg = L.call ? 5 : 9,
                      c_now = L.call ? 6 : 8;
            if (oi >= 0 && std::isfinite(L.oi)) {
                live_set(strikes_, L.row, c_oi, units(QJsonValue(static_cast<double>(oi))));
                const double d = L.doi + (static_cast<double>(oi) - L.oi);
                live_set(strikes_, L.row, c_doi, signed_units(QJsonValue(d)), tone(d));
            }
            const double f = L.fresh15 + L.dfresh, q = L.squared15 + L.dsquared;
            live_set(strikes_, L.row, c_fs, units(QJsonValue(f)) + QLatin1Char('/') + units(QJsonValue(q)), tone(f - q));
            if (p->last_paise > 0) {
                const double px = static_cast<double>(p->last_paise) / 100.0;
                live_set(strikes_, L.row, c_now, num(QJsonValue(px), 1));
                const QColor under = std::isfinite(L.avg) && px > L.avg ? red : plain;
                live_set(strikes_, L.row, c_avg, num(QJsonValue(L.avg), 1), under);
                if (auto* item = strikes_->item(L.row, c_oi)) item->setForeground(under);
            }
        }
        // The engine's OI analysis: every followed contract's OI and price from the feed.
        for (auto it = eng_tok_.cbegin(); it != eng_tok_.cend(); ++it) {
            const LivePrice* p = live_price(it.key());
            if (p == nullptr) continue;
            newest = std::max(newest, p->exchange_ts_ns);
            engine_->live(it.value(), p->has_oi ? static_cast<double>(p->oi) : oi_engine_detail::kNaN,
                          p->last_paise > 0 ? static_cast<double>(p->last_paise) / 100.0 : oi_engine_detail::kNaN);
        }
        if (details_->isChecked()) engine_->paint_live();
        for (const auto& G : tgroups_) {
            double m = G.mtm, n = G.now;
            for (const auto& [t, k, w] : G.d) {
                const LivePrice* p = live_price(t);
                if (p == nullptr || p->last_paise <= 0) continue;
                const double dp = static_cast<double>(p->last_paise) / 100.0 - px_.value(t);
                m += k * dp;
                n += w * dp;
            }
            live_set(groups_, G.row, 0, G.name, m < 0 ? red : plain);
            if (std::isfinite(n)) live_set(groups_, G.row, 3, num(QJsonValue(n), 1));
            live_set(groups_, G.row, 4, rupees(QJsonValue(m)), tone(m));
        }
        QJsonObject s = cur_;
        if (const LivePrice* p = spot_token_ != 0 ? live_price(spot_token_) : nullptr; p != nullptr && p->last_paise > 0) {
            s.insert(QStringLiteral("spot"), static_cast<double>(p->last_paise) / 100.0);
            newest = std::max(newest, p->exchange_ts_ns);
        }
        QJsonObject fl = s.value(QStringLiteral("flows")).toObject();
        const auto add = [&fl](const char* seg, double f, double q) {
            QJsonObject o = fl.value(QLatin1String(seg)).toObject();
            if (o.isEmpty()) return;
            for (const auto& [k, x] : {std::pair{"fresh", f}, std::pair{"squared", q}, std::pair{"fresh_15m", f}, std::pair{"squared_15m", q}})
                o.insert(QLatin1String(k), o.value(QLatin1String(k)).toDouble(0) + x);
            fl.insert(QLatin1String(seg), o);
        };
        add("calls", cf, cq);
        add("puts", pf, pq);
        add("futures", ff, fq);
        s.insert(QStringLiteral("flows"), fl);
        market_->setText(market_text(s));
        if (details_->isChecked()) detail_->setText(detail_text(s));
        if (newest > 0 || last_tick_ms_ > 0) {
            last_paint_ms_ = clock();
            const qint64 as_of = ist_ms(doc_.value(QStringLiteral("as_of")).toString());
            // The exchange's time of the newest tick; this machine's when the feed sends none.
            stamp_label_->setText(doc_.value(QStringLiteral("day")).toString() + QStringLiteral(" · live ")
                                  + ist_clock(newest > 0 ? newest / 1'000'000 : last_tick_ms_) + QStringLiteral(" · groups ")
                                  + ist_clock(as_of));
        }
    }

    QString root_;
    std::array<OiTradeCard*, kIndices.size()> cards_{};
    OiUsesTable* uses_ = nullptr;
    QComboBox* index_ = nullptr;
    QPushButton* details_ = nullptr;
    QLabel* stamp_label_ = nullptr;
    QLabel* market_ = nullptr;
    QLabel* status_ = nullptr;
    QWidget* more_ = nullptr;   ///< Details: detail_ and engine_
    QLabel* detail_ = nullptr;
    QTableWidget* groups_ = nullptr;
    QTableWidget* strikes_ = nullptr;
    int atm_row_ = -1;
    QString atm_at_, centred_;   ///< the index and ATM on screen, and the ones last scrolled to
    OiEngineView* engine_ = nullptr;
    QJsonObject doc_;
    QJsonObject cur_;           ///< the index on screen, as the file has it
    qint64 stamp_ = -1;
    QDate shown_on_;            ///< the day the page was last drawn on
    QTimer timer_;
    // Ticks between passes.
    std::function<const LivePrice*(quint32)> price_of_;
    std::function<qint64()> clock_;
    std::unordered_map<quint32, std::deque<TickSample>> hist_;
    QHash<QString, quint32> token_of_;
    qint64 universe_stamp_ = -1;
    std::vector<TickLeg> legs_;
    std::vector<TickGroup> tgroups_;
    QHash<quint32, double> px_;  ///< the price each contract was marked at in the pass
    QSet<quint32> watched_;
    QHash<quint32, QString> eng_tok_;   ///< the engine's contracts on the feed
    QHash<quint32, std::pair<std::size_t, QString>> card_tok_;   ///< the trade ideas' legs on the feed: card, symbol
    QHash<quint32, QString> uses_tok_;  ///< the contracts that move a profit or loss in uses_
    quint32 spot_token_ = 0;
    bool paint_pending_ = false;
    qint64 last_paint_ms_ = 0;
    qint64 last_tick_ms_ = 0;   ///< when a contract on screen last ticked (this machine's clock)
};

} // namespace altair::ui
