// desktop/oi_positioning_panel.hpp -- Options > Volatility, "OI" tab: who is positioned
// where. Reads data/live/oi_monitor/latest.json (ops/linux/oi_monitor.py, once a day from
// FYERS bars, then from the NSE end-of-day files in the evening): FII/DII/Pro/Client in
// index futures and options, futures build-up, PCR, max pain, OI walls, trapped writers
// and futures longs/shorts, and the strikes near spot. Reads a file; places nothing.
#pragma once

#include "live_market.hpp"

#include <QComboBox>
#include <QFile>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLocale>
#include <QSplitter>
#include <QTableWidget>
#include <QTimer>
#include <QVBoxLayout>
#include <QWidget>

#include <cmath>

namespace altair::ui {

inline constexpr const char* kOiMonitorJson = "data/live/oi_monitor/latest.json";

namespace oi_detail {
inline QString num(const QJsonValue& v, int dp = 0) {
    if (!v.isDouble()) return QStringLiteral("—");
    return QLocale(QLocale::English).toString(v.toDouble(), 'f', dp);
}
inline QString signed_num(const QJsonValue& v) {
    if (!v.isDouble()) return QStringLiteral("—");
    const double x = v.toDouble();
    return (x > 0 ? QStringLiteral("+") : QString()) + QLocale(QLocale::English).toString(x, 'f', 0);
}
inline QColor tone(double x) {
    if (!std::isfinite(x) || x == 0) return {0xD0, 0xD6, 0xDE};
    return x > 0 ? QColor(0x5D, 0xC9, 0x8A) : QColor(0xE0, 0x6C, 0x6C);
}
inline QColor build_tone(const QString& b) {
    if (b == QLatin1String("long build-up") || b == QLatin1String("short covering")) return {0x5D, 0xC9, 0x8A};
    if (b == QLatin1String("short build-up") || b == QLatin1String("long unwinding")) return {0xE0, 0x6C, 0x6C};
    return {0xD0, 0xD6, 0xDE};
}
inline QString crore(const QJsonValue& v) {
    return v.isDouble() ? QLocale(QLocale::English).toString(v.toDouble() / 1e7, 'f', 1) + QStringLiteral(" cr") : QStringLiteral("—");
}
} // namespace oi_detail

class OiPositioningPanel final : public QWidget {
public:
    explicit OiPositioningPanel(QString root, QWidget* parent = nullptr) : QWidget(parent), root_(std::move(root)) {
        setObjectName(QStringLiteral("oiPositioning"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(0, 6, 0, 0);
        auto* bar = new QHBoxLayout;
        bar->addWidget(new QLabel(QStringLiteral("<b>OI positioning</b> · who built what, who is trapped"), this));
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
        // Intraday / Hedged are inferred, not reported by NSE (research/oi/HYPOTHESES_FLOWS.md).
        people_ = make_live_table(9, {QStringLiteral("Who"), QStringLiteral("Fut long"), QStringLiteral("Fut short"),
                                      QStringLiteral("Fut net"), QStringLiteral("Δ net"), QStringLiteral("Opt net"),
                                      QStringLiteral("Δ opt"), QStringLiteral("Intraday est."), QStringLiteral("Hedged est.")},
                                  split);
        people_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        split->addWidget(people_);
        strikes_ = make_live_table(9, {QStringLiteral("CE build"), QStringLiteral("CE ΔOI"), QStringLiteral("CE OI"),
                                       QStringLiteral("CE writers avg"), QStringLiteral("Strike"), QStringLiteral("PE writers avg"),
                                       QStringLiteral("PE OI"), QStringLiteral("PE ΔOI"), QStringLiteral("PE build")},
                                   split);
        strikes_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        split->addWidget(strikes_);
        // research/oi/study_events.py: what followed today's conditions, 2019-2026, next session open to close.
        after_ = make_live_table(6, {QStringLiteral("After today's conditions (2019-26)"), QStringLiteral("Days"),
                                     QStringLiteral("Next day"), QStringLiteral("Other days"), QStringLiteral("Up"),
                                     QStringLiteral("Size vs VIX")},
                                 split);
        after_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        after_->setToolTip(QStringLiteral("Average move from the next open to its close. No condition passed the test: history, not a signal."));
        split->addWidget(after_);
        split->setStretchFactor(0, 20);
        split->setStretchFactor(1, 55);
        split->setStretchFactor(2, 25);
        v->addWidget(split, 1);
        status_ = new QLabel(this);
        status_->setWordWrap(true);
        v->addWidget(status_);
        QObject::connect(index_, &QComboBox::currentIndexChanged, this, [this] { show_index(); });
        timer_.setInterval(30000);
        QObject::connect(&timer_, &QTimer::timeout, this, [this] { if (isVisible()) refresh(); });
        timer_.start();
        refresh();
    }

    void refresh() {
        const QString path = root_ + QLatin1Char('/') + QLatin1String(kOiMonitorJson);
        const QFileInfo fi(path);
        const qint64 stamp = fi.exists() ? fi.lastModified().toMSecsSinceEpoch() + fi.size() : 0;
        if (stamp == stamp_) return;
        stamp_ = stamp;
        QFile f(path);
        doc_ = {};
        if (f.open(QIODevice::ReadOnly)) doc_ = QJsonDocument::fromJson(f.readAll()).object();
        if (doc_.isEmpty()) {
            stamp_label_->setText(QStringLiteral("no data yet (ops/linux/oi_monitor.py)"));
        } else {
            const bool nse = doc_.value(QStringLiteral("source")).toString() == QLatin1String("nse");
            stamp_label_->setText(doc_.value(QStringLiteral("day")).toString()
                            + (nse ? QStringLiteral(" · NSE EOD") : QStringLiteral(" · FYERS, near ATM")));
        }
        status_->setText(QStringLiteral("Test: ") + doc_.value(QStringLiteral("status")).toString(QStringLiteral("not run")));
        const QJsonArray people = doc_.value(QStringLiteral("participants")).toArray();
        people_->setRowCount(static_cast<int>(people.size()));
        for (int i = 0; i < people.size(); ++i) {
            const QJsonObject p = people[i].toObject();
            using namespace oi_detail;
            live_set(people_, i, 0, p.value(QStringLiteral("type")).toString());
            live_set(people_, i, 1, num(p.value(QStringLiteral("fut_long"))));
            live_set(people_, i, 2, num(p.value(QStringLiteral("fut_short"))));
            live_set(people_, i, 3, signed_num(p.value(QStringLiteral("fut_net"))), tone(p.value(QStringLiteral("fut_net")).toDouble()));
            live_set(people_, i, 4, signed_num(p.value(QStringLiteral("fut_net_chg"))),
                     tone(p.value(QStringLiteral("fut_net_chg")).toDouble(NAN)));
            live_set(people_, i, 5, signed_num(p.value(QStringLiteral("opt_net"))), tone(p.value(QStringLiteral("opt_net")).toDouble()));
            live_set(people_, i, 6, signed_num(p.value(QStringLiteral("opt_net_chg"))),
                     tone(p.value(QStringLiteral("opt_net_chg")).toDouble(NAN)));
            const auto pct = [](const QJsonValue& x) {
                return x.isDouble() ? QString::number(100 * x.toDouble(), 'f', 0) + QStringLiteral("%") : QStringLiteral("—");
            };
            live_set(people_, i, 7, pct(p.value(QStringLiteral("intraday_opt"))));
            live_set(people_, i, 8, pct(p.value(QStringLiteral("hedged"))));
        }
        show_index();
    }

    [[nodiscard]] QTableWidget* strikes() const noexcept { return strikes_; }
    [[nodiscard]] QTableWidget* people() const noexcept { return people_; }
    [[nodiscard]] QTableWidget* after() const noexcept { return after_; }
    [[nodiscard]] QString summary() const { return summary_->text(); }
    void set_index(const QString& name) { index_->setCurrentText(name); }

private:
    void show_index() {
        using namespace oi_detail;
        QJsonObject s;
        for (const auto& x : doc_.value(QStringLiteral("indices")).toArray())
            if (x.toObject().value(QStringLiteral("symbol")).toString() == index_->currentText()) s = x.toObject();
        if (s.isEmpty()) {
            summary_->setText(QStringLiteral("—"));
            strikes_->setRowCount(0);
            after_->setRowCount(0);
            return;
        }
        const QJsonArray hist = s.value(QStringLiteral("history")).toArray();
        after_->setRowCount(static_cast<int>(hist.size()));
        for (int i = 0; i < hist.size(); ++i) {
            const QJsonObject h = hist[i].toObject();
            const double m = h.value(QStringLiteral("mean_bp")).toDouble(NAN);
            const double b = h.value(QStringLiteral("base_bp")).toDouble(NAN);
            const auto bp = [](double x) {
                return std::isfinite(x) ? (x > 0 ? QStringLiteral("+") : QString()) + QString::number(x, 'f', 0) + QStringLiteral(" bp")
                                        : QStringLiteral("—");
            };
            live_set(after_, i, 0, h.value(QStringLiteral("event")).toString());
            live_set(after_, i, 1, num(h.value(QStringLiteral("days"))));
            live_set(after_, i, 2, bp(m), tone(m - b));
            live_set(after_, i, 3, bp(b));
            live_set(after_, i, 4, QString::number(100 * h.value(QStringLiteral("up")).toDouble(), 'f', 0) + QStringLiteral("%"));
            live_set(after_, i, 5, QString::number(h.value(QStringLiteral("size")).toDouble(), 'f', 2) + QStringLiteral("×"));
        }
        const QJsonObject fut = s.value(QStringLiteral("future")).toObject();
        const QJsonObject to = s.value(QStringLiteral("trapped_options")).toObject();
        const QJsonObject tf = s.value(QStringLiteral("trapped_futures")).toObject();
        const QString build = fut.value(QStringLiteral("build")).toString(QStringLiteral("—"));
        QString t = QStringLiteral("Spot <b>%1</b> · Fut <span style='color:%2'>%3</span> · PCR %4 · Max pain %5 · Support %6 · Resistance %7")
                        .arg(num(s.value(QStringLiteral("spot")), 1), build_tone(build).name(), build,
                             num(s.value(QStringLiteral("pcr")), 2), num(s.value(QStringLiteral("max_pain"))),
                             num(s.value(QStringLiteral("put_wall"))), num(s.value(QStringLiteral("call_wall"))));
        if (!to.isEmpty() || !tf.isEmpty())
            t += QStringLiteral("<br>Trapped: call writers %1 · put writers %2 · fut longs %3 · fut shorts %4")
                     .arg(crore(to.value(QStringLiteral("ce_rs"))), crore(to.value(QStringLiteral("pe_rs"))),
                          crore(tf.value(QStringLiteral("long_rs"))), crore(tf.value(QStringLiteral("short_rs"))));
        QStringList abnormal;
        const QJsonObject flags = s.value(QStringLiteral("flags")).toObject();
        for (auto it = flags.begin(); it != flags.end(); ++it) {
            const QJsonObject f = it.value().toObject();
            if (f.value(QStringLiteral("flag")).toBool())
                abnormal << f.value(QStringLiteral("name")).toString() + QStringLiteral(" z ")
                                + QString::number(f.value(QStringLiteral("z")).toDouble(), 'f', 1);
        }
        if (!abnormal.isEmpty())
            t += QStringLiteral("<br><span style='color:#E06C6C'>Abnormal: %1</span>").arg(abnormal.join(QStringLiteral(" · ")).toHtmlEscaped());
        const QString rd = s.value(QStringLiteral("reading")).toString().section(QStringLiteral("; abnormal:"), 0, 0);
        if (!rd.isEmpty()) t += QStringLiteral("<br><i>%1</i>").arg(rd.toHtmlEscaped());
        summary_->setText(t);
        const QJsonArray rows = s.value(QStringLiteral("strikes")).toArray();
        const double spot = s.value(QStringLiteral("spot")).toDouble(NAN);
        strikes_->setRowCount(static_cast<int>(rows.size()));
        for (int i = 0; i < rows.size(); ++i) {
            const QJsonObject r = rows[i].toObject();
            const QString bc = r.value(QStringLiteral("build_ce")).toString();
            const QString bp = r.value(QStringLiteral("build_pe")).toString();
            const double k = r.value(QStringLiteral("strike")).toDouble();
            const auto trapped = [&](const char* side) {
                const QJsonValue avg = r.value(QStringLiteral("writers_avg_") + QLatin1String(side));
                const double last = r.value(QStringLiteral("close_") + QLatin1String(side)).toDouble(NAN);
                return std::pair{num(avg, 1), avg.isDouble() && last > avg.toDouble() ? QColor(0xE0, 0x6C, 0x6C) : QColor(0xD0, 0xD6, 0xDE)};
            };
            live_set(strikes_, i, 0, bc == QLatin1String("flat") ? QString() : bc, build_tone(bc));
            live_set(strikes_, i, 1, signed_num(r.value(QStringLiteral("doi_ce"))), tone(r.value(QStringLiteral("doi_ce")).toDouble(NAN)));
            live_set(strikes_, i, 2, num(r.value(QStringLiteral("oi_ce"))));
            const auto [ca, cc] = trapped("ce");
            live_set(strikes_, i, 3, ca, cc);
            live_set(strikes_, i, 4, (std::isfinite(spot) && std::abs(k - spot) < 0.0025 * spot ? QStringLiteral("▶ ") : QString())
                                         + num(r.value(QStringLiteral("strike"))));
            const auto [pa, pc] = trapped("pe");
            live_set(strikes_, i, 5, pa, pc);
            live_set(strikes_, i, 6, num(r.value(QStringLiteral("oi_pe"))));
            live_set(strikes_, i, 7, signed_num(r.value(QStringLiteral("doi_pe"))), tone(r.value(QStringLiteral("doi_pe")).toDouble(NAN)));
            live_set(strikes_, i, 8, bp == QLatin1String("flat") ? QString() : bp, build_tone(bp));
        }
    }

    QString root_;
    QComboBox* index_ = nullptr;
    QLabel* stamp_label_ = nullptr;
    QLabel* summary_ = nullptr;
    QLabel* status_ = nullptr;
    QTableWidget* people_ = nullptr;
    QTableWidget* strikes_ = nullptr;
    QTableWidget* after_ = nullptr;
    QJsonObject doc_;
    qint64 stamp_ = -1;
    QTimer timer_;
};

} // namespace altair::ui
