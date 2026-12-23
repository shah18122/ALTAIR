// desktop/oi_uses_table.hpp -- what the open interest is used for on the OI live tab, NIFTY and BANKNIFTY side
// by side: short straddles, short strangles, hedges with futures and naked positions, opened today or carried,
// each with its share and its sellers' profit or loss. Reads each index's "uses" key of live.json
// (ops/linux/oi_live.py; research/oi/uses.py says how the OI is split). The sizes move with the monitor's
// passes, the profit or loss of the strikes on the live feed with every tick.
#pragma once

#include "live_market.hpp"
#include "oi_common.hpp"

#include <QHash>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QLocale>
#include <QString>
#include <QStringList>
#include <QTableWidget>
#include <QVBoxLayout>
#include <QWidget>

#include <array>
#include <cmath>
#include <utility>
#include <vector>

namespace altair::ui {

class OiUsesTable final : public QWidget {
public:
    explicit OiUsesTable(const std::array<const char*, 2>& indices, QWidget* parent = nullptr) : QWidget(parent) {
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(0, 4, 0, 4);
        title_ = new QLabel(this);
        title_->setTextFormat(Qt::RichText);
        v->addWidget(title_);
        QStringList heads{QStringLiteral("Use")};
        for (const char* u : indices)
            heads << QLatin1String(u) + QStringLiteral(" opened today") << QLatin1String(u) + QStringLiteral(" carried")
                  << QStringLiteral("Sellers ₹");
        table_ = make_live_table(static_cast<int>(heads.size()), heads, this);
        table_->setVerticalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        table_->setToolTip(QStringLiteral(
            "OI that rose in the same 15 minutes counts as one position; the exchange never says who opened it.\n"
            "Straddle: a call and a put of one strike at the money. Strangle: calls above with puts below.\n"
            "Hedged: what is left, against new futures, by delta. Naked: the rest, spreads and hedges of shares included.\n"
            "Opened today: still open now. Carried: opened on earlier days, split the same way.\n"
            "Sellers ₹: profit or loss of the options' sellers at their average price (buyers have the opposite)."));
        v->addWidget(table_);
        set_uses(0, {}, {});
    }

    /// A pass: one index's "uses" (empty = the file has none) and the prices its contracts were marked at.
    void set_uses(std::size_t i, const QJsonObject& uses, const QJsonObject& px) {
        Side& s = sides_[i];
        s = {};
        s.near_only = !uses.isEmpty() && uses.value(QStringLiteral("far")).toInt() == 0;
        s.today = uses.value(QStringLiteral("today")).toDouble();
        s.carried = uses.value(QStringLiteral("carried")).toDouble();
        for (const auto& x : uses.value(QStringLiteral("rows")).toArray()) {
            const QJsonObject o = x.toObject();
            Row r;
            r.name = o.value(QStringLiteral("name")).toString();
            r.today = o.value(QStringLiteral("today")).toDouble();
            r.carried = o.value(QStringLiteral("carried")).toDouble();
            r.pnl = o.value(QStringLiteral("mtm")).toDouble(NAN);
            const QJsonObject d = o.value(QStringLiteral("d")).toObject();
            for (auto it = d.begin(); it != d.end(); ++it)
                if (px.contains(it.key())) {
                    r.points.emplace_back(it.key(), it.value().toArray().at(0).toDouble());
                    s.marks.insert(it.key(), {px.value(it.key()).toDouble(), NAN});
                }
            s.rows.push_back(std::move(r));
        }
        paint();
    }

    /// The contracts on the feed whose price moves a profit or loss here.
    [[nodiscard]] QStringList symbols() const {
        QStringList out;
        for (const Side& s : sides_) out << s.marks.keys();
        return out;
    }
    /// The feed's last price of one contract; paint() shows it.
    void live(const QString& sym, double price) {
        for (Side& s : sides_)
            if (const auto it = s.marks.find(sym); it != s.marks.end()) it->second = price;
    }

