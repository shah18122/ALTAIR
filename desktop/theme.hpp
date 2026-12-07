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

/// Design tokens. Neutral dark surfaces, one accent (Altair amber).
namespace theme_token {
inline constexpr const char* kCanvas     = "#0B1220";  // window background
inline constexpr const char* kSurface    = "#121C30";  // cards, headers, menus
inline constexpr const char* kSurfaceAlt = "#0F1829";  // alternate rows
inline constexpr const char* kRaised     = "#1A2742";  // buttons, hover
inline constexpr const char* kBorder     = "#24324F";
inline constexpr const char* kBorderHi   = "#3A4C72";
inline constexpr const char* kText       = "#E8EEFA";
inline constexpr const char* kTextMuted  = "#8C9AB8";
inline constexpr const char* kTextFaint  = "#64739A";
inline constexpr const char* kAccent     = "#2DD4BF";
inline constexpr const char* kAccentHi   = "#5EEAD4";
inline constexpr const char* kSelection  = "#134E4A";  // accent at 25% on surface
inline constexpr const char* kLink       = "#58A6FF";
// Meaning. Up/ok, down/error, caution, information.
inline constexpr const char* kUp         = "#3FB950";
inline constexpr const char* kDown       = "#F85149";
inline constexpr const char* kWarn       = "#D29922";
inline constexpr const char* kInfo       = "#58A6FF";
inline constexpr const char* kLive       = "#DA3633";  // real money
inline constexpr const char* kHalted     = "#6E1B1B";
} // namespace theme_token

