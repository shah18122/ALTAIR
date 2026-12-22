// desktop/icons.hpp -- line icons for the sidebar and the app bar (UI v5).
//
// The sidebar used font glyphs (◉ ▤ ≡ ...), which render differently on every
// machine and read as placeholders. These are small stroke drawings on a
// 24 x 24 grid, drawn for ALTAIR, rendered once per colour through Qt SVG.
// Cold UI path only.
#pragma once

#include "theme.hpp"

#include <QByteArray>
#include <QHash>
#include <QIcon>
#include <QPainter>
#include <QPixmap>
#include <QString>
#include <QSvgRenderer>

namespace altair::ui {

namespace icon_detail {

/// The drawing (SVG body, stroke = currentColor) for an icon name.
[[nodiscard]] inline const char* body(const QString& name) {
    static const QHash<QString, const char*> k{
        {QStringLiteral("today"), "<path d='M4 11.5L12 4l8 7.5'/><path d='M6 10v10h12V10'/><path d='M10 20v-5h4v5'/>"},
        {QStringLiteral("terminal"), "<rect x='3' y='4' width='18' height='16' rx='2.5'/><path d='M7 10l3 2.5L7 15'/><path d='M13 15h4'/>"},
        {QStringLiteral("chain"), "<rect x='3' y='4' width='18' height='16' rx='2.5'/><path d='M3 9.5h18M3 14.5h18M12 4v16'/>"},
        {QStringLiteral("book"), "<path d='M4 6h9M4 10h14M4 14h7M4 18h12'/><circle cx='19' cy='6' r='1.2'/>"},
        {QStringLiteral("live"), "<path d='M3 12h4l2.5-6 5 12 2.5-6h4'/>"},
        {QStringLiteral("score"), "<path d='M5 20v-7M12 20V5M19 20v-10'/><path d='M3 20h18'/>"},
        {QStringLiteral("trades"), "<path d='M7 4L3.5 7.5 7 11'/><path d='M3.5 7.5H17'/><path d='M17 13l3.5 3.5L17 20'/><path d='M20.5 16.5H7'/>"},
        {QStringLiteral("vol"), "<path d='M2.5 13c2.5-7 4.5-7 7 0s4.5 7 7 0c1.2-3.2 2.5-4.6 5-4.5'/>"},
        {QStringLiteral("risk"), "<path d='M12 3l8 3v6c0 4.8-3.4 8-8 9-4.6-1-8-4.2-8-9V6z'/><path d='M9 12l2 2 4-4'/>"},
        {QStringLiteral("data"), "<ellipse cx='12' cy='6' rx='7' ry='2.8'/><path d='M5 6v12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6'/><path d='M5 12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8'/>"},
        {QStringLiteral("broker"), "<path d='M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1'/><path d='M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1'/>"},
        {QStringLiteral("log"), "<path d='M6 3h9l4 4v14H6z'/><path d='M15 3v4h4'/><path d='M9 12h6M9 16h4'/>"},
        {QStringLiteral("lab"), "<path d='M9.5 3h5M10.5 3v6.5L5 18.5A1.8 1.8 0 0 0 6.6 21h10.8a1.8 1.8 0 0 0 1.6-2.5L13.5 9.5V3'/><path d='M7.5 15h9'/>"},
        {QStringLiteral("search"), "<circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/>"},
        {QStringLiteral("help"), "<circle cx='12' cy='12' r='9'/><path d='M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.8'/><circle cx='12' cy='17.2' r='0.6'/>"},
        {QStringLiteral("layout"), "<rect x='3' y='4' width='18' height='16' rx='2.5'/><path d='M9.5 4v16M9.5 12H21'/>"},
        {QStringLiteral("simple"), "<path d='M4 7h10M18 7h2M4 17h4M12 17h8'/><circle cx='16' cy='7' r='2'/><circle cx='10' cy='17' r='2'/>"},
        {QStringLiteral("collapse"), "<path d='M14 6l-6 6 6 6'/>"},
        {QStringLiteral("expand"), "<path d='M10 6l6 6-6 6'/>"},
        {QStringLiteral("oi"), "<path d='M4 20V11M8 20V6M12 20v-6M16 20V9M20 20v-4'/>"},
        {QStringLiteral("surface"), "<path d='M3 17l5-3 4 2 5-5 4 2'/><path d='M3 12l5-4 4 2 5-5 4 2'/>"},
        {QStringLiteral("sim"), "<circle cx='12' cy='12' r='9'/><path d='M10 8.5v7l6-3.5z'/>"},
        {QStringLiteral("archive"), "<rect x='3' y='4' width='18' height='5' rx='1.5'/><path d='M5 9v10h14V9'/><path d='M10 13h4'/>"},
        {QStringLiteral("page"), "<circle cx='12' cy='12' r='2.2'/>"},
    };
    return k.value(name, "<circle cx='12' cy='12' r='2.2'/>");
}

} // namespace icon_detail

/// The icon name for a page (sidebar, palette). Lab pages share a dot.
[[nodiscard]] inline QString nav_icon_name(int page) {
    switch (page) {
    case 38: return QStringLiteral("today");
    case 2:  return QStringLiteral("terminal");
    case 45: return QStringLiteral("chain");
    case 42: return QStringLiteral("book");
    case 47: return QStringLiteral("live");
    case 32: return QStringLiteral("score");
    case 39: return QStringLiteral("trades");
    case 13: return QStringLiteral("vol");
    case 15: return QStringLiteral("risk");
    case 44: return QStringLiteral("data");
    case 34: return QStringLiteral("broker");
    case 41: return QStringLiteral("log");
    case 46: return QStringLiteral("sim");
    case 48: return QStringLiteral("oi");
    case 49: return QStringLiteral("surface");
    default: return QStringLiteral("page");
    }
}

/// One colour, `px` logical pixels, drawn at 2x for sharp edges on HiDPI.
[[nodiscard]] inline QPixmap line_pixmap(const QString& name, const QString& colour, int px = 18) {
    const QByteArray svg = QStringLiteral(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%1' "
        "stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>%2</svg>")
        .arg(colour, QString::fromLatin1(icon_detail::body(name))).toUtf8();
    QPixmap pm(px * 2, px * 2);
    pm.fill(Qt::transparent);
    QSvgRenderer r(svg);
    QPainter p(&pm);
    p.setRenderHint(QPainter::Antialiasing);
    r.render(&p);
    p.end();
    pm.setDevicePixelRatio(2.0);
    return pm;
}

/// Muted when idle, accent when selected or checked, bright on hover/active.
[[nodiscard]] inline QIcon line_icon(const QString& name, int px = 18) {
    using namespace theme_token;
    QIcon icon;
    icon.addPixmap(line_pixmap(name, QString::fromLatin1(kTextMuted), px), QIcon::Normal, QIcon::Off);
    icon.addPixmap(line_pixmap(name, QString::fromLatin1(kText), px), QIcon::Active, QIcon::Off);
    icon.addPixmap(line_pixmap(name, QString::fromLatin1(kAccentHi), px), QIcon::Selected, QIcon::Off);
    icon.addPixmap(line_pixmap(name, QString::fromLatin1(kAccentHi), px), QIcon::Normal, QIcon::On);
    icon.addPixmap(line_pixmap(name, QString::fromLatin1(kTextFaint), px), QIcon::Disabled, QIcon::Off);
    return icon;
}

} // namespace altair::ui