    void paint() {
        const Side& any = sides_[sides_[0].rows.empty() ? 1 : 0];
        setVisible(!any.rows.empty());
        if (any.rows.empty()) return;
        title_->setText(QStringLiteral("<b>What the OI is used for</b> · estimate: straddles, strangles and hedges at most, naked at least%1")
                            .arg(sides_[0].near_only || sides_[1].near_only
                                     ? QStringLiteral(" · opened today: only the strikes near the money") : QString()));
        int line = 0;
        std::array<double, 2> sum{0, 0};
        table_->setRowCount(static_cast<int>(any.rows.size()) + 1);
        for (std::size_t k = 0; k < any.rows.size(); ++k) {
            bool some = k + 1 < any.rows.size();        // the last row, "older", only when it is 1% or more
            for (const Side& s : sides_) some = some || (k < s.rows.size() && s.rows[k].carried >= 0.01 * s.carried && s.carried > 0);
            if (!some) continue;
            cell(line, 0, any.rows[k].name);
            for (std::size_t i = 0; i < sides_.size(); ++i) {
                const Side& s = sides_[i];
                const int c = 1 + 3 * static_cast<int>(i);
                const Row r = k < s.rows.size() ? s.rows[k] : Row{};
                double pnl = r.pnl;
                for (const auto& [sym, points] : r.points)
                    if (const auto& [base, now] = s.marks.value(sym); std::isfinite(now) && now > 0) pnl += points * (now - base);
                if (std::isfinite(pnl)) sum[i] += pnl;
                cell(line, c, size(r.today, s.today));
                cell(line, c + 1, size(r.carried, s.carried));
                cell(line, c + 2, rupees(pnl), oi_detail::tone(pnl));
            }
            ++line;
        }
        cell(line, 0, QStringLiteral("All open OI"));
        for (std::size_t i = 0; i < sides_.size(); ++i) {
            const int c = 1 + 3 * static_cast<int>(i);
            cell(line, c, size(sides_[i].today, 0));
            cell(line, c + 1, size(sides_[i].carried, 0));
            cell(line, c + 2, sides_[i].rows.empty() ? QStringLiteral("—") : rupees(sum[i]), oi_detail::tone(sum[i]));
        }
        table_->setRowCount(++line);
        table_->setFixedHeight(table_->horizontalHeader()->sizeHint().height() + line * table_->verticalHeader()->defaultSectionSize()
                               + 2 * table_->frameWidth());
    }

    [[nodiscard]] QTableWidget* table() const noexcept { return table_; }
    [[nodiscard]] QString title() const { return title_->text(); }

private:
    struct Row {
        QString name;
        double today = 0, carried = 0, pnl = NAN;
        std::vector<std::pair<QString, double>> points;   ///< contract on the feed, rupees per point
    };
    struct Side {
        bool near_only = false;   ///< no strike beyond the feed: FYERS's option chain did not answer
        double today = 0, carried = 0;
        std::vector<Row> rows;
        QHash<QString, std::pair<double, double>> marks;  ///< the price in the file, and the feed's since
    };

    void cell(int r, int c, const QString& t, const QColor& fg = oi_detail::plain()) {
        live_set(table_, r, c, t, fg);
        if (c == 0) table_->item(r, c)->setTextAlignment(Qt::AlignLeft | Qt::AlignVCenter);
    }
    /// "484.0 L · 15%"; without a whole to share, "484.0 L".
    [[nodiscard]] static QString size(double units, double all) {
        if (!(units > 0)) return QStringLiteral("—");
        const QLocale en(QLocale::English);
        const QString u = units >= 1e5 ? en.toString(units / 1e5, 'f', 1) + QStringLiteral(" L") : en.toString(units, 'f', 0);
        return all > 0 ? u + QStringLiteral(" · %1%").arg(std::lround(100 * units / all)) : u;
    }
    [[nodiscard]] static QString rupees(double x) {
        if (!std::isfinite(x)) return QStringLiteral("—");
        return (x > 0 ? QStringLiteral("+") : QString())
               + (std::abs(x) >= 1e7 ? QString::number(x / 1e7, 'f', 1) + QStringLiteral(" cr")
                                     : QString::number(x / 1e5, 'f', 1) + QStringLiteral(" L"));
    }

    QLabel* title_ = nullptr;
    QTableWidget* table_ = nullptr;
    std::array<Side, 2> sides_{};
};

} // namespace altair::ui
