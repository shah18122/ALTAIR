// desktop/alert_box.hpp -- the market's alert, in the app bar of every page while it runs: a big new position in an
// in-the-money option (research/oi/itm_orders.py). Reads the "alerts" of live.json (ops/linux/oi_live.py), each with its
// words, its side and its end; beeps once for each. A click opens OI Live. Places nothing.
#pragma once

#include "oi_common.hpp"
#include "theme.hpp"

#include <QApplication>
#include <QDateTime>
#include <QFile>
#include <QFileInfo>
#include <QFrame>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QMouseEvent>
#include <QPushButton>
#include <QSet>
#include <QString>
#include <QTimer>
#include <QVBoxLayout>

#include <functional>
#include <utility>

namespace altair::ui {

class AlertBox final : public QFrame {
public:
    /// `root`: the ALTAIR folder (data/live/oi_monitor/live.json).
    explicit AlertBox(QString root, QWidget* parent = nullptr)
        : QFrame(parent), path_(std::move(root) + QLatin1Char('/') + QLatin1String(kOiLiveJson)) {
        setObjectName(QStringLiteral("alertBox"));
        setAccessibleName(QStringLiteral("Market alert"));
        setCursor(Qt::PointingHandCursor);
        // Never taller than the app bar's buttons, and only as wide as they and the tabs leave it: nothing moves under the
        // mouse when an alert comes. What does not fit is in the tooltip.
        setFixedHeight(38);
        setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Fixed);
        auto* h = new QHBoxLayout(this);
        h->setContentsMargins(10, 2, 4, 2);
        auto* lines = new QVBoxLayout;
        lines->setSpacing(0);
        for (QLabel** l : {&title_, &text_}) {
            *l = new QLabel(this);
            (*l)->setTextFormat(Qt::PlainText);
            (*l)->setMinimumWidth(1);
            lines->addWidget(*l);
        }
        h->addLayout(lines, 1);
        close_ = new QPushButton(QStringLiteral("\u2715"), this);
        close_->setObjectName(QStringLiteral("alertClose"));
        close_->setToolTip(QStringLiteral("Hide this alert"));
        close_->setFixedSize(26, 26);
        h->addWidget(close_);
        connect(close_, &QPushButton::clicked, this, [this] {
            closed_.insert(id_);
            show_newest();
        });
        hide();
        timer_.setInterval(2000);
        connect(&timer_, &QTimer::timeout, this, [this] { refresh(); });
        timer_.start();
        refresh();
    }

    std::function<void()> open;                                 ///< a click on the alert
    std::function<void()> ring = [this] {                       ///< a new alert
        QApplication::beep();
        QApplication::alert(window());
    };
    /// Tests: the time now.
    std::function<QDateTime()> now = [] { return QDateTime::currentDateTimeUtc(); };

    void refresh() {
        const QFileInfo fi(path_);
        const qint64 stamp = fi.exists() ? fi.lastModified().toMSecsSinceEpoch() + fi.size() : 0;
        if (stamp != stamp_) {
            stamp_ = stamp;
            QFile f(path_);
            alerts_ = f.open(QIODevice::ReadOnly)
                          ? QJsonDocument::fromJson(f.readAll()).object().value(QStringLiteral("alerts")).toArray() : QJsonArray{};
        }
        show_newest();
    }

    [[nodiscard]] QString title() const { return title_->text(); }
    [[nodiscard]] QString text() const { return text_->text(); }
    [[nodiscard]] QPushButton* close_button() const noexcept { return close_; }

protected:
    void mousePressEvent(QMouseEvent* e) override {
        if (e->button() == Qt::LeftButton && open) open();
    }

private:
    /// The last one written that has neither ended nor been closed.
    void show_newest() {
        QJsonObject a;
        for (const auto& x : alerts_) {
            const QJsonObject o = x.toObject();
            if (QDateTime::fromString(o.value(QStringLiteral("until")).toString(), Qt::ISODate) > now()
                && !closed_.contains(o.value(QStringLiteral("id")).toString()))
                a = o;
        }
        setVisible(!a.isEmpty());
        if (a.isEmpty()) return;
        id_ = a.value(QStringLiteral("id")).toString();
        const bool up = a.value(QStringLiteral("says")).toInt() > 0;
        const QString tone = QLatin1String(up ? theme_token::kUp : theme_token::kDown);
        title_->setText((up ? QStringLiteral("\u25B2 ") : QStringLiteral("\u25BC ")) + a.value(QStringLiteral("title")).toString());
        text_->setText(a.value(QStringLiteral("text")).toString());
        setToolTip(title_->text() + QLatin1Char('\n') + text_->text());
        if (tone != tone_) {
            tone_ = tone;
            title_->setStyleSheet(QStringLiteral("color:%1; font-weight:700; background:transparent;").arg(tone));
            text_->setStyleSheet(QStringLiteral("color:%1; background:transparent;").arg(QLatin1String(theme_token::kText)));
            setStyleSheet(QStringLiteral("#alertBox { background:%1; border:1px solid %2; border-radius:8px; }"
                                         "#alertClose { border:0; background:transparent; color:%3; padding:0; min-height:0; }")
                              .arg(QLatin1String(theme_token::kSurface), tone, QLatin1String(theme_token::kTextMuted)));
        }
        if (!rung_.contains(id_)) {
            rung_.insert(id_);
            ring();
        }
    }

    QString path_, id_, tone_;
    QLabel *title_ = nullptr, *text_ = nullptr;
    QPushButton* close_ = nullptr;
    QTimer timer_;
    QJsonArray alerts_;
    qint64 stamp_ = -1;
    QSet<QString> closed_, rung_;
};

} // namespace altair::ui
