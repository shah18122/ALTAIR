// desktop/oi_live_panel.hpp -- Models > Vol Forecasts, "OI live" tab: the OI monitor during
// market hours, marked to market. Reads data/live/oi_monitor/live.json (ops/linux/oi_live.py,
// every minute 09:15-15:31 IST from the recorder's tape): who is writing, buying, rolling
// straddles, hedging, trading intraday or trapped, each group's Rs mark to market and what it
// closed and booked today, fresh vs squared units (volume and OI change), the strikes, and the
// pre-registered 30-minute NIFTY/BANKNIFTY direction call with its tested and live hit
// rates (research/oi/HYPOTHESES_LIVE.md). Every group is inferred: OI is anonymous. Reads a file;
// places nothing.
#pragma once

#include "oi_positioning_panel.hpp"

#include <QDateTime>

#include <algorithm>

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
inline QString pct(const QJsonValue& v) {
    return v.isDouble() ? QString::number(100 * v.toDouble(), 'f', 0) + QStringLiteral("%") : QStringLiteral("—");
}
inline QString call_text(const QJsonValue& d) {
    if (!d.isDouble()) return QStringLiteral("no call");
    const int x = d.toInt();
    return x > 0 ? QStringLiteral("<span style='color:#5DC98A'><b>UP</b></span>")
                 : x < 0 ? QStringLiteral("<span style='color:#E06C6C'><b>DOWN</b></span>") : QStringLiteral("no call");
}
} // namespace oi_live_detail

class OiLivePanel final : public QWidget {
public:
    explicit OiLivePanel(QString root, QWidget* parent = nullptr) : QWidget(parent), root_(std::move(root)) {
        setObjectName(QStringLiteral("oiLive"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(0, 6, 0, 0);
        auto* bar = new QHBoxLayout;
        bar->addWidget(new QLabel(QStringLiteral("<b>OI live</b> · every group marked to market"), this));
        index_ = new QComboBox(this);
        index_->addItems({QStringLiteral("NIFTY"), QStringLiteral("BANKNIFTY")});
        bar->addWidget(index_);
        bar->addStretch();
        stamp_label_ = new QLabel(this);
        bar->addWidget(stamp_label_);
        v->addLayout(bar);
        summary_ = new QLabel(this);
        summary_->setWordWrap(true);
        summary_->setTextFormat(Qt::RichText);
        v->addWidget(summary_);
        auto* split = new QSplitter(Qt::Vertical, this);
        groups_ = make_live_table(8, {QStringLiteral("Who (inferred)"), QStringLiteral("Units"), QStringLiteral("Entry"),
                                      QStringLiteral("Now"), QStringLiteral("MTM ₹"), QStringLiteral("Closed"),
                                      QStringLiteral("Realized ₹"), QStringLiteral("Where")},
                                  split);
        groups_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        groups_->setToolTip(QStringLiteral("Writers/buyers: new OI while IV fell / rose. Closed: units the group closed today "
                                           "(OI that fell), Realized: what that booked. Groups overlap. Red = under water."));
        split->addWidget(groups_);
        strikes_ = make_live_table(15, {QStringLiteral("CE 15m"), QStringLiteral("CE today"), QStringLiteral("CE fresh/sq"),
                                        QStringLiteral("CE ΔOI"), QStringLiteral("CE OI"), QStringLiteral("CE avg"),
                                        QStringLiteral("CE now"), QStringLiteral("Strike"), QStringLiteral("PE now"),
                                        QStringLiteral("PE avg"), QStringLiteral("PE OI"), QStringLiteral("PE ΔOI"),
                                        QStringLiteral("PE fresh/sq"), QStringLiteral("PE today"), QStringLiteral("PE 15m")},
                                   split);
        strikes_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        strikes_->setToolTip(QStringLiteral("fresh/sq = units opened / closed in the last 15 min (fresh - squared = OI change, "
                                            "fresh + squared = volume); avg = average entry of all open OI (writers' price); "
                                            "red = writers under water"));
        split->addWidget(strikes_);
        split->setStretchFactor(0, 45);
        split->setStretchFactor(1, 55);
        v->addWidget(split, 1);
        status_ = new QLabel(this);
        status_->setWordWrap(true);
        v->addWidget(status_);
        QObject::connect(index_, &QComboBox::currentIndexChanged, this, [this] { show_index(); });
        timer_.setInterval(10000);
        QObject::connect(&timer_, &QTimer::timeout, this, [this] { if (isVisible()) refresh(); });
        timer_.start();
        refresh();
    }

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
        }
        if (doc_.isEmpty()) {
            stamp_label_->setText(QStringLiteral("not running yet (ops/linux/oi_live.py)"));
        } else {
            const qint64 age = fi.lastModified().secsTo(QDateTime::currentDateTime());
            stamp_label_->setText(doc_.value(QStringLiteral("day")).toString() + QStringLiteral(" · updated ")
                                  + (age < 120 ? QString::number(std::max<qint64>(age, 0)) + QStringLiteral(" s ago")
                                               : QString::number(age / 60) + QStringLiteral(" min ago")));
        }
    }

