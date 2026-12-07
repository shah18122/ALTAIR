// desktop/vol_surface_panel.hpp -- Options > Volatility, "Surface" tab: the live
// vol surface the engine reads each minute (live/vol_surface_model.hpp,
// data/live/vol_surface/surface.csv) and the record of the IV/RV strangle
// sellers ("Strangle IV/RV ..."). Reads files; places nothing.
#pragma once

#include "live_market.hpp"
#include "strategy_record.hpp"

#include <QFile>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QLabel>
#include <QSplitter>
#include <QTableWidget>
#include <QTimer>
#include <QVBoxLayout>
#include <QWidget>

#include <cmath>

namespace altair::ui {

inline constexpr const char* kVolSurfaceCsv = "data/live/vol_surface/surface.csv";

class VolSurfacePanel final : public QWidget {
public:
    explicit VolSurfacePanel(QString root, QWidget* parent = nullptr) : QWidget(parent), root_(std::move(root)) {
        setObjectName(QStringLiteral("volSurface"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(0, 6, 0, 0);
        auto* bar = new QHBoxLayout;
        bar->addWidget(new QLabel(QStringLiteral("<b>Vol surface</b> · each minute · sell only where IV ≥ RV"), this));
        bar->addStretch();
        stamp_label_ = new QLabel(this);
        bar->addWidget(stamp_label_);
        v->addLayout(bar);
        auto* split = new QSplitter(Qt::Vertical, this);
        table_ = make_live_table(13, {QStringLiteral("Index"), QStringLiteral("Expiry"), QStringLiteral("ATM IV"), QStringLiteral("RV fc"),
                                      QStringLiteral("Var swap"), QStringLiteral("VRP"), QStringLiteral("25d RR"), QStringLiteral("25d Fly"),
                                      QStringLiteral("10d RR"), QStringLiteral("Skew"), QStringLiteral("Term"), QStringLiteral("Sticky"),
                                      QStringLiteral("IV/RV strikes")},
                                 split);
        table_->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
        table_->horizontalHeader()->setStretchLastSection(true);
        split->addWidget(table_);
        record_ = new StrategyRecordPanel(QStringLiteral("Strangle IV/RV"), root_, split);
        split->addWidget(record_);
        split->setStretchFactor(0, 40);
        split->setStretchFactor(1, 60);
        v->addWidget(split, 1);
        timer_.setInterval(5000);
        QObject::connect(&timer_, &QTimer::timeout, this, [this] { if (isVisible()) refresh(); });
        timer_.start();
        refresh();
    }

    void refresh() {
        const QString path = root_ + QLatin1Char('/') + QLatin1String(kVolSurfaceCsv);
        const QFileInfo fi(path);
        const qint64 stamp = fi.exists() ? fi.lastModified().toMSecsSinceEpoch() + fi.size() : 0;
        if (stamp == stamp_) return;
        stamp_ = stamp;
        // Only the newest minute matters: read the file's tail, not its history.
        QList<QStringList> rows;
        QFile f(path);
        if (f.open(QIODevice::ReadOnly | QIODevice::Text)) {
            const qint64 tail = 96 * 1024;
            if (f.size() > tail) f.seek(f.size() - tail);
            const QList<QByteArray> lines = f.readAll().split('\n');
            for (const auto& l : lines) {
                const QStringList c = QString::fromUtf8(l).split(QLatin1Char(','));
                if (c.size() >= 23 && !c[0].startsWith(QLatin1String("time"))) rows.push_back(c);
            }
        }
        QString newest;
        for (const auto& r : rows) if (r[0] > newest) newest = r[0];
        QList<QStringList> now;
        for (const auto& r : rows) if (r[0] == newest) now.push_back(r);
        stamp_label_->setText(newest.isEmpty() ? QStringLiteral("no surface yet (engine writes it in session)") : QStringLiteral("as of ") + newest);
        table_->setRowCount(static_cast<int>(now.size()));
        const auto pct = [](const QString& s) {
            bool ok = false;
            const double x = s.toDouble(&ok);
            return ok && std::isfinite(x) ? QString::number(100 * x, 'f', 2) : QStringLiteral("—");
        };
        for (int i = 0; i < now.size(); ++i) {
            const QStringList& r = now[i];
            const bool sold = !r[14].isEmpty();
            live_set(table_, i, 0, r[1]);
            live_set(table_, i, 1, r[2] + (sold ? QStringLiteral(" ★") : QString()));
            live_set(table_, i, 2, pct(r[6]));
            live_set(table_, i, 3, sold ? pct(r[14]) : QStringLiteral(""));
            live_set(table_, i, 4, pct(r[13]));
            const double vrp = r[15].toDouble();
            live_set(table_, i, 5, sold ? pct(r[15]) : QStringLiteral(""),
                     sold ? (vrp >= 0 ? QColor(0x5D, 0xC9, 0x8A) : QColor(0xE0, 0x6C, 0x6C)) : QColor(0xD0, 0xD6, 0xDE));
            live_set(table_, i, 6, pct(r[7]));
            live_set(table_, i, 7, pct(r[8]));
            live_set(table_, i, 8, pct(r[9]));
            live_set(table_, i, 9, r[11].isEmpty() ? QStringLiteral("—") : QString::number(r[11].toDouble(), 'f', 2));
            live_set(table_, i, 10, pct(r[16]));
            live_set(table_, i, 11, r[18]);
            live_set(table_, i, 12, r[19].isEmpty() ? (sold ? QStringLiteral("none pays RV") : QString())
                                                    : r[19] + QStringLiteral(" PE (") + pct(r[20]) + QStringLiteral(") / ") + r[21]
                                                          + QStringLiteral(" CE (") + pct(r[22]) + QStringLiteral(")"));
        }
    }

    [[nodiscard]] QTableWidget* table() const noexcept { return table_; }

private:
    QString root_;
    QLabel* stamp_label_ = nullptr;
    QTableWidget* table_ = nullptr;
    StrategyRecordPanel* record_ = nullptr;
    qint64 stamp_ = -1;
    QTimer timer_;
};

} // namespace altair::ui
