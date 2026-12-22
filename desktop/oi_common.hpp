// desktop/oi_common.hpp -- formatting and colours shared by the OI views (today: the OI live tab,
// desktop/oi_live_panel.hpp, the only OI view since the nightly OI tab was removed 2026-12-22).
#pragma once

#include <QColor>
#include <QJsonValue>
#include <QLatin1String>
#include <QLocale>
#include <QString>

#include <cmath>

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
inline QColor tone(double x) {
    if (!std::isfinite(x) || x == 0) return {0xD0, 0xD6, 0xDE};
    return x > 0 ? QColor(0x5D, 0xC9, 0x8A) : QColor(0xE0, 0x6C, 0x6C);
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
    if (d > 0) return {0x5D, 0xC9, 0x8A};
    if (d < 0) return {0xE0, 0x6C, 0x6C};
    return {0xD0, 0xD6, 0xDE};
}
inline QString crore(const QJsonValue& v) {
    return v.isDouble() ? QLocale(QLocale::English).toString(v.toDouble() / 1e7, 'f', 1) + QStringLiteral(" cr") : QStringLiteral("—");
}

} // namespace altair::ui::oi_detail
