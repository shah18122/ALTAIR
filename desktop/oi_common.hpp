// desktop/oi_common.hpp -- formatting and colours shared by the OI views (today: the OI live tab,
// desktop/oi_live_panel.hpp, the only OI view since the nightly OI tab was removed 2026-12-22).
#pragma once

#include "theme.hpp"

#include <QColor>
#include <QJsonValue>
#include <QLatin1String>
#include <QLocale>
#include <QString>

#include <cmath>

namespace altair::ui {
inline constexpr const char* kOiLiveJson = "data/live/oi_monitor/live.json";   ///< written by ops/linux/oi_live.py every pass
}

namespace altair::ui::oi_detail {

inline QString num(const QJsonValue& v, int dp = 0) {
    if (!v.isDouble()) return QStringLiteral("—");
    return QLocale(QLocale::English).toString(v.toDouble(), 'f', dp);
}
inline QString signed_num(const QJsonValue& v) {
    if (!v.isDouble()) return QStringLiteral("—");
    const double x = v.toDouble();
    return (x > 0 ? QStringLiteral("+") : QString()) + QLocale(QLocale::English).toString(x, 'f', 0);
}
inline QColor plain() { return {QLatin1String(theme_token::kText)}; }
inline QColor good() { return {QLatin1String(theme_token::kUp)}; }
inline QColor bad() { return {QLatin1String(theme_token::kDown)}; }
/// Green above zero, red below, plain for zero or no number.
inline QColor tone(double x) {
    if (!std::isfinite(x) || x == 0) return plain();
    return x > 0 ? good() : bad();
}
/// What a build-up class says about the INDEX: +1 bullish, -1 bearish, 0 none. On a future or a
/// call the premium moves with the index; on a put it moves against it, so put long build-up
/// (puts bought) is bearish and put short build-up (puts written) bullish. Same rule as
/// research/oi/positioning.py market_direction().
inline int build_direction(const QString& b, bool put = false) {
    int d = 0;
    if (b == QLatin1String("long build-up") || b == QLatin1String("short covering")) d = 1;
    else if (b == QLatin1String("short build-up") || b == QLatin1String("long unwinding")) d = -1;
    return put ? -d : d;
}
/// Green for a class that leans bullish for the index, red for bearish (puts inverted).
inline QColor build_tone(const QString& b, bool put = false) {
    const int d = build_direction(b, put);
    return d > 0 ? good() : d < 0 ? bad() : plain();
}
inline QString crore(const QJsonValue& v) {
    return v.isDouble() ? QLocale(QLocale::English).toString(v.toDouble() / 1e7, 'f', 1) + QStringLiteral(" cr") : QStringLiteral("—");
}

} // namespace altair::ui::oi_detail
