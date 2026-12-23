// desktop/start_page.hpp -- Start here: ALTAIR in plain words.
//
// UI v5 (2026-12-22): a dashboard, no jargon:
//   * Four tiles: Prices, Orders (PAPER / LIVE / HALTED), Models, Alerts --
//     read every few seconds from the files the feed, the engine and the LIVE
//     switch write (data/live/feed_status.json, data/live/engine_state.json,
//     data/live_trading.json, data/kill_request.json, data/live/ops_alerts.json).
//   * Go to: ten of the main screens, in the sidebar's order, one click each.
//   * Right now: the same state in one line each.
//
// Reads files; places nothing.

#pragma once

#include "kill_switch.hpp"
#include "live_trading.hpp"
#include "icons.hpp"
#include "simple_mode.hpp"
#include "theme.hpp"
#include "verdicts.hpp"

#include <QDateTime>
#include <QFile>
#include <QFileInfo>
#include <QFrame>
#include <QGridLayout>
#include <QTimeZone>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QPushButton>
#include <QScrollArea>
#include <QTimer>
#include <QVBoxLayout>

#include <functional>
#include <vector>

namespace altair::ui {

namespace start_detail {

[[nodiscard]] inline QJsonObject read_json(const QString& path, qint64* age_s = nullptr) {
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) return {};
    if (age_s != nullptr) *age_s = QDateTime::currentSecsSinceEpoch() - QFileInfo(f).lastModified().toSecsSinceEpoch();
    return QJsonDocument::fromJson(f.readAll()).object();
}

[[nodiscard]] inline QString dot(const char* colour, const QString& text) {
    return QStringLiteral("<span style='color:%1'>●</span> %2").arg(QString::fromLatin1(colour), text);
}

} // namespace start_detail

/// What the Today page shows, read once from the files (see the header).
struct StartState {
    int feed = 0;                 ///< 0 not running, 1 simulation, 2 live
    QString feed_source, feed_state;
    QStringList alerts;           ///< "KEY|since|text"
    bool halted = false, armed = false;
    QString armed_by;
    bool models_running = false;
    int models = 0, in_position = 0, sitting_out = 0;
    QString entries_stopped;
};

/// `now_unix`: the wall clock.
[[nodiscard]] inline StartState read_start_state(const QString& root, qint64 now_unix) {
    using namespace start_detail;
    StartState st;
    qint64 feed_age = 0;
    const QJsonObject feed = read_json(root + QStringLiteral("/data/live/feed_status.json"), &feed_age);
    if (!feed.isEmpty() && feed_age <= 120) {
        st.feed_source = feed.value(QStringLiteral("source")).toString().toUpper();
        st.feed_state = feed.value(QStringLiteral("state")).toString();
        st.feed = st.feed_source == QLatin1String("SIM") ? 1 : 2;
    }
    // Same-day ops alerts (ops/linux/ops_alerts.py): a dead feed or a failed data push.
    const QJsonObject alerts = read_json(root + QStringLiteral("/data/live/ops_alerts.json"))
                                   .value(QStringLiteral("alerts")).toObject();
    for (auto it = alerts.begin(); it != alerts.end(); ++it) {
        const QJsonObject a = it.value().toObject();
        st.alerts << it.key().toUpper() + QLatin1Char('|') + a.value(QStringLiteral("since")).toString()
                         + QLatin1Char('|') + a.value(QStringLiteral("text")).toString();
    }
    const LiveTradingArm arm = read_live_arm(root + QStringLiteral("/data/live_trading.json"), now_unix);
    // Fail-safe, as everywhere: a halt file that cannot be read counts as a halt.
    st.halted = read_kill_request(root + QStringLiteral("/data/kill_request.json")).halted();
    st.armed = arm.armed;
    st.armed_by = arm.by;
    qint64 eng_age = 0;
    const QJsonObject eng = read_json(root + QStringLiteral("/data/live/engine_state.json"), &eng_age);
    if (!eng.isEmpty() && eng_age <= 30) {
        st.models_running = true;
        const QJsonArray ms = eng.value(QStringLiteral("models")).toArray();
        st.models = static_cast<int>(ms.size());
        for (const auto& v : ms) {
            const QString s = v.toObject().value(QStringLiteral("state")).toString();
            if (s == QLatin1String("in position")) ++st.in_position;
            if (s == QLatin1String("abstaining")) ++st.sitting_out;
        }
        st.entries_stopped = eng.value(QStringLiteral("halt")).toString();
    }
    return st;
}

