// desktop/theme.hpp -- one application-wide look, applied once in main().
//
// Before this, only the toolbar and a few panels styled themselves; every
// other control (tables, tabs, inputs, dialogs, scroll bars) fell back to the
// platform's light default, so each page was half dark terminal and half
// Windows 2000. This sets the Fusion style, a dark palette and one stylesheet
// built from a small set of web-style design tokens, so every standard
// control matches.
//
// Custom-painted widgets (chart, depth ladder, grid) keep their own painting.
// Colours that carry meaning (bid/ask, stale/fresh evidence) stay where they
// are set. A widget's own setStyleSheet() still wins over this one.
#pragma once

#include <QAbstractItemView>
#include <QApplication>
#include <QColor>
#include <QEvent>
#include <QFont>
#include <QPalette>
#include <QPushButton>
#include <QString>
#include <QStringList>
#include <QStyle>
#include <QStyleFactory>
#include <QVariant>
#include <QWidget>

namespace altair::ui {

/// Design tokens, UI v5 "Graphite" (2026-12-22): neutral graphite surfaces
/// with no colour cast, so green/red P&L is the loudest thing on screen, and
/// one violet accent for where you are and the main action.
namespace theme_token {
inline constexpr const char* kCanvas     = "#0C0D10";  // window background
inline constexpr const char* kSurface    = "#15171C";  // cards, headers, menus
inline constexpr const char* kSurfaceAlt = "#111317";  // alternate rows
inline constexpr const char* kRaised     = "#1E2128";  // buttons, hover
inline constexpr const char* kBorder     = "#282C35";
inline constexpr const char* kBorderHi   = "#3D4250";
inline constexpr const char* kText       = "#ECEEF2";
inline constexpr const char* kTextMuted  = "#9198A6";
inline constexpr const char* kTextFaint  = "#646B7A";
inline constexpr const char* kAccent     = "#8B8CF8";
inline constexpr const char* kAccentHi   = "#AEB0FF";
inline constexpr const char* kSelection  = "#2C2D5A";  // accent at 25% on surface
inline constexpr const char* kLink       = "#5AA9FF";
// Meaning. Up/ok, down/error, caution, information.
inline constexpr const char* kUp         = "#2EBD85";
inline constexpr const char* kDown       = "#F6465D";
inline constexpr const char* kWarn       = "#F0B429";
inline constexpr const char* kInfo       = "#5AA9FF";
inline constexpr const char* kLive       = "#E5384F";  // real money
inline constexpr const char* kHalted     = "#6B1A26";
inline constexpr const char* kSidebar    = "#08090B";  // sidebar, status bar
} // namespace theme_token

[[nodiscard]] inline QString app_style_sheet() {
    return QStringLiteral(R"QSS(
QToolTip { background:#1E2128; color:#ECEEF2; border:1px solid #3D4250; border-radius:6px; padding:6px 8px; }
QMainWindow, QDialog { background:#0C0D10; }

QMenuBar { background:#0C0D10; color:#ECEEF2; border:0; border-bottom:1px solid #1E2128; padding:2px 6px; }
QMenuBar::item { background:transparent; padding:6px 10px; border-radius:6px; }
QMenuBar::item:selected { background:#1E2128; color:#AEB0FF; }
QMenu { background:#15171C; color:#ECEEF2; border:1px solid #282C35; border-radius:8px; padding:6px; }
QMenu::item { padding:7px 24px 7px 12px; border-radius:6px; }
QMenu::item:selected { background:#1E2128; color:#AEB0FF; }
QMenu::item:disabled { color:#646B7A; }
QMenu::separator { height:1px; background:#282C35; margin:6px 8px; }

QToolBar { background:#0C0D10; border:0; border-bottom:1px solid #1E2128; padding:6px 10px; spacing:6px; }
QToolBar::separator { width:1px; background:#282C35; margin:4px 6px; }
QToolButton { color:#C9CDD6; background:transparent; border:1px solid transparent; border-radius:6px; padding:5px 10px; }
QToolButton:hover { background:#1E2128; color:#ECEEF2; }
QToolButton:pressed, QToolButton:checked { background:#252935; color:#AEB0FF; }
QToolButton:focus { border-color:#8B8CF8; }

QPushButton { color:#ECEEF2; background:#1A1D23; border:1px solid #2C3039; border-radius:7px; padding:6px 14px; min-height:18px; font-weight:600; }
QPushButton:hover { background:#22252D; border-color:#3D4250; }
QPushButton:pressed { background:#1A1D23; }
QPushButton:focus { border-color:#8B8CF8; }
QPushButton:default { background:#8B8CF8; color:#0C0D10; border-color:#8B8CF8; font-weight:600; }
QPushButton:default:hover { background:#AEB0FF; border-color:#AEB0FF; }
QPushButton:disabled, QToolButton:disabled { color:#646B7A; background:#15171C; border-color:#1E2128; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit, QComboBox {
    background:#0C0D10; color:#ECEEF2; border:1px solid #282C35; border-radius:6px; padding:5px 8px;
    selection-background-color:#2C2D5A; selection-color:#FFFFFF; }
QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover,
QDateEdit:hover, QTimeEdit:hover, QDateTimeEdit:hover, QComboBox:hover { border-color:#3D4250; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus, QComboBox:focus { border-color:#8B8CF8; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color:#646B7A; background:#15171C; }
QComboBox::drop-down { border:0; width:22px; }
QComboBox QAbstractItemView { background:#15171C; color:#ECEEF2; border:1px solid #282C35; outline:0; padding:4px;
    selection-background-color:#1E2128; selection-color:#AEB0FF; }

QTabWidget::pane { border:1px solid #23262E; border-radius:10px; top:-1px; background:#101216; }
QTabBar::tab { background:transparent; color:#9198A6; padding:8px 14px 7px 14px; border:0; border-bottom:2px solid transparent; margin:0 2px 0 0; font-weight:600; }
QTabBar::tab:hover { color:#ECEEF2; border-bottom-color:#3D4250; }
QTabBar::tab:selected { color:#ECEEF2; border-bottom-color:#8B8CF8; }
QTabBar::tab:disabled { color:#646B7A; }

QHeaderView { background:#14161B; border:0; border-top-left-radius:10px; border-top-right-radius:10px; }
QHeaderView::section { background:#14161B; color:#8A91A0; border:0; border-bottom:1px solid #282C35;
    border-right:1px solid #1B1E24; padding:7px 8px; font-weight:600; }
QTableCornerButton::section { background:#15171C; border:0; border-bottom:1px solid #282C35; }
QTableView, QTreeView, QListView { background:#101216; alternate-background-color:#13151A; color:#ECEEF2;
    border:1px solid #23262E; border-radius:10px; gridline-color:#1B1E24;
    selection-background-color:#2C2D5A; selection-color:#FFFFFF; outline:0; }
QListView::item { padding:4px 8px; min-height:24px; border-radius:6px; margin:1px 4px; }
QListView::item:hover { background:#15171C; }
QListView::item:selected { background:#2C2D5A; color:#FFFFFF; }

QScrollBar:vertical { background:transparent; width:12px; margin:0; }
QScrollBar:horizontal { background:transparent; height:12px; margin:0; }
QScrollBar::handle:vertical { background:#282C35; min-height:28px; border-radius:4px; margin:2px; }
QScrollBar::handle:horizontal { background:#282C35; min-width:28px; border-radius:4px; margin:2px; }
QScrollBar::handle:hover { background:#3D4250; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; border:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }

QGroupBox { background:#101216; border:1px solid #23262E; border-radius:10px; margin-top:16px; padding:14px 12px 12px 12px; }
QGroupBox::title { subcontrol-origin:margin; subcontrol-position:top left; left:12px; padding:0 6px; color:#9198A6; font-weight:600; }
QCheckBox, QRadioButton { spacing:8px; color:#ECEEF2; }

QProgressBar { background:#15171C; border:1px solid #282C35; border-radius:6px; text-align:center; color:#ECEEF2; min-height:14px; }
QProgressBar::chunk { background:#8B8CF8; border-radius:5px; }
QSlider::groove:horizontal { height:4px; background:#282C35; border-radius:2px; }
QSlider::handle:horizontal { background:#8B8CF8; width:14px; height:14px; margin:-5px 0; border-radius:7px; }

QSplitter::handle { background:#1E2128; }
QSplitter::handle:hover { background:#8B8CF8; }
QStatusBar { background:#08090B; color:#9198A6; border-top:1px solid #1B1E24; padding:0 6px; min-height:26px; }
QStatusBar::item { border:0; }
QDockWidget { color:#ECEEF2; }
QDockWidget::title { background:#15171C; padding:6px 10px; border-bottom:1px solid #282C35; }

/* ---- Variants: set with ui::set_variant(button, "primary"|"danger"|"quiet"|"buy"|"sell") ---- */
QPushButton:checked { background:#252935; color:#AEB0FF; border-color:#8B8CF8; }
QPushButton[variant="primary"] { background:#8B8CF8; color:#0C0D10; border-color:#8B8CF8; font-weight:600; }
QPushButton[variant="primary"]:hover { background:#AEB0FF; border-color:#AEB0FF; }
QPushButton[variant="danger"] { background:#E5384F; color:#FFFFFF; border-color:#E5384F; font-weight:600; }
QPushButton[variant="danger"]:hover { background:#F0566A; border-color:#F0566A; }
QPushButton[variant="quiet"] { background:transparent; color:#9198A6; border-color:transparent; }
QPushButton[variant="quiet"]:hover { background:#1E2128; color:#ECEEF2; }
QPushButton[variant="quiet"]:checked { background:#252935; color:#AEB0FF; }
QPushButton[variant="buy"] { background:#2F6FED; color:#FFFFFF; border-color:#2F6FED; font-weight:700; }
QPushButton[variant="buy"]:hover { background:#388BFD; border-color:#388BFD; }
QPushButton[variant="sell"] { background:#E5384F; color:#FFFFFF; border-color:#E5384F; font-weight:700; }
QPushButton[variant="sell"]:hover { background:#F0566A; border-color:#F0566A; }
QPushButton[variant="primary"]:disabled, QPushButton[variant="danger"]:disabled,
QPushButton[variant="buy"]:disabled, QPushButton[variant="sell"]:disabled { background:#1E2128; color:#646B7A; border-color:#282C35; }

/* The PAPER / LIVE switch. ui::set_variant(button, "paper"|"live"|"halted"). */
QPushButton[variant="paper"] { background:#12261A; color:#5FD4A0; border:1px solid #1F8A5F; font-weight:700; padding:5px 14px; }
QPushButton[variant="paper"]:hover { background:#173320; border-color:#2EBD85; }
QPushButton[variant="live"] { background:#E5384F; color:#FFFFFF; border:1px solid #F6465D; font-weight:700; padding:5px 14px; }
QPushButton[variant="halted"] { background:#6B1A26; color:#FFFFFF; border:1px solid #E5384F; font-weight:700; padding:5px 14px; }
QFrame#tradingModeBar { background:#1F8A5F; }
QFrame#tradingModeBar[mode="live"] { background:#E5384F; }
QFrame#tradingModeBar[mode="halted"] { background:#6B1A26; }

/* ---- Text roles: ui::set_role(label, "note"|"faint"|"error"|"warn"|"ok"|"info"|"kicker"|"title") ---- */
QLabel[role="note"] { color:#9198A6; }
QLabel[role="faint"] { color:#646B7A; }
QLabel[role="error"] { color:#F6465D; }
QLabel[role="warn"] { color:#F0B429; }
QLabel[role="ok"] { color:#2EBD85; }
QLabel[role="info"] { color:#8CC4FF; }
QLabel#sectionKicker, QLabel[role="kicker"] { color:#8B8CF8; font-weight:700; letter-spacing:1px; }
QLabel[role="title"] { color:#ECEEF2; font-size:15px; font-weight:700; }
/* Status pills: ui::set_role(label, "pill-ok"|"pill-warn"|"pill-bad"|"pill-halt"). */
QLabel[role="pill-ok"] { color:#FFFFFF; background:#1F8A5F; font-weight:700; border-radius:9px; padding:1px 10px; }
QLabel[role="pill-warn"] { color:#FFFFFF; background:#A86F05; font-weight:700; border-radius:9px; padding:1px 10px; }
QLabel[role="pill-bad"] { color:#FFFFFF; background:#E5384F; font-weight:700; border-radius:9px; padding:1px 10px; }
QLabel[role="pill-halt"] { color:#FFFFFF; background:#E5384F; font-weight:700; border-radius:9px; padding:1px 10px; }
/* Status-bar chips (feed, FYERS, token, recorder, engine): one shape for all,
   the coloured dot inside carries the state. ui::set_role(label, "chip"). */
QLabel[role="chip"] { color:#B4BAC6; background:transparent; border:1px solid #1E2128; border-radius:6px; padding:1px 8px; font-size:12px; }
/* Explanation banners above a panel: ui::set_role(label, "banner-info"|"banner-warn"). */
QLabel[role="banner-info"] { background:#0C2238; color:#C9E3FF; border:1px solid #1F4B7A; border-radius:8px; padding:10px 12px; }
QLabel[role="banner-warn"] { background:#2B2111; color:#F2DDB4; border:1px solid #6B4F1D; border-radius:8px; padding:10px 12px; }
/* Logs and reports: ui::set_role(edit, "log"). */
QPlainTextEdit[role="log"], QTextEdit[role="log"] { background:#08090B; color:#C9CDD6; border:1px solid #1E2128;
    border-radius:8px; font-family:"Cascadia Mono","Consolas","JetBrains Mono",monospace; font-size:12px; padding:6px; }
/* ---- App shell, UI v5 "Graphite" (2026-12-22) ----
   Sidebar (workspace_navigation.hpp) | app bar: crumb / title and the
   screen's tabs underneath on the left, global controls on the right |
   page | news | status bar (state chips only).
   Buttons, one hierarchy everywhere:
     primary  violet fill  the one main action of an area (Run, Save, Start)
     default  outlined     every other action
     quiet    text only    toolbars, secondary links
     danger   red fill     halts, kills, close-all
     buy/sell blue/red     order tickets only                                 */
QWidget#appHeader { background:#0C0D10; border-bottom:1px solid #1B1E24; }
QLabel#pageCrumb { color:#646B7A; font-size:13px; font-weight:600; }
QLabel#pageCrumbSep { color:#3D4250; font-size:13px; }
QLabel#pageTitle { color:#F7F8FA; font-size:17px; font-weight:700; }
QPushButton#headerSearch { color:#7D8493; background:#111317; border:1px solid #23262E; border-radius:8px;
    padding:6px 12px; min-width:170px; text-align:left; font-weight:500; }
QPushButton#headerSearch:hover { color:#ECEEF2; border-color:#3D4250; background:#15171C; }
QWidget#appHeader QPushButton#simpleSwitch, QWidget#appHeader QPushButton#simpleSwitch:checked {
    color:#C9CDD6; background:transparent; border:1px solid #23262E; border-radius:8px; padding:6px 12px; }
QWidget#appHeader QPushButton#simpleSwitch:hover { color:#ECEEF2; border-color:#3D4250; background:#15171C; }
QWidget#appHeader QPushButton#tradingModeSwitch { border-radius:8px; padding:6px 14px; }
QWidget#appHeader QToolButton { color:#C9CDD6; background:transparent; border:1px solid transparent; border-radius:8px;
    padding:6px 8px; }
QWidget#appHeader QToolButton:hover { color:#ECEEF2; background:#15171C; border-color:#23262E; }
QWidget#appHeader QToolButton::menu-indicator { image:none; width:0; }
QWidget#appHeader QPushButton, QWidget#appHeader QToolButton { min-height:20px; }
QTabBar#screenTabs { background:transparent; border:0; }
QTabBar#screenTabs::tab { color:#8A91A0; background:transparent; border:0; border-bottom:2px solid transparent;
    padding:6px 2px 8px 2px; margin:0 22px 0 0; font-weight:600; }
QTabBar#screenTabs::tab:selected { color:#F7F8FA; border-bottom-color:#8B8CF8; }
QTabBar#screenTabs::tab:hover:!selected { color:#ECEEF2; border-bottom-color:#3D4250; }
QWidget#atlasBackBar { background:#111317; border-bottom:1px solid #1E2128; }
QWidget#atlasBackBar QPushButton { color:#AEB0FF; background:transparent; border:1px solid #282C35; border-radius:6px; padding:4px 10px; }
QWidget#atlasBackBar QPushButton:hover { border-color:#8B8CF8; }
QStatusBar QLabel { padding:0 4px; }
QStatusBar QLabel[role="chip"] { margin:3px 2px; }

/* A thin vertical rule between groups in a strip. */
QFrame[role="rule"] { background:#282C35; border:0; min-width:1px; max-width:1px; margin:4px 2px; }
)QSS");
}

[[nodiscard]] inline QPalette app_palette() {
    using namespace theme_token;
    QPalette p;
    const QColor canvas{kCanvas}, surface{kSurface}, alt{kSurfaceAlt}, raised{kRaised};
    const QColor text{kText}, faint{kTextFaint};
    p.setColor(QPalette::Window, canvas);
    p.setColor(QPalette::WindowText, text);
    p.setColor(QPalette::Base, canvas);
    p.setColor(QPalette::AlternateBase, alt);
    p.setColor(QPalette::ToolTipBase, raised);
    p.setColor(QPalette::ToolTipText, text);
    p.setColor(QPalette::PlaceholderText, faint);
    p.setColor(QPalette::Text, text);
    p.setColor(QPalette::Button, raised);
    p.setColor(QPalette::ButtonText, text);
    p.setColor(QPalette::BrightText, QColor{Qt::white});
    p.setColor(QPalette::Light, QColor{kBorderHi});
    p.setColor(QPalette::Midlight, QColor{kBorder});
    p.setColor(QPalette::Mid, QColor{kBorder});
    p.setColor(QPalette::Dark, surface);
    p.setColor(QPalette::Shadow, QColor{"#010409"});
    p.setColor(QPalette::Highlight, QColor{kSelection});
    p.setColor(QPalette::HighlightedText, QColor{Qt::white});
    p.setColor(QPalette::Link, QColor{kLink});
    p.setColor(QPalette::LinkVisited, QColor{kLink});
    for (const auto role : {QPalette::WindowText, QPalette::Text, QPalette::ButtonText})
        p.setColor(QPalette::Disabled, role, faint);
    p.setColor(QPalette::Disabled, QPalette::Base, surface);
    p.setColor(QPalette::Disabled, QPalette::Button, surface);
    return p;
}

/// Re-apply the stylesheet to `w` after a dynamic property changed. Cheap: one
/// widget, not the whole window.
inline void repolish(QWidget* w) {
    if (w == nullptr) return;
    w->style()->unpolish(w);
    w->style()->polish(w);
    w->update();
}

/// Set a styling property and repolish only when it actually changed, so a
/// status refreshed every 500 ms costs nothing while it stays the same.
inline void set_style_property(QWidget* w, const char* name, const QString& value) {
    if (w == nullptr || w->property(name).toString() == value) return;
    w->setProperty(name, value);
    repolish(w);
}
inline void set_variant(QWidget* w, const QString& v) { set_style_property(w, "variant", v); }
inline void set_role(QWidget* w, const QString& r) { set_style_property(w, "role", r); }

/// setStyleSheet() re-polishes the widget and its children even when the
/// text is identical; this skips that when nothing changed.
inline void set_style_sheet_if_changed(QWidget* w, const QString& css) {
    if (w != nullptr && w->styleSheet() != css) w->setStyleSheet(css);
}

/// The button hierarchy in one place (UI v3). A button no page gave a
/// variant gets one from what it does, so every page follows the same rule
/// without each page restyling itself: destructive -> danger, the main action
/// of a panel (run, train, save, log in, install) -> primary, the rest stay
/// outlined. Only the look changes; no button does anything different.
[[nodiscard]] inline QString button_variant_for(const QString& raw) {
    const QString t = raw.trimmed().remove(QLatin1Char('&'));
    static const char* const danger[] = {"Cancel all", "Cancel selected", "Square off", "Close all",
                                         "REQUEST HALT", "Delete", "■ Stop"};
    static const char* const primary[] = {"Run", "Train", "Build", "Save", "Log in", "Fetch", "Install",
                                          "Start SIM", "1 ·", "2 ·"};
    for (const char* d : danger)
        if (t.startsWith(QString::fromUtf8(d), Qt::CaseInsensitive)) return QStringLiteral("danger");
    if (t.startsWith(QStringLiteral("Save as")) || t.startsWith(QStringLiteral("Save export"))) return {};
    for (const char* p : primary)
        if (t.startsWith(QString::fromUtf8(p))) return QStringLiteral("primary");
    return {};
}

/// Pixel scrolling for every list and table: Qt's default jumps a whole row
/// per wheel notch, which reads as stutter on a long watch or option chain.
/// Also gives an unstyled button its variant (button_variant_for).
class SmoothScrolling final : public QObject {
public:
    using QObject::QObject;
protected:
    bool eventFilter(QObject* o, QEvent* e) override {
        if (e->type() == QEvent::Polish) {
            if (auto* v = qobject_cast<QAbstractItemView*>(o)) {
                v->setVerticalScrollMode(QAbstractItemView::ScrollPerPixel);
                v->setHorizontalScrollMode(QAbstractItemView::ScrollPerPixel);
            } else if (auto* b = qobject_cast<QPushButton*>(o)) {
                if (!b->property("variant").isValid() && b->styleSheet().isEmpty()) {
                    const QString v = button_variant_for(b->text());
                    // The style polished before this event; re-polish once
                    // so the [variant] rule applies (no Polish event again).
                    b->setProperty("variant", v.isEmpty() ? QStringLiteral("default") : v);
                    if (!v.isEmpty()) repolish(b);
                }
            }
        }
        return false;
    }
};

/// Fusion + dark palette + stylesheet + a modern UI font stack.
inline void apply_app_theme(QApplication& app) {
    if (auto* fusion = QStyleFactory::create(QStringLiteral("Fusion")))
        QApplication::setStyle(fusion);
    QApplication::setPalette(app_palette());
    QFont font = QApplication::font();
    font.setFamilies({QStringLiteral("Inter"), QStringLiteral("Segoe UI Variable Text"),
                      QStringLiteral("Segoe UI"), QStringLiteral("SF Pro Text"),
                      QStringLiteral("Helvetica Neue"), QStringLiteral("Arial")});
    if (font.pointSizeF() > 0 && font.pointSizeF() < 10.0) font.setPointSizeF(10.0);
    QApplication::setFont(font);
    app.setStyleSheet(app_style_sheet());
    app.installEventFilter(new SmoothScrolling(&app));
}

} // namespace altair::ui