[[nodiscard]] inline QString app_style_sheet() {
    return QStringLiteral(R"QSS(
QToolTip { background:#1A2742; color:#E8EEFA; border:1px solid #3A4C72; border-radius:6px; padding:6px 8px; }
QMainWindow, QDialog { background:#0B1220; }

QMenuBar { background:#0B1220; color:#E8EEFA; border:0; border-bottom:1px solid #1A2742; padding:2px 6px; }
QMenuBar::item { background:transparent; padding:6px 10px; border-radius:6px; }
QMenuBar::item:selected { background:#1A2742; color:#5EEAD4; }
QMenu { background:#121C30; color:#E8EEFA; border:1px solid #24324F; border-radius:8px; padding:6px; }
QMenu::item { padding:7px 24px 7px 12px; border-radius:6px; }
QMenu::item:selected { background:#1A2742; color:#5EEAD4; }
QMenu::item:disabled { color:#64739A; }
QMenu::separator { height:1px; background:#24324F; margin:6px 8px; }

QToolBar { background:#0B1220; border:0; border-bottom:1px solid #1A2742; padding:6px 10px; spacing:6px; }
QToolBar::separator { width:1px; background:#24324F; margin:4px 6px; }
QToolButton { color:#C5D0E6; background:transparent; border:1px solid transparent; border-radius:6px; padding:5px 10px; }
QToolButton:hover { background:#1A2742; color:#E8EEFA; }
QToolButton:pressed, QToolButton:checked { background:#22304F; color:#5EEAD4; }
QToolButton:focus { border-color:#2DD4BF; }

QPushButton { color:#E8EEFA; background:#16223A; border:1px solid #2B3A5C; border-radius:8px; padding:7px 16px; min-height:18px; font-weight:600; }
QPushButton:hover { background:#22304F; border-color:#8C9AB8; }
QPushButton:pressed { background:#16223A; }
QPushButton:focus { border-color:#2DD4BF; }
QPushButton:default { background:#2DD4BF; color:#0B1220; border-color:#2DD4BF; font-weight:600; }
QPushButton:default:hover { background:#5EEAD4; border-color:#5EEAD4; }
QPushButton:disabled, QToolButton:disabled { color:#64739A; background:#121C30; border-color:#1A2742; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit, QComboBox {
    background:#0B1220; color:#E8EEFA; border:1px solid #24324F; border-radius:6px; padding:5px 8px;
    selection-background-color:#134E4A; selection-color:#FFFFFF; }
QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover,
QDateEdit:hover, QTimeEdit:hover, QDateTimeEdit:hover, QComboBox:hover { border-color:#3A4C72; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus, QComboBox:focus { border-color:#2DD4BF; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color:#64739A; background:#121C30; }
QComboBox::drop-down { border:0; width:22px; }
QComboBox QAbstractItemView { background:#121C30; color:#E8EEFA; border:1px solid #24324F; outline:0; padding:4px;
    selection-background-color:#1A2742; selection-color:#5EEAD4; }

QTabWidget::pane { border:1px solid #24324F; border-radius:12px; top:-1px; background:#0E1729; }
QTabBar::tab { background:transparent; color:#8C9AB8; padding:7px 14px; border:1px solid transparent; border-radius:8px; margin:4px 4px 6px 0; font-weight:600; }
QTabBar::tab:hover { color:#E8EEFA; background:#121C30; }
QTabBar::tab:selected { color:#5EEAD4; background:#123A3F; border-color:#1F5F5A; }
QTabBar::tab:disabled { color:#64739A; }

QHeaderView { background:#13203A; border:0; border-top-left-radius:12px; border-top-right-radius:12px; }
QHeaderView::section { background:#13203A; color:#9FB0D0; border:0; border-bottom:1px solid #24324F;
    border-right:1px solid #1A2742; padding:6px 8px; font-weight:600; }
QTableCornerButton::section { background:#121C30; border:0; border-bottom:1px solid #24324F; }
QTableView, QTreeView, QListView { background:#0E1729; alternate-background-color:#111C31; color:#E8EEFA;
    border:1px solid #24324F; border-radius:12px; gridline-color:#1A2742;
    selection-background-color:#134E4A; selection-color:#FFFFFF; outline:0; }
QListView::item { padding:4px 8px; min-height:24px; border-radius:6px; margin:1px 4px; }
QListView::item:hover { background:#121C30; }
QListView::item:selected { background:#134E4A; color:#FFFFFF; }

QScrollBar:vertical { background:transparent; width:12px; margin:0; }
QScrollBar:horizontal { background:transparent; height:12px; margin:0; }
QScrollBar::handle:vertical { background:#24324F; min-height:28px; border-radius:4px; margin:2px; }
QScrollBar::handle:horizontal { background:#24324F; min-width:28px; border-radius:4px; margin:2px; }
QScrollBar::handle:hover { background:#3A4C72; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; border:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }

QGroupBox { background:#0E1729; border:1px solid #24324F; border-radius:14px; margin-top:16px; padding:14px 12px 12px 12px; }
QGroupBox::title { subcontrol-origin:margin; subcontrol-position:top left; left:12px; padding:0 6px; color:#8C9AB8; font-weight:600; }
QCheckBox, QRadioButton { spacing:8px; color:#E8EEFA; }

QProgressBar { background:#121C30; border:1px solid #24324F; border-radius:6px; text-align:center; color:#E8EEFA; min-height:14px; }
QProgressBar::chunk { background:#2DD4BF; border-radius:5px; }
QSlider::groove:horizontal { height:4px; background:#24324F; border-radius:2px; }
QSlider::handle:horizontal { background:#2DD4BF; width:14px; height:14px; margin:-5px 0; border-radius:7px; }

QSplitter::handle { background:#1A2742; }
QSplitter::handle:hover { background:#2DD4BF; }
QStatusBar { background:#080E1A; color:#8C9AB8; border-top:1px solid #1A2742; padding:0 6px; }
QStatusBar::item { border:0; }
QDockWidget { color:#E8EEFA; }
QDockWidget::title { background:#121C30; padding:6px 10px; border-bottom:1px solid #24324F; }

/* ---- Variants: set with ui::set_variant(button, "primary"|"danger"|"quiet"|"buy"|"sell") ---- */
QPushButton:checked { background:#22304F; color:#5EEAD4; border-color:#2DD4BF; }
QPushButton[variant="primary"] { background:#2DD4BF; color:#0B1220; border-color:#2DD4BF; font-weight:600; }
QPushButton[variant="primary"]:hover { background:#5EEAD4; border-color:#5EEAD4; }
QPushButton[variant="danger"] { background:#DA3633; color:#FFFFFF; border-color:#DA3633; font-weight:600; }
QPushButton[variant="danger"]:hover { background:#E5534B; border-color:#E5534B; }
QPushButton[variant="quiet"] { background:transparent; color:#8C9AB8; border-color:transparent; }
QPushButton[variant="quiet"]:hover { background:#1A2742; color:#E8EEFA; }
QPushButton[variant="quiet"]:checked { background:#22304F; color:#5EEAD4; }
QPushButton[variant="buy"] { background:#1F6FEB; color:#FFFFFF; border-color:#1F6FEB; font-weight:700; }
QPushButton[variant="buy"]:hover { background:#388BFD; border-color:#388BFD; }
QPushButton[variant="sell"] { background:#DA3633; color:#FFFFFF; border-color:#DA3633; font-weight:700; }
QPushButton[variant="sell"]:hover { background:#E5534B; border-color:#E5534B; }
QPushButton[variant="primary"]:disabled, QPushButton[variant="danger"]:disabled,
QPushButton[variant="buy"]:disabled, QPushButton[variant="sell"]:disabled { background:#1A2742; color:#64739A; border-color:#24324F; }

/* The PAPER / LIVE switch. ui::set_variant(button, "paper"|"live"|"halted"). */
QPushButton[variant="paper"] { background:#12261A; color:#7EE787; border:1px solid #238636; font-weight:700; padding:5px 14px; }
QPushButton[variant="paper"]:hover { background:#173320; border-color:#3FB950; }
QPushButton[variant="live"] { background:#DA3633; color:#FFFFFF; border:1px solid #F85149; font-weight:700; padding:5px 14px; }
QPushButton[variant="halted"] { background:#6E1B1B; color:#FFFFFF; border:1px solid #DA3633; font-weight:700; padding:5px 14px; }
QFrame#tradingModeBar { background:#238636; }
QFrame#tradingModeBar[mode="live"] { background:#DA3633; }
QFrame#tradingModeBar[mode="halted"] { background:#6E1B1B; }

/* ---- Text roles: ui::set_role(label, "note"|"faint"|"error"|"warn"|"ok"|"info"|"kicker"|"title") ---- */
QLabel[role="note"] { color:#8C9AB8; }
QLabel[role="faint"] { color:#64739A; }
QLabel[role="error"] { color:#F85149; }
QLabel[role="warn"] { color:#D29922; }
QLabel[role="ok"] { color:#3FB950; }
QLabel[role="info"] { color:#79C0FF; }
QLabel#sectionKicker, QLabel[role="kicker"] { color:#2DD4BF; font-weight:700; letter-spacing:1px; }
QLabel[role="title"] { color:#E8EEFA; font-size:15px; font-weight:700; }
/* Status pills: ui::set_role(label, "pill-ok"|"pill-warn"|"pill-bad"|"pill-halt"). */
QLabel[role="pill-ok"] { color:#FFFFFF; background:#238636; font-weight:700; border-radius:9px; padding:1px 10px; }
QLabel[role="pill-warn"] { color:#FFFFFF; background:#9E6A03; font-weight:700; border-radius:9px; padding:1px 10px; }
QLabel[role="pill-bad"] { color:#FFFFFF; background:#DA3633; font-weight:700; border-radius:9px; padding:1px 10px; }
QLabel[role="pill-halt"] { color:#FFFFFF; background:#DA3633; font-weight:700; border-radius:9px; padding:1px 10px; }
/* Status-bar chips (feed, FYERS, token, recorder, engine): one shape for all,
   the coloured dot inside carries the state. ui::set_role(label, "chip"). */
QLabel[role="chip"] { color:#B6C3DD; background:#121C30; border:1px solid #24324F; border-radius:9px; padding:1px 10px; }
/* Explanation banners above a panel: ui::set_role(label, "banner-info"|"banner-warn"). */
QLabel[role="banner-info"] { background:#0C2238; color:#C9E3FF; border:1px solid #1F4B7A; border-radius:8px; padding:10px 12px; }
QLabel[role="banner-warn"] { background:#2B2111; color:#F2DDB4; border:1px solid #6B4F1D; border-radius:8px; padding:10px 12px; }
/* Logs and reports: ui::set_role(edit, "log"). */
QPlainTextEdit[role="log"], QTextEdit[role="log"] { background:#080E1A; color:#C5D0E6; border:1px solid #1A2742;
    border-radius:8px; font-family:"Cascadia Mono","Consolas","JetBrains Mono",monospace; font-size:12px; padding:6px; }
/* ---- App shell, UI v3 (2026-12-07) ----
   Sidebar (workspace_navigation.hpp) | app bar: crumb + title left, global
   controls right | screen tabs | page | news | status bar (state chips only).
   Buttons, one hierarchy everywhere:
     primary  amber fill   the one main action of an area (Run, Save, Start)
     default  outlined     every other action
     quiet    text only    toolbars, secondary links
     danger   red fill     halts, kills, close-all
     buy/sell blue/red     order tickets only                                 */
QWidget#appHeader { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0E1A2E,stop:1 #0B1220); border-bottom:1px solid #1A2742; }
QLabel#pageCrumb { color:#2DD4BF; font-size:10px; font-weight:700; letter-spacing:1.5px; }
QLabel#pageTitle { color:#F4F7FD; font-size:21px; font-weight:700; }
QPushButton#headerSearch { color:#8C9AB8; background:#0F1829; border:1px solid #24324F; border-radius:17px;
    padding:7px 16px; min-width:240px; text-align:left; }
QPushButton#headerSearch:hover { color:#E8EEFA; border-color:#3A4C72; background:#121C30; }
QWidget#appHeader QPushButton#simpleSwitch, QWidget#appHeader QPushButton#simpleSwitch:checked {
    color:#C5D0E6; background:#121C30; border:1px solid #24324F; border-radius:17px; padding:7px 14px; }
QWidget#appHeader QPushButton#tradingModeSwitch { border-radius:17px; padding:7px 16px; }
QWidget#appHeader QPushButton#simpleSwitch:hover { color:#E8EEFA; border-color:#3A4C72; }
QWidget#appHeader QToolButton { color:#C5D0E6; background:#121C30; border:1px solid #24324F; border-radius:17px;
    padding:7px 14px; }
QWidget#appHeader QToolButton:hover { color:#E8EEFA; border-color:#3A4C72; }
QWidget#appHeader QToolButton::menu-indicator { image:none; width:0; }
QWidget#appHeader QPushButton, QWidget#appHeader QToolButton { min-height:20px; }
QTabBar#screenTabs { background:#0B1220; border:0; }
QTabBar#screenTabs::tab { color:#8C9AB8; background:#0F1829; border:1px solid #24324F; border-radius:0;
    padding:7px 18px; margin:10px 0 6px 0; font-weight:600; }
QTabBar#screenTabs::tab:first { border-top-left-radius:9px; border-bottom-left-radius:9px; margin-left:20px; }
QTabBar#screenTabs::tab:last { border-top-right-radius:9px; border-bottom-right-radius:9px; }
QTabBar#screenTabs::tab:only-one { border-radius:9px; margin-left:20px; }
QTabBar#screenTabs::tab:selected { color:#0B1220; background:#2DD4BF; border-color:#2DD4BF; }
QTabBar#screenTabs::tab:hover:!selected { color:#E8EEFA; background:#16223A; }
QWidget#atlasBackBar { background:#0F1829; border-bottom:1px solid #1A2742; }
QWidget#atlasBackBar QPushButton { color:#5EEAD4; background:transparent; border:1px solid #24324F; border-radius:6px; padding:4px 10px; }
QWidget#atlasBackBar QPushButton:hover { border-color:#2DD4BF; }
QStatusBar QLabel { padding:0 4px; }
QStatusBar QLabel[role="chip"] { margin:3px 2px; }

/* A thin vertical rule between groups in a strip. */
QFrame[role="rule"] { background:#24324F; border:0; min-width:1px; max-width:1px; margin:4px 2px; }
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