/// "Right now" in words, one line each.
[[nodiscard]] inline QString start_now_html(const StartState& st) {
    using namespace start_detail;
    QStringList lines;
    for (const QString& a : st.alerts) {
        const QStringList f = a.split(QLatin1Char('|'));
        lines << dot("#FF7A85", QStringLiteral("<b>ALERT %1</b> since %2: %3")
                                    .arg(f.value(0).toHtmlEscaped(), f.value(1).toHtmlEscaped(), f.value(2).toHtmlEscaped()));
    }
    if (st.feed == 0)
        lines << dot("#9198A6", QStringLiteral("<b>Prices: not running</b>"));
    else if (st.feed == 1)
        lines << dot("#F5C451", QStringLiteral("<b>Prices: SIMULATION</b> (not today's market)"));
    else
        lines << dot("#5FD4A0", QStringLiteral("<b>Prices: live from %1</b> (%2)").arg(st.feed_source.toHtmlEscaped(),
                                                                                     st.feed_state.toHtmlEscaped()));
    if (st.halted)
        lines << dot("#FF7A85", QStringLiteral("<b>HALTED</b> · F11+F12 to resume"));
    else if (st.armed)
        lines << dot("#FF7A85", QStringLiteral("<b>REAL ORDERS ARE ON</b> (armed by %1) · F11+F12 stops").arg(st.armed_by.toHtmlEscaped()));
    else
        lines << dot("#5FD4A0", QStringLiteral("<b>Paper only</b>"));
    if (!st.models_running)
        lines << dot("#9198A6", QStringLiteral("<b>Models: not running</b>"));
    else
        lines << dot("#5FD4A0", QStringLiteral("<b>Models: %1 running on paper</b> · %2 holding a position · %3 sitting out%4")
                                    .arg(st.models).arg(st.in_position).arg(st.sitting_out)
                                    .arg(st.entries_stopped.isEmpty() ? QString() : QStringLiteral("; entries stopped: ") + st.entries_stopped.toHtmlEscaped()));
    return lines.join(QStringLiteral("<br>"));
}

[[nodiscard]] inline QString start_now_html(const QString& root, qint64 now_unix) {
    return start_now_html(read_start_state(root, now_unix));
}

[[nodiscard]] inline QString start_terminal_html() {
    return QStringLiteral(
        "<b>1. The watch</b> (left): your scrips, prices moving live. Add one with <b>Insert</b> "
        "(Exchange → Segment → Symbol → Expiry → Type → Strike).<br>"
        "<b>2. The depth</b> (right): the queue of buyers and sellers -- 50 levels for the NSE scrip you select, "
        "5 for the rest. The title says which, and why.<br>"
        "<b>3. Time &amp; sales</b> (under the depth): every trade, newest first.<br>"
        "<b>4. The option chain</b>: <b>Enter</b> on any scrip. <b>VV ±</b> says which strikes are dear (+) or cheap (−) "
        "against the smile; <b>Enter</b> on a strike opens it in Greek Watch.<br>"
        "<b>5. Orders</b>: <b>F1</b> buy, <b>F2</b> sell -- paper unless LIVE is on. <b>F11+F12</b> stops everything.<br>"
        "<span style='color:#9198A6'>MCX and currency show prices and take paper orders only.</span>");
}

