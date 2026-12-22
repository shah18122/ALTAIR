// desktop/oi_trade_card.hpp -- one index's option-selling trade idea on the OI live tab: the legs to
// sell, what each sold at, its price now and its stop, the net after costs, and what the rule made in
// its backtest and in its live log. Reads the index's "trade" key of live.json (ops/linux/oi_live.py,
// research/oi/trade_idea.py). A leg on the live feed moves tick by tick (live()); one outside it moves
// with the monitor's passes. Paper: this places nothing.
#pragma once

#include "theme.hpp"

#include <QColor>
#include <QDate>
#include <QFrame>
#include <QJsonArray>
#include <QJsonObject>
#include <QJsonValue>
#include <QLabel>
#include <QLocale>
#include <QString>
#include <QStringList>
#include <QVBoxLayout>

#include <cmath>
#include <limits>
#include <utility>
#include <vector>

namespace altair::ui {

class OiTradeCard final : public QFrame {
public:
    explicit OiTradeCard(QString index, QWidget* parent = nullptr) : QFrame(parent), index_(std::move(index)) {
        setObjectName(QStringLiteral("oiTradeCard"));
        setStyleSheet(QStringLiteral("#oiTradeCard { background:%1; border:1px solid %2; border-radius:10px; }")
                          .arg(QLatin1String(theme_token::kSurface), QLatin1String(theme_token::kBorder)));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(14, 10, 14, 10);
        text_ = new QLabel(this);
        text_->setTextFormat(Qt::RichText);
        text_->setWordWrap(true);
        text_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
        v->addWidget(text_);
        set_trade({}, {}, {});
    }

    /// A pass: the index's "trade" object (empty = the file has none), the file's day, and today (IST).
    void set_trade(const QJsonObject& t, const QString& day, const QDate& today) {
        t_ = t;
        day_ = QDate::fromString(day, Qt::ISODate);
        today_ = today;
        legs_.clear();
        for (const auto& x : t.value(QStringLiteral("legs")).toArray()) {
            const QJsonObject g = x.toObject();
            Leg L;
            L.name = number(g.value(QStringLiteral("strike")).toDouble(), 0) + QLatin1Char(' ') + g.value(QStringLiteral("right")).toString();
            L.sym = g.value(QStringLiteral("feed")).toBool() ? g.value(QStringLiteral("sym")).toString() : QString();
            L.entry = g.value(QStringLiteral("entry")).toDouble(kNone);
            L.stop = g.value(QStringLiteral("stop")).toDouble(kNone);
            L.now = g.value(QStringLiteral("now")).toDouble(kNone);
            L.exit = g.value(QStringLiteral("exit")).toDouble(kNone);
            L.entry_t = g.value(QStringLiteral("entry_t")).toString();
            L.exit_t = g.value(QStringLiteral("exit_t")).toString();
            L.stopped = g.value(QStringLiteral("how")).toString() == QLatin1String("stop");
            legs_.push_back(std::move(L));
        }
        setToolTip(t.value(QStringLiteral("rule")).toString()
                   + QStringLiteral(". Strikes from the index's open; 1-sd = about one expected move away. "
                                    "One lot, on paper. A strike outside the live feed is priced once a minute."));
        paint();
    }

    /// The legs still open whose strike is on the feed (FYERS symbols).
    [[nodiscard]] QStringList symbols() const {
        QStringList out;
        for (const auto& L : legs_)
            if (!L.sym.isEmpty() && !std::isfinite(L.exit)) out << L.sym;
        return out;
    }
    /// The feed's last price of one leg; paint() shows it.
    void live(const QString& sym, double px) {
        for (auto& L : legs_)
            if (L.sym == sym && !std::isfinite(L.exit) && std::isfinite(px) && px > 0) L.now = px;
    }