    [[nodiscard]] QTableWidget* groups() const noexcept { return groups_; }
    [[nodiscard]] QTableWidget* strikes() const noexcept { return strikes_; }
    [[nodiscard]] QString summary() const { return summary_->text(); }
    [[nodiscard]] QString stamp() const { return stamp_label_->text(); }
    void set_index(const QString& name) { index_->setCurrentText(name); }

private:
    void show_index() {
        using namespace oi_detail;
        using namespace oi_live_detail;
        QJsonObject s;
        for (const auto& x : doc_.value(QStringLiteral("indices")).toArray())
            if (x.toObject().value(QStringLiteral("symbol")).toString() == index_->currentText()) s = x.toObject();
        status_->setText(doc_.isEmpty() ? QString()
                                        : QStringLiteral("Groups are inferred from tick OI, volume and IV (OI is anonymous) and overlap. "
                                                         "Information only."));
        if (s.isEmpty()) {
            summary_->setText(QStringLiteral("—"));
            groups_->setRowCount(0);
            strikes_->setRowCount(0);
            return;
        }
        // Line 1: market and levels.
        const QJsonObject fut = s.value(QStringLiteral("future")).toObject();
        const double spot = s.value(QStringLiteral("spot")).toDouble(NAN);
        const double first = s.value(QStringLiteral("spot_open")).toDouble(NAN);
        const double chg = std::isfinite(spot) && std::isfinite(first) && first > 0 ? 100 * (spot / first - 1) : NAN;
        const QString b = fut.value(QStringLiteral("build")).toString(QStringLiteral("—"));
        const QString b15 = fut.value(QStringLiteral("build_15m")).toString(QStringLiteral("—"));
        QString t = QStringLiteral("%1 · Spot <b>%2</b> <span style='color:%3'>%4</span> · Fut <span style='color:%5'>%6</span>"
                                   " (15m <span style='color:%7'>%8</span>) · PCR %9 (open %10) · Support %11 · Resistance %12 · Max pain %13")
                        .arg(s.value(QStringLiteral("time")).toString(), num(s.value(QStringLiteral("spot")), 1), tone(chg).name(),
                             std::isfinite(chg) ? (chg > 0 ? QStringLiteral("+") : QString()) + QString::number(chg, 'f', 2) + QStringLiteral("%")
                                                : QString(),
                             build_tone(b).name(), b, build_tone(b15).name(), b15)
                        .arg(num(s.value(QStringLiteral("pcr")), 2), num(s.value(QStringLiteral("pcr_open")), 2),
                             num(s.value(QStringLiteral("put_wall"))), num(s.value(QStringLiteral("call_wall"))),
                             num(s.value(QStringLiteral("max_pain"))));
        // Line 2: the direction call, its live record and its tested hit rate.
        const QJsonObject fc = s.value(QStringLiteral("forecast")).toObject();
        const QJsonObject lv = fc.value(QStringLiteral("live")).toObject().value(QStringLiteral("today")).toObject();
        const QJsonObject ts = fc.value(QStringLiteral("tested")).toObject();
        t += QStringLiteral("<br>Next 30 min: %1").arg(call_text(fc.value(QStringLiteral("D"))));
        if (lv.value(QStringLiteral("n")).toInt() > 0)
            t += QStringLiteral(" · today %1/%2 right").arg(lv.value(QStringLiteral("hits")).toInt()).arg(lv.value(QStringLiteral("n")).toInt());
        if (!ts.isEmpty())
            t += QStringLiteral(" · tested %1 days: %2 right (always up %3)%4")
                     .arg(ts.value(QStringLiteral("days")).toInt())
                     .arg(pct(ts.value(QStringLiteral("hit"))), pct(ts.value(QStringLiteral("always_up"))),
                          ts.value(QStringLiteral("passes")).toBool() ? QString() : QStringLiteral(": no edge"));
        // Line 3: straddle sellers, intraday share, trapped.
        const QJsonObject st = s.value(QStringLiteral("straddle")).toObject();
        const QJsonArray rolls = st.value(QStringLiteral("rolls")).toArray();
        QStringList l3;
        if (st.value(QStringLiteral("centre")).isDouble()) {
            const QJsonValue now_at = st.value(QStringLiteral("latest"));
            l3 << (now_at.isDouble() && now_at.toDouble() != st.value(QStringLiteral("centre")).toDouble()
                       ? QStringLiteral("Straddle sellers: most at %1, now writing %2").arg(num(st.value(QStringLiteral("centre"))), num(now_at))
                       : QStringLiteral("Straddle sellers at %1").arg(num(st.value(QStringLiteral("centre")))));
        }
        if (!rolls.isEmpty()) {
            const QJsonObject r = rolls.last().toObject();
            l3 << QStringLiteral("rolled %1→%2 at %3 (%4 rolls today)")
                      .arg(num(r.value(QStringLiteral("from"))), num(r.value(QStringLiteral("to"))), r.value(QStringLiteral("time")).toString())
                      .arg(rolls.size());
        }
        const QJsonObject in = s.value(QStringLiteral("intraday")).toObject();
        l3 << QStringLiteral("Intraday: options %1 (15m %2), futures %3")
                  .arg(pct(in.value(QStringLiteral("options_day"))), pct(in.value(QStringLiteral("options_15m"))),
                       pct(in.value(QStringLiteral("futures_day"))));
        if (s.value(QStringLiteral("trapped_rs")).toDouble() > 0)
            l3 << QStringLiteral("<span style='color:#E06C6C'>Trapped %1</span>").arg(rupees(QJsonValue(-s.value(QStringLiteral("trapped_rs")).toDouble())));
        t += QStringLiteral("<br>") + l3.join(QStringLiteral(" · "));
        // Line 4: fresh vs squared units, the last 15 minutes and today.
        const QJsonObject fl = s.value(QStringLiteral("flows")).toObject();
        if (!fl.isEmpty()) {
            const auto share = [&](const char* seg, bool m15) {
                const QJsonObject o = fl.value(QLatin1String(seg)).toObject();
                return m15 ? fs_share(o.value(QStringLiteral("fresh_15m")), o.value(QStringLiteral("squared_15m")))
                           : fs_share(o.value(QStringLiteral("fresh")), o.value(QStringLiteral("squared")));
            };
            t += QStringLiteral("<br>Fresh/squared 15m: calls %1 · puts %2 · futures %3 (today %4 · %5 · %6)")
                     .arg(share("calls", true), share("puts", true), share("futures", true), share("calls", false),
                          share("puts", false), share("futures", false));
        }
        const QString rd = s.value(QStringLiteral("reading")).toString();
        if (!rd.isEmpty()) t += QStringLiteral("<br><i>%1</i>").arg(rd.toHtmlEscaped());
        summary_->setText(t);
        // Groups with something open.
        const QJsonArray gs = s.value(QStringLiteral("groups")).toArray();
        QList<QJsonObject> rows;
        for (const auto& g : gs)
            if (g.toObject().value(QStringLiteral("units")).toDouble() > 0 || g.toObject().value(QStringLiteral("closed")).toDouble() > 0)
                rows << g.toObject();
        groups_->setRowCount(static_cast<int>(rows.size()));
        const QColor red(0xE0, 0x6C, 0x6C), plain(0xD0, 0xD6, 0xDE);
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
        }
        // Strikes, ATM marked.
        const QJsonArray ks = s.value(QStringLiteral("strikes")).toArray();
        const double atm = s.value(QStringLiteral("atm")).toDouble(NAN);
        strikes_->setRowCount(static_cast<int>(ks.size()));
        for (int i = 0; i < ks.size(); ++i) {
            const QJsonObject r = ks[i].toObject();
            const auto side = [&](const char* sd, int c15, int cday, int cfs, int cdoi, int coi, int cavg, int cnow) {
                const QString k = QLatin1String(sd);
                const QString b15 = r.value(QStringLiteral("build15_") + k).toString();
                const QString bd = r.value(QStringLiteral("build_") + k).toString();
                live_set(strikes_, i, c15, b15 == QLatin1String("flat") ? QString() : b15, build_tone(b15));
                live_set(strikes_, i, cday, bd == QLatin1String("flat") ? QString() : bd, build_tone(bd));
                const QJsonValue fr = r.value(QStringLiteral("fresh15_") + k), sq = r.value(QStringLiteral("squared15_") + k);
                live_set(strikes_, i, cfs, fr.isDouble() || sq.isDouble() ? QString(units(fr) + QLatin1Char('/') + units(sq)) : QString(),
                         tone(fr.toDouble(0) - sq.toDouble(0)));
                live_set(strikes_, i, cdoi, signed_units(r.value(QStringLiteral("doi_") + k)),
                         tone(r.value(QStringLiteral("doi_") + k).toDouble(NAN)));
                live_set(strikes_, i, coi, units(r.value(QStringLiteral("oi_") + k)));
                live_set(strikes_, i, cavg, num(r.value(QStringLiteral("avg_") + k), 1),
                         r.value(QStringLiteral("under_") + k).toBool() ? red : plain);
                live_set(strikes_, i, cnow, num(r.value(QStringLiteral("price_") + k), 1));
            };
            side("ce", 0, 1, 2, 3, 4, 5, 6);
            const double k = r.value(QStringLiteral("strike")).toDouble();
            live_set(strikes_, i, 7, (std::isfinite(atm) && std::abs(k - atm) < 1e-6 ? QStringLiteral("▶ ") : QString())
                                         + num(r.value(QStringLiteral("strike"))));
            side("pe", 14, 13, 12, 11, 10, 9, 8);
        }
    }

    QString root_;
    QComboBox* index_ = nullptr;
    QLabel* stamp_label_ = nullptr;
    QLabel* summary_ = nullptr;
    QLabel* status_ = nullptr;
    QTableWidget* groups_ = nullptr;
    QTableWidget* strikes_ = nullptr;
    QJsonObject doc_;
    qint64 stamp_ = -1;
    QTimer timer_;
};

} // namespace altair::ui