/// One number on the Today page: a label, a big value in its colour, a line under it.
class StartTile final : public QFrame {
public:
    explicit StartTile(const QString& label, QWidget* parent = nullptr) : QFrame(parent) {
        setObjectName(QStringLiteral("startTile"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(18, 14, 18, 14);
        v->setSpacing(4);
        auto* l = new QLabel(label.toUpper(), this);
        l->setObjectName(QStringLiteral("startTileLabel"));
        value_ = new QLabel(this);
        value_->setObjectName(QStringLiteral("startTileValue"));
        sub_ = new QLabel(this);
        sub_->setObjectName(QStringLiteral("startTileSub"));
        sub_->setWordWrap(true);
        v->addWidget(l);
        v->addWidget(value_);
        v->addWidget(sub_);
    }
    void set(const QString& value, const char* colour, const QString& sub) {
        value_->setText(value);
        set_style_sheet_if_changed(value_, QStringLiteral("color:%1;").arg(QString::fromLatin1(colour)));
        sub_->setText(sub);
    }
    [[nodiscard]] QString value() const { return value_->text(); }

private:
    QLabel* value_ = nullptr;
    QLabel* sub_ = nullptr;
};

class StartPage final : public QWidget {
public:
    /// Opens a page by its registry index (the Go to buttons). Set by the window.
    std::function<void(int)> open_page;

    explicit StartPage(QString root, QWidget* parent = nullptr) : QWidget(parent), root_(std::move(root)) {
        using namespace theme_token;
        setObjectName(QStringLiteral("startPage"));
        setAttribute(Qt::WA_StyledBackground, true);
        setStyleSheet(QStringLiteral(
            "#startPage, #startBody{background:#0C0D10;} #startPage QLabel{color:#ECEEF2;}"
            "QLabel#startHello{font-size:22px;font-weight:700;color:#F7F8FA;}"
            "QLabel#startDate{color:#7D8493;font-size:13px;}"
            "QLabel#sectionKicker{color:#7D8493;font-weight:700;font-size:11px;letter-spacing:1.2px;}"
            "QFrame#startTile{background:#111317;border:1px solid #1E2128;border-radius:12px;}"
            "QLabel#startTileLabel{color:#7D8493;font-size:11px;font-weight:700;letter-spacing:1px;}"
            "QLabel#startTileValue{font-size:24px;font-weight:700;}"
            "QLabel#startTileSub{color:#9198A6;font-size:12px;}"
            "QLabel#startCard{background:#111317;border:1px solid #1E2128;border-radius:12px;padding:16px;}"
            "QPushButton#startGo{background:#111317;border:1px solid #1E2128;border-radius:12px;"
            "padding:14px 16px;text-align:left;color:#ECEEF2;font-weight:600;}"
            "QPushButton#startGo:hover{background:#15171C;border-color:#3A3C7A;}"
            "QLabel#startGoName{color:#ECEEF2;font-weight:600;background:transparent;}"
            "QLabel#startGoLine{color:#7D8493;font-size:12px;background:transparent;}"));
        auto* outer = new QVBoxLayout(this);
        outer->setContentsMargins(0, 0, 0, 0);
        auto* scroll = new QScrollArea(this);
        scroll->setWidgetResizable(true);
        scroll->setFrameShape(QFrame::NoFrame);
        auto* body = new QWidget(scroll);
        body->setObjectName(QStringLiteral("startBody"));
        auto* v = new QVBoxLayout(body);
        v->setContentsMargins(28, 22, 28, 22);
        v->setSpacing(12);
        hello_ = new QLabel(body);
        hello_->setObjectName(QStringLiteral("startHello"));
        date_ = new QLabel(body);
        date_->setObjectName(QStringLiteral("startDate"));
        v->addWidget(hello_);
        v->addWidget(date_);
        v->addSpacing(8);
        // Four numbers: is data arriving, can money move, are the models on, is anything broken.
        auto* tiles = new QHBoxLayout;
        tiles->setSpacing(12);
        prices_ = new StartTile(QStringLiteral("Prices"), body);
        orders_ = new StartTile(QStringLiteral("Orders"), body);
        models_ = new StartTile(QStringLiteral("Models"), body);
        alerts_ = new StartTile(QStringLiteral("Alerts"), body);
        for (auto* t : {prices_, orders_, models_, alerts_}) {
            t->setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Fixed);
            tiles->addWidget(t, 1);
        }
        v->addLayout(tiles);
        v->addSpacing(10);
        auto* go_kicker = new QLabel(QStringLiteral("GO TO"), body);
        go_kicker->setObjectName(QStringLiteral("sectionKicker"));
        v->addWidget(go_kicker);
        auto* grid = new QGridLayout;
        grid->setSpacing(12);
        struct Go { int page; const char* label; const char* line; };
        static const Go go[] = {
            {2, "Terminal", "Watch, depth, orders"},
            {45, "Option Chain", "Chain, IV, surface"},
            {42, "Order Book", "OBI and the tape"},
            {48, "OI Live", "OI and today's ideas"},
            {47, "Live Models", "What each model holds"},
            {32, "Scoreboard", "Which models pass"},
            {46, "Simulator", "Replay a recorded day"},
            {39, "Trades", "Every trade and why"},
            {15, "Risk", "Exposure and limits"},
            {44, "Data & Recorder", "Feed, recorder, jobs"},
        };
        int i = 0;
        for (const Go& g : go) {
            // A button holding an icon and two lines: the name, and what it is for, quieter.
            auto* b = new QPushButton(body);
            b->setObjectName(QStringLiteral("startGo"));
            b->setProperty("variant", QStringLiteral("tile"));
            b->setAccessibleName(QString::fromUtf8(g.label));
            b->setCursor(Qt::PointingHandCursor);
            b->setMinimumHeight(66);
            auto* row = new QHBoxLayout(b);
            row->setContentsMargins(16, 10, 12, 10);
            row->setSpacing(12);
            auto* icon = new QLabel(b);
            icon->setPixmap(line_pixmap(nav_icon_name(g.page), QString::fromLatin1(kAccentHi), 22));
            auto* names = new QVBoxLayout;
            names->setSpacing(1);
            auto* name = new QLabel(QString::fromUtf8(g.label), b);
            name->setObjectName(QStringLiteral("startGoName"));
            auto* line = new QLabel(QString::fromUtf8(g.line), b);
            line->setObjectName(QStringLiteral("startGoLine"));
            names->addWidget(name);
            names->addWidget(line);
            row->addWidget(icon);
            row->addLayout(names, 1);
            for (QWidget* w : {static_cast<QWidget*>(icon), static_cast<QWidget*>(name), static_cast<QWidget*>(line)})
                w->setAttribute(Qt::WA_TransparentForMouseEvents);
            const int page = g.page;
            QObject::connect(b, &QPushButton::clicked, this, [this, page] { if (open_page) open_page(page); });
            grid->addWidget(b, i / 5, i % 5);
            ++i;
        }
        v->addLayout(grid);
        v->addSpacing(10);
        auto* now_kicker = new QLabel(QStringLiteral("RIGHT NOW"), body);
        now_kicker->setObjectName(QStringLiteral("sectionKicker"));
        v->addWidget(now_kicker);
        now_ = new QLabel(body);
        now_->setObjectName(QStringLiteral("startCard"));
        now_->setTextFormat(Qt::RichText);
        now_->setWordWrap(true);
        now_->setTextInteractionFlags(Qt::TextSelectableByMouse);
        v->addWidget(now_);
        v->addStretch();
        scroll->setWidget(body);
        outer->addWidget(scroll);
        refresh();
        timer_.setInterval(3000);
        QObject::connect(&timer_, &QTimer::timeout, this, [this] { if (isVisible()) refresh(); });
        timer_.start();
    }
    [[nodiscard]] QLabel* now_label() const noexcept { return now_; }
    [[nodiscard]] StartTile* orders_tile() const noexcept { return orders_; }

private:
    void refresh() {
        using namespace theme_token;
        const qint64 now = QDateTime::currentSecsSinceEpoch();
        const StartState st = read_start_state(root_, now);
        now_->setText(start_now_html(st));
        const QDateTime ist = QDateTime::currentDateTimeUtc().toTimeZone(QTimeZone(QByteArrayLiteral("Asia/Kolkata")));
        const int h = ist.time().hour();
        hello_->setText(h < 12 ? QStringLiteral("Good morning") : h < 17 ? QStringLiteral("Good afternoon") : QStringLiteral("Good evening"));
        const int dow = ist.date().dayOfWeek();
        const int mins = h * 60 + ist.time().minute();
        const bool open = dow <= 5 && mins >= 9 * 60 + 15 && mins < 15 * 60 + 30;
        date_->setText(QStringLiteral("%1 · %2 IST · market %3").arg(ist.toString(QStringLiteral("ddd d MMM yyyy")),
            ist.toString(QStringLiteral("HH:mm")), open ? QStringLiteral("open") : QStringLiteral("closed")));
        if (st.feed == 2) prices_->set(QStringLiteral("Live"), kUp, QStringLiteral("%1 · %2").arg(st.feed_source, st.feed_state));
        else if (st.feed == 1) prices_->set(QStringLiteral("Simulation"), kWarn, QStringLiteral("Not today's market"));
        else prices_->set(QStringLiteral("Off"), kTextMuted, QStringLiteral("No feed in the last 2 min"));
        if (st.halted) orders_->set(QStringLiteral("HALTED"), kDown, QStringLiteral("F11+F12 to resume"));
        else if (st.armed) orders_->set(QStringLiteral("LIVE"), kDown, QStringLiteral("Real orders · armed by %1").arg(st.armed_by));
        else orders_->set(QStringLiteral("Paper"), kUp, QStringLiteral("No real orders"));
        if (st.models_running)
            models_->set(QString::number(st.models), kText, QStringLiteral("%1 holding · %2 sitting out%3").arg(st.in_position).arg(st.sitting_out)
                             .arg(st.entries_stopped.isEmpty() ? QString() : QStringLiteral(" · entries stopped")));
        else models_->set(QStringLiteral("Off"), kTextMuted, QStringLiteral("Start with the feed"));
        if (st.alerts.isEmpty()) alerts_->set(QStringLiteral("None"), kUp, QStringLiteral("Feed and data push OK"));
        else alerts_->set(QString::number(st.alerts.size()), kDown, st.alerts.first().section(QLatin1Char('|'), 0, 0));
    }

    QString root_;
    QLabel* hello_ = nullptr;
    QLabel* date_ = nullptr;
    StartTile* prices_ = nullptr;
    StartTile* orders_ = nullptr;
    StartTile* models_ = nullptr;
    StartTile* alerts_ = nullptr;
    QLabel* now_ = nullptr;
    QTimer timer_;
};

} // namespace altair::ui