    void paint() {
        const QString state = t_.value(QStringLiteral("state")).toString();
        const QString why = t_.value(QStringLiteral("why")).toString().toHtmlEscaped();
        const int lot = t_.value(QStringLiteral("lot")).toInt();
        const bool old = day_.isValid() && today_.isValid() && day_ != today_;
        QString head = t_.isEmpty()                              ? QStringLiteral("No trade idea yet")
                       : state == QLatin1String("planned")       ? QStringLiteral("Sell at 09:16")
                       : state == QLatin1String("open")          ? QStringLiteral("Open since ") + (legs_.empty() ? QString() : legs_.back().entry_t)
                       : state == QLatin1String("done")          ? QStringLiteral("Closed")
                       : state == QLatin1String("waiting")       ? QStringLiteral("Waiting")
                                                                 : QStringLiteral("No trade");
        if (old) head = day_.toString(QStringLiteral("d MMM")) + QStringLiteral(": ") + head;
        const QString name = t_.value(QStringLiteral("name")).toString();
        QString h = QStringLiteral("<span style='font-size:12pt'><b>%1</b></span><br><b>%2</b>")
                        .arg(name.isEmpty() ? index_ : index_ + QStringLiteral(" · Sell the ") + name, head);
        const bool has_legs = !legs_.empty() && state != QLatin1String("none");
        if (has_legs) {
            const QDate e = QDate::fromString(t_.value(QStringLiteral("expiry")).toString(), Qt::ISODate);
            h += muted(QStringLiteral(" · expiry %1 · 1 lot (%2)").arg(e.toString(QStringLiteral("d MMM"))).arg(lot));
        }
        if (!why.isEmpty() && state != QLatin1String("planned")) h += muted(QStringLiteral(" · ") + why);
        double gross = 0;
        bool priced = has_legs;
        QStringList at_stop;
        if (has_legs) {
            h += QStringLiteral("<table width='100%' cellspacing='0' cellpadding='3'><tr>");
            for (const char* c : {"Sell", "Sold at", "Now", "Stop", "P&amp;L"})
                h += cell(muted(QLatin1String(c)), qstrcmp(c, "Sell") != 0);
            h += QStringLiteral("</tr>");
            for (const auto& L : legs_) {
                const bool out = std::isfinite(L.exit);
                const double px = out ? L.exit : L.now, pnl = (L.entry - px) * lot;
                const bool hit = !out && std::isfinite(L.stop) && std::isfinite(L.now) && L.now >= L.stop;
                if (hit) at_stop << L.name;
                if (std::isfinite(pnl)) gross += pnl;
                else priced = false;
                const QString now = !std::isfinite(px) ? QStringLiteral("—")
                                    : !out             ? number(px, 2)
                                                       : number(px, 2) + (L.stopped ? QStringLiteral(" stopped ") : QStringLiteral(" out "))
                                                             + L.exit_t;
                h += QStringLiteral("<tr>") + cell(QStringLiteral("<b>%1</b>").arg(L.name), false)
                     + cell(std::isfinite(L.entry) ? number(L.entry, 2) : QStringLiteral("—"))
                     + cell(hit || L.stopped ? tint(now, theme_token::kDown) : now)
                     + cell(std::isfinite(L.stop) ? number(L.stop, 2) : QStringLiteral("2x"))
                     + cell(std::isfinite(pnl) ? tint(rupees(pnl), tone(pnl)) : QStringLiteral("—")) + QStringLiteral("</tr>");
            }
            h += QStringLiteral("</table>");
        }
        net_ = priced && t_.value(QStringLiteral("costs")).isDouble() ? gross - t_.value(QStringLiteral("costs")).toDouble() : kNone;
        if (!at_stop.isEmpty())
            h += QStringLiteral("<b>") + tint(at_stop.join(QStringLiteral(" and ")) + QStringLiteral(" at the stop: buy back now"), theme_token::kDown)
                 + QStringLiteral("</b><br>");
        if (std::isfinite(net_)) {
            h += QStringLiteral("<span style='font-size:15pt'><b>%1</b></span> after costs").arg(tint(rupees(net_), tone(net_)));
            if (state == QLatin1String("open")) h += muted(QStringLiteral(" · out at 15:25"));
            h += QStringLiteral("<br>");
        } else if (state == QLatin1String("planned")) {
            h += muted(QStringLiteral("Buy a leg back at 2x its price; the rest at 15:25.")) + QStringLiteral("<br>");
        }
        h += proof();
        if (h != shown_) text_->setText(shown_ = h);
    }

    [[nodiscard]] QString text() const { return shown_; }
    /// The idea's result right now after costs, NaN while it has none.
    [[nodiscard]] double net() const noexcept { return net_; }

private:
    static constexpr double kNone = std::numeric_limits<double>::quiet_NaN();
    struct Leg {
        QString name, sym, entry_t, exit_t;
        double entry = kNone, stop = kNone, now = kNone, exit = kNone;
        bool stopped = false;
    };

    [[nodiscard]] static QString number(double x, int dp) { return QLocale(QLocale::English).toString(x, 'f', dp); }
    /// "+₹1,674", "-₹2,548", "+₹5.5 L".
    [[nodiscard]] static QString rupees(double x) {
        const QString s = std::abs(x) >= 1e5 ? number(std::abs(x) / 1e5, 1) + QStringLiteral(" L") : number(std::abs(x), 0);
        return (x < 0 ? QStringLiteral("-₹") : QStringLiteral("+₹")) + s;
    }
    [[nodiscard]] static const char* tone(double x) { return x >= 0 ? theme_token::kUp : theme_token::kDown; }
    [[nodiscard]] static QString tint(const QString& t, const char* c) {
        return QStringLiteral("<span style='color:%1'>%2</span>").arg(QLatin1String(c), t);
    }
    [[nodiscard]] static QString muted(const QString& t) { return tint(t, theme_token::kTextMuted); }
    [[nodiscard]] static QString cell(const QString& t, bool right = true) {
        return QStringLiteral("<td align='%1'>%2</td>").arg(right ? QStringLiteral("right") : QStringLiteral("left"), t);
    }

    /// What the rule made: the backtest at the fills measured on FYERS minutes, then its live log.
    [[nodiscard]] QString proof() const {
        const QJsonObject b = t_.value(QStringLiteral("backtest")).toObject();
        if (!b.value(QStringLiteral("net_measured")).isDouble()) return {};
        QString s = muted(QStringLiteral("2023–26 at real fills: %1 a lot, %2% of days won, worst day %3")
                              .arg(rupees(b.value(QStringLiteral("net_measured")).toDouble()))
                              .arg(b.value(QStringLiteral("won_measured")).toDouble(), 0, 'f', 0)
                              .arg(rupees(b.value(QStringLiteral("worst_measured")).toDouble())));
        if (b.value(QStringLiteral("thin")).toBool())
            s += QStringLiteral("<br>") + tint(QStringLiteral("Thin: no profit left if fills are twice as bad"), theme_token::kWarn);
        const QJsonObject r = t_.value(QStringLiteral("record")).toObject();
        const int n = r.value(QStringLiteral("days")).toInt();
        s += QStringLiteral("<br>")
             + muted(n == 0 ? QStringLiteral("Live log: no finished day yet")
                            : QStringLiteral("Live log: %1 of %2 days won, %3")
                                  .arg(r.value(QStringLiteral("won")).toInt())
                                  .arg(n)
                                  .arg(rupees(r.value(QStringLiteral("net")).toDouble())));
        return s;
    }

    QString index_;
    QLabel* text_ = nullptr;
    QJsonObject t_;
    QDate day_, today_;
    std::vector<Leg> legs_;
    QString shown_;
    double net_ = kNone;
};

} // namespace altair::ui
