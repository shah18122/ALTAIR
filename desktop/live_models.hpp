// desktop/live_models.hpp -- the live models, and what they are doing with paper money.
//
// altair_live_engine runs every live model on the price service's stream and
// paper-trades their signals (app/live_engine_main.cpp). This panel is its
// window -- its own page, Models > Live Models (desktop page 47), on the
// Terminal's price stream. Each model gets a panel of its own (mode, status,
// state, why, open P&L, net today); the Table tab keeps the old grid:
//   * every model: its state (watching, in position, done today, abstaining),
//     its current reading, and -- always -- WHY it is or is not acting, from
//     data/live/engine_state.json, refreshed every second;
//   * open positions, MARKED TICK BY TICK from the stream: a long at the bid,
//     a short at the ask -- what closing it now would fetch;
//   * every round trip from data/live/paper/trades.csv with the model that
//     took it, gross, expenses, net and why it was opened and closed;
//   * P&L by model: today and all days, realised and open.
// The engine is a separate process this panel starts BY ITSELF once the feed
// streams -- no Start button, no start time: every model trades its own
// signals in demo from 09:15 -- and starts again 15 s after it exits. Expenses
// are refused while config/charges.toml is unverified, as everywhere in the
// project; "Price UNVERIFIED expenses" restarts it with --unverified-costs
// and every figure is then marked UNVERIFIED.
//
// THIS PANEL LINKS NO BROKER. The engine itself only writes requests for the
// strategies switched on in the LIVE switch (app/live_real_orders.hpp); the
// order router decides and sends them. The Mode column is each model's
// PAPER / LIVE button: the Terminal owns what a click does (on_mode).

#pragma once

#include "live_market.hpp"
#include "live/scoreboard.hpp"
#include "price_client.hpp"
#include "theme.hpp"
#include "ui_perf.hpp"

#include <QCheckBox>
#include <QComboBox>
#include <QFile>
#include <QFrame>
#include <QGridLayout>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QProcess>
#include <QPushButton>
#include <QResizeEvent>
#include <QScrollArea>
#include <QSplitter>
#include <QTabWidget>
#include <QTableWidget>
#include <QTextStream>
#include <QTimer>
#include <QVBoxLayout>

#include <algorithm>
#include <cmath>
#include <functional>
#include <map>
#include <set>
#include <vector>

namespace altair::ui {

/// One row of data/live/paper/trades.csv.
struct LivePaperRow {
    QString date, model, symbol, side, entry_time, exit_time, why_in, why_out, source, costs;
    quint32 token = 0;
    qint64 qty = 0;
    double entry = 0, exit = 0, gross = 0;
    double expenses = std::numeric_limits<double>::quiet_NaN(), net = std::numeric_limits<double>::quiet_NaN();
};

namespace live_models_detail {

/// A CSV line into fields; double quotes protect commas.
[[nodiscard]] inline QStringList split(const QString& line) {
    QStringList out;
    QString cur;
    bool quoted = false;
    for (const QChar c : line) {
        if (c == QLatin1Char('"')) { quoted = !quoted; continue; }
        if (c == QLatin1Char(',') && !quoted) { out << cur; cur.clear(); continue; }
        cur.append(c);
    }
    out << cur;
    return out;
}

[[nodiscard]] inline double num_or_nan(const QString& s) {
    bool ok = false;
    const double v = s.toDouble(&ok);
    return ok ? v : std::numeric_limits<double>::quiet_NaN();
}

[[nodiscard]] inline QString rupees(double v) {
    if (!std::isfinite(v)) return QStringLiteral("—");
    // U+2060 WORD JOINER keeps the minus on the number when a cell wraps.
    return (v < 0 ? QStringLiteral("−⁠") : QString()) + QLocale(QLocale::English, QLocale::India).toString(std::fabs(v), 'f', 0);
}

[[nodiscard]] inline QColor pnl_color(double v) {
    if (!std::isfinite(v) || v == 0.0) return QColor(0xD0, 0xD6, 0xDE);
    return v > 0 ? QColor(0x7F, 0xD1, 0x7F) : QColor(0xF0, 0x7A, 0x6A);
}

} // namespace live_models_detail

/// Models with a page of their own, left off the Terminal's Models view: the
/// OBI trader (Market > Order Book Imbalance) and the bank pairs
/// (Strategies > Pair Trading).
[[nodiscard]] inline bool terminal_hides_model(const QString& model) {
    return model.startsWith(QLatin1String("OBI ")) || model.startsWith(QLatin1String("Pair trading"));
}

[[nodiscard]] inline std::vector<LivePaperRow> load_live_trades(const QString& path) {
    std::vector<LivePaperRow> rows;
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly | QIODevice::Text)) return rows;
    QTextStream in(&f);
    const QStringList head = live_models_detail::split(in.readLine());
    const auto col = [&head](const char* n) { return static_cast<int>(head.indexOf(QString::fromLatin1(n))); };
    const int c_date = col("date"), c_model = col("model"), c_sym = col("symbol"), c_tok = col("token"), c_side = col("side"),
              c_qty = col("qty"), c_et = col("entry_time"), c_e = col("entry"), c_xt = col("exit_time"), c_x = col("exit"),
              c_g = col("gross"), c_exp = col("expenses"), c_net = col("net"), c_wi = col("why_in"), c_wo = col("why_out"),
              c_src = col("source"), c_costs = col("costs");
    if (c_model < 0 || c_g < 0) return rows;
    while (!in.atEnd()) {
        const QStringList c = live_models_detail::split(in.readLine());
        if (c.size() < head.size()) continue;
        LivePaperRow r;
        r.date = c.value(c_date); r.model = c.value(c_model); r.symbol = c.value(c_sym); r.token = c.value(c_tok).toUInt();
        r.side = c.value(c_side); r.qty = c.value(c_qty).toLongLong(); r.entry_time = c.value(c_et);
        r.entry = c.value(c_e).toDouble(); r.exit_time = c.value(c_xt); r.exit = c.value(c_x).toDouble();
        r.gross = c.value(c_g).toDouble(); r.expenses = live_models_detail::num_or_nan(c.value(c_exp));
        r.net = live_models_detail::num_or_nan(c.value(c_net)); r.why_in = c.value(c_wi); r.why_out = c.value(c_wo);
        r.source = c.value(c_src); r.costs = c.value(c_costs);
        rows.push_back(r);
    }
    return rows;
}

class LiveModelsPanel final : public QWidget {
public:
    LiveModelsPanel(const PriceClient* client, QString root = {}, QWidget* parent = nullptr)
        : QWidget(parent), client_(client), root_(std::move(root)) {
#ifdef ALTAIR_SOURCE_DIR
        if (root_.isEmpty()) root_ = QStringLiteral(ALTAIR_SOURCE_DIR);
#endif
        setObjectName(QStringLiteral("liveModels"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(6, 6, 6, 6);
        v->setSpacing(6);

        auto* bar = new QHBoxLayout;
        running_ = new QLabel(this);
        running_->setObjectName(QStringLiteral("modelsRunning"));
        running_->setTextFormat(Qt::RichText);
        unverified_ = new QCheckBox(QStringLiteral("Price UNVERIFIED expenses"), this);
        unverified_->setToolTip(QStringLiteral(
            "Restart the models with --unverified-costs: price expenses from config/charges.toml although it is "
            "unverified. Every expense and net figure is then marked UNVERIFIED."));
        bar->addWidget(running_);
        bar->addStretch();
        bar->addWidget(unverified_);
        v->addLayout(bar);

        status_ = new QLabel(this);
        status_->setTextFormat(Qt::RichText);
        status_->setWordWrap(true);
        v->addWidget(status_);

        totals_ = new QLabel(this);
        totals_->setTextFormat(Qt::RichText);
        totals_->setWordWrap(true);
        v->addWidget(totals_);

        tabs_ = new QTabWidget(this);
        models_ = make_live_table(7, {QStringLiteral("Model"), QStringLiteral("Family"), QStringLiteral("State"),
                                      QStringLiteral("Signal"), QStringLiteral("Why"), QStringLiteral("Mode"),
                                      QStringLiteral("Status")}, this);
        models_->horizontalHeader()->setSectionResizeMode(QHeaderView::Interactive);
        models_->horizontalHeader()->setStretchLastSection(false);
        models_->horizontalHeader()->setSectionResizeMode(4, QHeaderView::Stretch);
        models_->setColumnWidth(5, 118);
        models_->setColumnWidth(6, 100);
        models_->setColumnWidth(0, 215);
        models_->setColumnWidth(1, 120);
        models_->setColumnWidth(2, 100);
        models_->setColumnWidth(3, 190);
        models_->setWordWrap(true);
        models_->setSelectionMode(QAbstractItemView::SingleSelection);
        models_->setSelectionBehavior(QAbstractItemView::SelectRows);
        fields_ = make_live_table(2, {QStringLiteral("Reading"), QStringLiteral("Value")}, this);
        auto* split = new QSplitter(Qt::Horizontal, this);
        split->addWidget(models_);
        split->addWidget(fields_);
        split->setStretchFactor(0, 78);
        split->setStretchFactor(1, 22);
        // One panel per model (default), or the table.
        cards_area_ = new QScrollArea(this);
        cards_area_->setObjectName(QStringLiteral("modelPanels"));
        cards_area_->setWidgetResizable(true);
        cards_area_->setFrameShape(QFrame::NoFrame);
        cards_host_ = new QWidget(cards_area_);
        cards_grid_ = new QGridLayout(cards_host_);
        cards_grid_->setContentsMargins(0, 0, 0, 0);
        cards_grid_->setSpacing(8);
        cards_area_->setWidget(cards_host_);
        view_ = new QTabWidget(this);
        view_->setObjectName(QStringLiteral("modelsView"));
        view_->addTab(cards_area_, QStringLiteral("Panels"));
        view_->addTab(split, QStringLiteral("Table"));

        positions_ = make_live_table(10, {QStringLiteral("Model"), QStringLiteral("Symbol"), QStringLiteral("Side"),
                                          QStringLiteral("Qty"), QStringLiteral("Entry"), QStringLiteral("Mark"),
                                          QStringLiteral("Open P&L ₹"), QStringLiteral("Entry exp ₹"),
                                          QStringLiteral("Held"), QStringLiteral("Why in")}, tabs_);
        positions_->horizontalHeader()->setSectionResizeMode(QHeaderView::Interactive);
        positions_->horizontalHeader()->setStretchLastSection(true);
        positions_->setColumnWidth(0, 200);
        positions_->setColumnWidth(1, 190);
        tabs_->addTab(positions_, QStringLiteral("Open positions"));

        trades_ = make_live_table(14, {QStringLiteral("Date"), QStringLiteral("Model"), QStringLiteral("Symbol"),
                                       QStringLiteral("Side"), QStringLiteral("Qty"), QStringLiteral("In"),
                                       QStringLiteral("Entry"), QStringLiteral("Out"), QStringLiteral("Exit"),
                                       QStringLiteral("Gross ₹"), QStringLiteral("Expenses ₹"), QStringLiteral("Net ₹"),
                                       QStringLiteral("Why out"), QStringLiteral("Costs")}, tabs_);
        trades_->horizontalHeader()->setSectionResizeMode(QHeaderView::Interactive);
        trades_->setColumnWidth(1, 200);
        trades_->setColumnWidth(2, 190);
        // Today's trades by default (a fresh list each day); every past day
        // stays in trades.csv and is one pick away.
        trades_page_ = new QWidget(tabs_);
        auto* tv = new QVBoxLayout(trades_page_);
        tv->setContentsMargins(0, 4, 0, 0);
        auto* tbar = new QHBoxLayout;
        day_pick_ = new QComboBox(trades_page_);
        day_pick_->setObjectName(QStringLiteral("tradesDay"));
        model_pick_ = new QComboBox(trades_page_);
        model_pick_->setObjectName(QStringLiteral("tradesModel"));
        model_pick_->setMinimumContentsLength(24);
        tbar->addWidget(new QLabel(QStringLiteral("Day"), trades_page_));
        tbar->addWidget(day_pick_);
        tbar->addWidget(new QLabel(QStringLiteral("Model"), trades_page_));
        tbar->addWidget(model_pick_);
        tbar->addStretch();
        tv->addLayout(tbar);
        tv->addWidget(trades_, 1);
        tabs_->addTab(trades_page_, QStringLiteral("Paper trades"));

        by_model_ = make_live_table(7, {QStringLiteral("Model"), QStringLiteral("Trades"), QStringLiteral("Gross ₹"),
                                        QStringLiteral("Expenses ₹"), QStringLiteral("Net ₹"), QStringLiteral("Open P&L ₹"),
                                        QStringLiteral("Net today ₹")}, tabs_);
        by_model_->horizontalHeader()->setSectionResizeMode(QHeaderView::Interactive);
        by_model_->horizontalHeader()->setStretchLastSection(true);
        by_model_->setColumnWidth(0, 230);
        tabs_->addTab(by_model_, QStringLiteral("P&&L by model"));
        // Models above, money below: both always on screen.
        auto* stack = new QSplitter(Qt::Vertical, this);
        stack->addWidget(view_);
        stack->addWidget(tabs_);
        stack->setStretchFactor(0, 62);
        stack->setStretchFactor(1, 38);
        v->addWidget(stack, 1);
        simple_mode::watch(this, [this](bool simple) { apply_simple(simple); });

        // A new expense setting takes a restart: now, not after the back-off.
        connect(unverified_, &QCheckBox::toggled, this, [this] {
            restart_after_ms_ = 0;
            stop_engine();
        });
        connect(models_, &QTableWidget::currentCellChanged, this, [this](int r, int, int, int) { show_fields(r); });
        connect(day_pick_, &QComboBox::currentIndexChanged, this, [this] { if (!filling_) fill_trades(); });
        connect(model_pick_, &QComboBox::currentIndexChanged, this, [this] { if (!filling_) fill_trades(); });
        // A click on a model's P&L opens its paper trades.
        connect(by_model_, &QTableWidget::cellClicked, this, [this](int r, int) {
            if (const auto* it = by_model_->item(r, 0)) open_trades(it->text());
        });
        file_timer_.setInterval(1000);
        connect(&file_timer_, &QTimer::timeout, this, [this] {
            // The tables only matter on screen; showEvent catches up.
            if (on_screen(this)) reload();
            // Always on: the models start once the feed streams, and again
            // 15 s after they exit (a crash is not retried every second).
            // On the server the engine is a systemd service (altair-engine, in
            // altair.slice with real-time limits) once /etc/altair/engine.conf
            // exists: the desktop then only shows it, never starts a second copy.
            if (auto_ && engine_ == nullptr && !server_engine() && client_ != nullptr && client_->connected()
                && QDateTime::currentMSecsSinceEpoch() >= restart_after_ms_)
                start_engine();
            show_running();
        });
        file_timer_.start();
        mark_timer_.setInterval(250);
        connect(&mark_timer_, &QTimer::timeout, this, [this] { if (isVisible()) mark(); });
        mark_timer_.start();
        reload();
    }
    ~LiveModelsPanel() override { stop_engine(); }

    /// Simple view: the model, its state and why; positions and trades with
    /// the net after expenses; the readings panel and the build-up columns
    /// (family, signal, gross, expense heads) only in Advanced.
    void apply_simple(bool simple) {
        models_->setColumnHidden(1, simple);   // Family
        models_->setColumnHidden(3, simple);   // Signal
        fields_->setVisible(!simple);
        for (const int c : {7, 8}) positions_->setColumnHidden(c, simple);           // Entry exp, Held
        for (const int c : {5, 7, 9, 10, 13}) trades_->setColumnHidden(c, simple);   // In, Out, Gross, Expenses, Costs
        for (const int c : {2, 3}) by_model_->setColumnHidden(c, simple);            // Gross, Expenses
    }
    LiveModelsPanel(const LiveModelsPanel&) = delete;
    LiveModelsPanel& operator=(const LiveModelsPanel&) = delete;

    // The file timer skips hidden pages; catch up the moment this one shows.
    void showEvent(QShowEvent* e) override { QWidget::showEvent(e); reload(); }

    /// For tests.
    void reload() {
        read_state();
        read_trades();
        mark();
    }
    [[nodiscard]] QTableWidget* models_table() const noexcept { return models_; }
    /// The per-model panels, in engine order (tests, screenshots).
    [[nodiscard]] QList<QFrame*> model_panels() const {
        QList<QFrame*> out;
        for (const QString& n : card_order_) if (const auto it = cards_.find(n); it != cards_.end()) out << it->second.frame;
        return out;
    }
    [[nodiscard]] QTabWidget* models_view() const noexcept { return view_; }

    /// A model's Paper/Live state, for its Mode button: 0 paper, 1 live,
    /// 2 live but the Terminal's LIVE is off, 3 paper only. Set by the Terminal.
    std::function<int(const QString& model)> mode_of;
    /// A click on a Mode button: switch `model` to LIVE (true) or PAPER.
    std::function<void(const QString& model, bool live)> on_mode;
    /// "Price UNVERIFIED expenses": the Terminal's paper orders follow it too.
    [[nodiscard]] bool price_unverified() const { return unverified_->isChecked(); }
    /// The models run by themselves (the app turns this on; tests leave it off).
    void set_auto_demo(bool on) { auto_ = on; show_running(); }
    [[nodiscard]] bool auto_demo() const noexcept { return auto_; }
    [[nodiscard]] bool engine_running() const noexcept { return engine_ != nullptr; }
    [[nodiscard]] QTableWidget* positions_table() const noexcept { return positions_; }
    [[nodiscard]] QTableWidget* trades_table() const noexcept { return trades_; }
    [[nodiscard]] QTableWidget* by_model_table() const noexcept { return by_model_; }
    [[nodiscard]] QString status_text() const { return status_->text(); }
    /// The engine's margin and latency: on hover, not on the page.
    [[nodiscard]] QString status_tip() const { return status_->toolTip(); }
    [[nodiscard]] QComboBox* trades_day() const noexcept { return day_pick_; }
    [[nodiscard]] QComboBox* trades_model() const noexcept { return model_pick_; }
    [[nodiscard]] QTabWidget* tabs() const noexcept { return tabs_; }
    /// The Paper trades tab for `model`: today's if it traded today, else every day.
    void open_trades(const QString& model) {
        bool today = false;
        for (const auto& t : trades_cache_) today = today || (t.model == model && t.date == trades_today());
        filling_ = true;
        const int m = model_pick_->findData(model);
        model_pick_->setCurrentIndex(m < 0 ? 0 : m);
        day_pick_->setCurrentIndex(today ? 0 : std::max(0, day_pick_->findData(QStringLiteral("*"))));
        filling_ = false;
        fill_trades();
        tabs_->setCurrentWidget(trades_page_);
    }

private:
    struct Pos {
        QString model, symbol, why;
        quint32 token = 0;
        int side = 0;
        qint64 qty = 0, want = 0;
        double entry = 0, entry_expenses = std::numeric_limits<double>::quiet_NaN();
        bool carry = false;
        QString state, exit_reason;   ///< opening / open / closing, and why it is closing
    };

    /// The Mode cell of row `r`: one button, made once and relabelled.
    void mode_button(int r, const QString& model) {
        auto* b = qobject_cast<QPushButton*>(models_->cellWidget(r, 5));
        if (b == nullptr) {
            b = new QPushButton(models_);
            b->setObjectName(QStringLiteral("modelMode"));
            b->setCursor(Qt::PointingHandCursor);
            models_->setCellWidget(r, 5, b);
            connect(b, &QPushButton::clicked, this, [this, b] {
                const QString name = b->property("model").toString();
                const int m = mode_of ? mode_of(name) : 0;
                if (on_mode && m != 3) on_mode(name, m == 0);
            });
        }
        style_mode(b, model);
    }

    /// A Mode button's label, colour and tip for `model` (table and panels alike).
    void style_mode(QPushButton* b, const QString& model) {
        b->setProperty("model", model);
        const int m = mode_of ? mode_of(model) : 0;
        b->setEnabled(m != 3 && static_cast<bool>(on_mode));
        b->setText(m == 1 ? QStringLiteral("\u25CF LIVE") : m == 2 ? QStringLiteral("LIVE (off)")
                 : m == 3 ? QStringLiteral("PAPER only") : QStringLiteral("PAPER"));
        b->setStyleSheet(m == 1 ? QStringLiteral("color:#FFFFFF;background:#B3261E;font-weight:700")
                       : m == 2 ? QStringLiteral("color:#F5C451;font-weight:700") : QString());
        b->setToolTip(m == 1 ? QStringLiteral("LIVE: sends real orders to FYERS. Click to switch to PAPER.")
                    : m == 2 ? QStringLiteral("Set to LIVE, but the Terminal's LIVE is off (or halted): nothing real is sent. Click for PAPER.")
                    : m == 3 ? QStringLiteral("Paper only: it opens with option BUYS, and ALTAIR never buys options.")
                             : QStringLiteral("PAPER: demo trades only. Click to switch to LIVE (asks to confirm)."));
    }

    /// The Status cell: the nightly scoreboard's verdict (research/scoreboard/RULES.md).
    struct Verdict { QString status, tip; QColor color; };
    /// A model's scoreboard verdict, from data/live/scoreboard.csv (read when it changes).
    [[nodiscard]] Verdict verdict(const QString& model) {
        const QString path = root_ + QStringLiteral("/data/live/scoreboard.csv");
        const QDateTime mt = QFileInfo(path).lastModified();
        if (mt != scoreboard_mtime_) {
            scoreboard_mtime_ = mt;
            scoreboard_ = live::load_scoreboard(path.toStdString());
        }
        const live::ScoreRow* row = live::scoreboard_find(scoreboard_, model.toStdString());
        Verdict v;
        v.status = row ? QString::fromStdString(row->status) : QStringLiteral("—");
        v.color = v.status == QLatin1String("FAILED")     ? QColor(0xF0, 0x7A, 0x6A)
                : v.status == QLatin1String("PAPER-PASS") ? QColor(0x7E, 0xE7, 0x87)
                : v.status == QLatin1String("LIVE")       ? QColor(0xFF, 0xFF, 0xFF)
                                                          : QColor(0x8A, 0x93, 0xA2);
        v.tip = row ? QStringLiteral("%1\n%2 trades, %3 sessions, net after brokerage Rs %4, t %5")
                          .arg(QString::fromStdString(row->why), QString::fromStdString(row->trades),
                               QString::fromStdString(row->sessions),
                               QString::fromStdString(row->net_after_brokerage),
                               QString::fromStdString(row->t_session.empty() ? "-" : row->t_session))
                    : QStringLiteral("Not on the scoreboard yet (nightly).");
        return v;
    }

    void status_chip(int r, const QString& model) {
        const Verdict v = verdict(model);
        live_set(models_, r, 6, v.status, v.color);
        if (auto* it = models_->item(r, 6)) {
            it->setTextAlignment(Qt::AlignCenter);
            it->setBackground(v.status == QLatin1String("LIVE") ? QColor(0xB3, 0x26, 0x1E) : QColor());
            it->setToolTip(v.tip);
        }
    }

    /// One model's panel: made once, filled from the state file and the marks.
    struct Card {
        QFrame* frame = nullptr;
        QLabel *name = nullptr, *status = nullptr, *state = nullptr, *why = nullptr, *pos = nullptr, *pnl = nullptr;
        QPushButton* mode = nullptr;
        QPushButton* trades = nullptr;
    };

    Card& card(const QString& model) {
        auto it = cards_.find(model);
        if (it != cards_.end()) return it->second;
        Card c;
        c.frame = new QFrame(cards_host_);
        c.frame->setObjectName(QStringLiteral("modelPanel"));
        c.frame->setProperty("model", model);
        c.frame->setFrameShape(QFrame::StyledPanel);
        c.frame->setStyleSheet(QStringLiteral("QFrame#modelPanel{border:1px solid #23262E;border-radius:10px;background:#111317}"));
        c.frame->setMinimumWidth(kCardMinWidth);
        auto* v = new QVBoxLayout(c.frame);
        v->setContentsMargins(10, 8, 10, 8);
        v->setSpacing(4);
        auto* head = new QHBoxLayout;
        c.name = new QLabel(model, c.frame);
        c.name->setStyleSheet(QStringLiteral("font-weight:700;font-size:13px"));
        c.status = new QLabel(c.frame);
        c.status->setObjectName(QStringLiteral("panelStatus"));
        c.mode = new QPushButton(c.frame);
        c.mode->setObjectName(QStringLiteral("modelMode"));
        c.mode->setCursor(Qt::PointingHandCursor);
        connect(c.mode, &QPushButton::clicked, this, [this, b = c.mode] {
            const QString n = b->property("model").toString();
            const int m = mode_of ? mode_of(n) : 0;
            if (on_mode && m != 3) on_mode(n, m == 0);
        });
        head->addWidget(c.name, 1);
        head->addWidget(c.status);
        head->addWidget(c.mode);
        v->addLayout(head);
        c.state = new QLabel(c.frame);
        c.state->setTextFormat(Qt::RichText);
        v->addWidget(c.state);
        c.why = new QLabel(c.frame);
        c.why->setObjectName(QStringLiteral("panelWhy"));
        c.why->setWordWrap(true);
        c.why->setStyleSheet(QStringLiteral("color:#B8C0CC"));
        v->addWidget(c.why);
        c.pos = new QLabel(c.frame);
        c.pos->setTextFormat(Qt::RichText);
        c.pos->setWordWrap(true);
        v->addWidget(c.pos);
        auto* foot = new QHBoxLayout;
        c.pnl = new QLabel(c.frame);
        c.pnl->setObjectName(QStringLiteral("panelPnl"));
        c.pnl->setTextFormat(Qt::RichText);
        c.trades = new QPushButton(QStringLiteral("Trades"), c.frame);
        c.trades->setCursor(Qt::PointingHandCursor);
        connect(c.trades, &QPushButton::clicked, this, [this, model] { open_trades(model); });
        foot->addWidget(c.pnl, 1);
        foot->addWidget(c.trades);
        v->addLayout(foot);
        v->addStretch();
        return cards_.emplace(model, c).first->second;
    }

    /// Lay the panels out in as many columns as fit.
    void place_cards() {
        const int w = cards_area_ != nullptr ? cards_area_->viewport()->width() : 0;
        const int cols = std::max(1, w / (kCardMinWidth + 8));
        while (cards_grid_->count() > 0) delete cards_grid_->takeAt(0);
        int i = 0;
        for (const QString& n : card_order_) {
            const auto it = cards_.find(n);
            if (it == cards_.end()) continue;
            cards_grid_->addWidget(it->second.frame, i / cols, i % cols);
            ++i;
        }
        for (int c = 0; c < cols; ++c) cards_grid_->setColumnStretch(c, 1);
        cards_grid_->setRowStretch(i / cols + 1, 1);
        cards_cols_ = cols;
    }

    void resizeEvent(QResizeEvent* e) override {
        QWidget::resizeEvent(e);
        const int w = cards_area_->viewport()->width();
        if (std::max(1, w / (kCardMinWidth + 8)) != cards_cols_) place_cards();
    }

    void read_state() {
        QFile f(root_ + QStringLiteral("/data/live/engine_state.json"));
        const QString muted = QString::fromLatin1(theme_token::kTextMuted);
        if (!f.open(QIODevice::ReadOnly)) {
            status_->setText(QStringLiteral("<span style='color:%1'>The models are not running yet: they start by "
                                            "themselves once the feed streams.</span>").arg(muted));
            models_->setRowCount(0);
            positions_cache_.clear();
            for (auto& [n, c] : cards_) c.frame->deleteLater();
            cards_.clear();
            if (!card_order_.isEmpty()) { card_order_.clear(); place_cards(); }
            return;
        }
        const QJsonObject o = QJsonDocument::fromJson(f.readAll()).object();
        const qint64 age = QDateTime::currentSecsSinceEpoch() - QFileInfo(f).lastModified().toSecsSinceEpoch();
        const bool sim = o.value(QStringLiteral("source")).toString() == QLatin1String("SIM");
        const bool stale = o.value(QStringLiteral("stale")).toBool();
        const qint64 eng = static_cast<qint64>(o.value(QStringLiteral("engine_ns")).toDouble());
        const QString tag = sim ? QStringLiteral("<span style='color:#F5C451'>● SIM</span>")
                                : QStringLiteral("<span style='color:#5FD4A0'>● LIVE data · paper</span>");
        // Why entries are refused right now, from the engine's one risk check.
        const QString halt = o.value(QStringLiteral("halt")).toString();
        const QString paused = o.value(QStringLiteral("paused")).toString();
        QString gate;
        if (!halt.isEmpty()) gate += QStringLiteral(" · <b style='color:#FF7A85'>HALTED: %1</b>").arg(halt.toHtmlEscaped());
        if (!paused.isEmpty()) gate += QStringLiteral(" · <b style='color:#F5C451'>%1</b>").arg(paused.toHtmlEscaped());
        const int working = o.value(QStringLiteral("working_orders")).toInt();
        if (working > 0) gate += QStringLiteral(" · %1 order(s) working").arg(working);
        QStringList tip;
        // The capital the book ties up (an estimate, not SPAN) and how fast the engine keeps up.
        const QJsonObject mg = o.value(QStringLiteral("margin")).toObject();
        if (!mg.isEmpty()) {
            const auto r = [](const QJsonValue& v) {
                return v.isDouble() ? live_models_detail::rupees(v.toDouble()) : QStringLiteral("unknown");
            };
            tip << QStringLiteral("margin est. %1 of %2 (peak today %3; not SPAN)")
                        .arg(r(mg.value(QStringLiteral("estimate"))), r(mg.value(QStringLiteral("limit"))),
                             r(mg.value(QStringLiteral("peak_today"))));
        }
        const QJsonObject lat = o.value(QStringLiteral("latency")).toObject();
        if (!lat.isEmpty()) {
            const double fp = lat.value(QStringLiteral("frame_us")).toObject().value(QStringLiteral("p99")).toDouble(-1.0);
            const double dp = lat.value(QStringLiteral("decision_us")).toObject().value(QStringLiteral("p99")).toDouble(-1.0);
            if (fp >= 0.0 && dp >= 0.0)
                tip << QStringLiteral("p99 frame %1 µs, decision %2 µs").arg(fp, 0, 'f', 0).arg(dp, 0, 'f', 0);
        }
        const QString note = o.value(QStringLiteral("note")).toString();
        if (!note.isEmpty()) tip << note;
        status_->setToolTip(tip.join(QLatin1Char('\n')));
        status_->setText(QStringLiteral("%1 &nbsp;<span style='color:%2'>engine %3 IST%4%5</span>")
                             .arg(tag, muted, live_detail::ist(eng, false))
                             .arg((stale ? QStringLiteral(" · <b style='color:#FF7A85'>FEED STALE: no new entries</b>") : QString()) + gate)
                             .arg(age > 5 ? QStringLiteral(" · state %1 s old (engine stopped?)").arg(age) : QString()));
        QJsonArray ms;
        for (const auto& x : o.value(QStringLiteral("models")).toArray())
            if (!terminal_hides_model(x.toObject().value(QStringLiteral("name")).toString())) ms.append(x);
        models_->setRowCount(static_cast<int>(ms.size()));
        fields_by_row_.clear();
        for (int r = 0; r < ms.size(); ++r) {
            const QJsonObject m = ms.at(r).toObject();
            const QString state = m.value(QStringLiteral("state")).toString();
            const QColor sc = state == QLatin1String("in position") ? QColor(0xF4, 0xC9, 0x5D)
                            : state == QLatin1String("abstaining") ? QColor(0xF0, 0x7A, 0x6A) : QColor(0xD0, 0xD6, 0xDE);
            live_set(models_, r, 0, m.value(QStringLiteral("name")).toString());
            live_set(models_, r, 1, m.value(QStringLiteral("family")).toString());
            live_set(models_, r, 2, state, sc);
            live_set(models_, r, 3, m.value(QStringLiteral("signal")).toString());
            live_set(models_, r, 4, m.value(QStringLiteral("reason")).toString());
            for (int c = 0; c < 5; ++c) if (auto* it = models_->item(r, c)) it->setTextAlignment(Qt::AlignLeft | Qt::AlignVCenter);
            mode_button(r, m.value(QStringLiteral("name")).toString());
            status_chip(r, m.value(QStringLiteral("name")).toString());
            std::vector<std::pair<QString, QString>> fv;
            for (const auto& x : m.value(QStringLiteral("fields")).toArray()) {
                const QJsonArray kv = x.toArray();
                fv.push_back({kv.at(0).toString(), kv.at(1).toString()});
            }
            fields_by_row_.push_back(fv);
        }
        show_fields(models_->currentRow() < 0 ? 0 : models_->currentRow());
        // The panels: one per model, in the engine's order, except that a model the
        // scoreboard FAILED goes to the end, greyed: what can still earn comes first.
        // A model gone from the state loses its panel.
        QStringList order, failed;
        for (int r = 0; r < ms.size(); ++r) {
            const QJsonObject m = ms.at(r).toObject();
            const QString name = m.value(QStringLiteral("name")).toString();
            Card& c = card(name);
            style_mode(c.mode, name);
            const Verdict vd = verdict(name);
            const bool is_failed = vd.status == QLatin1String("FAILED");
            (is_failed ? failed : order) << name;
            set_style_sheet_if_changed(c.frame, is_failed
                ? QStringLiteral("QFrame#modelPanel{border:1px dashed #23262E;border-radius:10px;background:#0E0F12}")
                : QStringLiteral("QFrame#modelPanel{border:1px solid #23262E;border-radius:10px;background:#111317}"));
            set_style_sheet_if_changed(c.name, is_failed ? QStringLiteral("font-weight:700;font-size:13px;color:#646B7A")
                                                         : QStringLiteral("font-weight:700;font-size:13px"));
            c.status->setText(vd.status);
            c.status->setToolTip(vd.tip);
            c.status->setStyleSheet(QStringLiteral("padding:1px 6px;border-radius:3px;font-weight:700;color:%1;%2")
                                        .arg(vd.color.name(), vd.status == QLatin1String("LIVE")
                                                                  ? QStringLiteral("background:#B3261E") : QStringLiteral("border:1px solid #3A424E")));
            const QString state = m.value(QStringLiteral("state")).toString();
            const QString sc = state == QLatin1String("in position") ? QStringLiteral("#F5C451")
                             : state == QLatin1String("abstaining") ? QStringLiteral("#FF7A85") : QStringLiteral("#D0D6DE");
            const QString sig = m.value(QStringLiteral("signal")).toString();
            c.state->setText(QStringLiteral("<b style='color:%1'>%2</b>%3")
                                 .arg(sc, state.toHtmlEscaped(),
                                      sig.isEmpty() ? QString()
                                                    : QStringLiteral(" <span style='color:#9198A6'>· %1</span>").arg(sig.toHtmlEscaped())));
            c.why->setText(m.value(QStringLiteral("reason")).toString());
        }
        order += failed;
        for (auto it = cards_.begin(); it != cards_.end();) {
            if (order.contains(it->first)) { ++it; continue; }
            it->second.frame->deleteLater();
            it = cards_.erase(it);
        }
        if (order != card_order_) { card_order_ = order; place_cards(); }
        positions_cache_.clear();
        for (const auto& x : o.value(QStringLiteral("positions")).toArray()) {
            const QJsonObject p = x.toObject();
            Pos q;
            q.model = p.value(QStringLiteral("model")).toString();
            if (terminal_hides_model(q.model)) continue;
            q.symbol = p.value(QStringLiteral("symbol")).toString();
            q.token = static_cast<quint32>(p.value(QStringLiteral("token")).toDouble());
            q.side = p.value(QStringLiteral("side")).toInt();
            q.qty = static_cast<qint64>(p.value(QStringLiteral("qty")).toDouble());
            q.entry = p.value(QStringLiteral("entry")).toDouble();
            if (!p.value(QStringLiteral("entry_expenses")).isNull()) q.entry_expenses = p.value(QStringLiteral("entry_expenses")).toDouble();
            q.carry = p.value(QStringLiteral("carry")).toBool();
            q.why = p.value(QStringLiteral("why_in")).toString();
            q.want = static_cast<qint64>(p.value(QStringLiteral("want")).toDouble());
            q.state = p.value(QStringLiteral("state")).toString();
            q.exit_reason = p.value(QStringLiteral("exit_reason")).toString();
            positions_cache_.push_back(q);
        }
        engine_day_ = eng > 0 ? QDate(1970, 1, 1).addDays((eng / 1'000'000'000LL + 19800) / 86400).toString(Qt::ISODate) : QString();
    }

    void show_fields(int r) {
        if (r < 0 || r >= static_cast<int>(fields_by_row_.size())) { fields_->setRowCount(0); return; }
        const auto& fv = fields_by_row_[static_cast<std::size_t>(r)];
        fields_->setRowCount(static_cast<int>(fv.size()));
        for (int i = 0; i < static_cast<int>(fv.size()); ++i) {
            live_set(fields_, i, 0, fv[static_cast<std::size_t>(i)].first);
            live_set(fields_, i, 1, fv[static_cast<std::size_t>(i)].second);
            if (auto* it = fields_->item(i, 0)) it->setTextAlignment(Qt::AlignLeft | Qt::AlignVCenter);
        }
    }

    void read_trades() {
        const QString path = root_ + QStringLiteral("/data/live/paper/trades.csv");
        const QFileInfo fi(path);
        const qint64 stamp = fi.exists() ? fi.lastModified().toMSecsSinceEpoch() + fi.size() : 0;
        const QString today = trades_today();
        if (stamp == trades_stamp_ && today == trades_day_) return;
        const bool new_day = today != trades_day_;
        trades_stamp_ = stamp;
        trades_day_ = today;
        trades_cache_.clear();
        for (auto& t : load_live_trades(path))
            if (!terminal_hides_model(t.model)) trades_cache_.push_back(std::move(t));
        // The pickers: Today, every past day newest first, All days; All models, then each.
        QStringList days, models;
        for (const auto& t : trades_cache_) {
            if (t.date != today && !days.contains(t.date)) days << t.date;
            if (!models.contains(t.model)) models << t.model;
        }
        std::sort(days.begin(), days.end(), std::greater<>());
        models.sort();
        filling_ = true;
        const QVariant day_was = day_pick_->currentData(), model_was = model_pick_->currentData();
        day_pick_->clear();
        day_pick_->addItem(QStringLiteral("Today"), today);
        for (const QString& d : days) day_pick_->addItem(d, d);
        day_pick_->addItem(QStringLiteral("All days"), QStringLiteral("*"));
        model_pick_->clear();
        model_pick_->addItem(QStringLiteral("All models"), QString());
        for (const QString& m : models) model_pick_->addItem(m, m);
        // A new day starts on Today; otherwise the pick stays.
        const int d = new_day || !day_was.isValid() ? 0 : day_pick_->findData(day_was);
        day_pick_->setCurrentIndex(d < 0 ? 0 : d);
        const int m = model_was.isValid() ? model_pick_->findData(model_was) : 0;
        model_pick_->setCurrentIndex(m < 0 ? 0 : m);
        filling_ = false;
        fill_trades();
    }

    /// The trades table: the picked day (or all) and model (or all), newest first.
    void fill_trades() {
        const QString day = day_pick_->currentData().toString();
        const QString model = model_pick_->currentData().toString();
        std::vector<const LivePaperRow*> shown;
        for (const auto& t : trades_cache_)
            if ((day == QLatin1String("*") || t.date == day) && (model.isEmpty() || t.model == model)) shown.push_back(&t);
        const int n = static_cast<int>(shown.size());
        trades_->setRowCount(n);
        for (int i = 0; i < n; ++i) {
            const LivePaperRow& t = *shown[static_cast<std::size_t>(n - 1 - i)];   // newest first
            live_set(trades_, i, 0, t.date);
            live_set(trades_, i, 1, t.model);
            live_set(trades_, i, 2, t.symbol);
            live_set(trades_, i, 3, t.side);
            live_set(trades_, i, 4, QString::number(t.qty));
            live_set(trades_, i, 5, t.entry_time.section(QLatin1Char(' '), 1));
            live_set(trades_, i, 6, QString::number(t.entry, 'f', 2));
            live_set(trades_, i, 7, t.exit_time.section(QLatin1Char(' '), 1));
            live_set(trades_, i, 8, QString::number(t.exit, 'f', 2));
            live_set(trades_, i, 9, live_models_detail::rupees(t.gross), live_models_detail::pnl_color(t.gross));
            live_set(trades_, i, 10, live_models_detail::rupees(t.expenses));
            live_set(trades_, i, 11, live_models_detail::rupees(t.net), live_models_detail::pnl_color(t.net));
            live_set(trades_, i, 12, t.why_out);
            live_set(trades_, i, 13, t.source + QStringLiteral(" · ") + t.costs);
        }
    }

    /// Today for the trades list: the engine's day, else the IST date.
    [[nodiscard]] QString trades_today() const {
        if (!engine_day_.isEmpty()) return engine_day_;
        return QDateTime::currentDateTimeUtc().addSecs(19800).date().toString(Qt::ISODate);
    }

    /// Mark every open position from the stream, and total by model.
    void mark() {
        const int n = static_cast<int>(positions_cache_.size());
        positions_->setRowCount(n);
        std::map<QString, double> open_pnl;
        std::set<QString> unmarked;   ///< models with a leg no fresh quote marks
        double open_total = 0.0;
        bool open_complete = true;
        for (int i = 0; i < n; ++i) {
            const Pos& p = positions_cache_[static_cast<std::size_t>(i)];
            const LivePrice* lp = client_ != nullptr ? client_->price(p.token) : nullptr;
            // Marked where closing would deal -- a long at the bid, a short at
            // the ask -- from a quote no older than 10 s on the feed's clock.
            // Never at the last trade: an unquoted position is unmarked.
            qint64 px = 0;
            if (lp != nullptr && lp->has_quote && lp->quote.has(kQuoteHasTop)
                && lp->quote_ns > 0 && lp->last_ns - lp->quote_ns <= 10'000'000'000LL)
                px = p.side > 0 ? lp->quote.bid : lp->quote.ask;
            const double mark_px = static_cast<double>(px) / 100.0;
            const double u = p.qty == 0 ? 0.0
                           : px > 0 ? static_cast<double>(p.side) * (mark_px - p.entry) * static_cast<double>(p.qty)
                                    : std::numeric_limits<double>::quiet_NaN();
            if (std::isfinite(u)) { open_pnl[p.model] += u; open_total += u; } else { open_complete = false; unmarked.insert(p.model); }
            live_set(positions_, i, 0, p.model);
            live_set(positions_, i, 1, p.symbol);
            live_set(positions_, i, 2, p.side > 0 ? QStringLiteral("long") : QStringLiteral("short"),
                     p.side > 0 ? QColor(0x7F, 0xB8, 0xF0) : QColor(0xF0, 0xA0, 0x7F));
            live_set(positions_, i, 3, p.want > p.qty && p.state == QLatin1String("opening")
                                           ? QStringLiteral("%1/%2").arg(p.qty).arg(p.want) : QString::number(p.qty));
            live_set(positions_, i, 4, QString::number(p.entry, 'f', 2));
            live_set(positions_, i, 5, px > 0 ? QString::number(mark_px, 'f', 2) : QStringLiteral("no fresh quote"));
            live_set(positions_, i, 6, live_models_detail::rupees(u), live_models_detail::pnl_color(u));
            live_set(positions_, i, 7, live_models_detail::rupees(p.entry_expenses));
            live_set(positions_, i, 8, (p.carry ? QStringLiteral("carried") : QStringLiteral("intraday"))
                                           + (p.state == QLatin1String("opening") ? QStringLiteral(" · entry working")
                                              : p.state == QLatin1String("closing") ? QStringLiteral(" · exit working: ") + p.exit_reason
                                                                                    : QString()));
            live_set(positions_, i, 9, p.why);
            for (int c : {0, 1, 9}) if (auto* it = positions_->item(i, c)) it->setTextAlignment(Qt::AlignLeft | Qt::AlignVCenter);
        }
        // P&L by model: realised from the trades file, open from the marks.
        struct Sum { int trades = 0; double gross = 0, exp = 0, net = 0, today = 0; bool unpriced = false; };
        std::map<QString, Sum> by;
        double gross = 0, exp = 0, net_today = 0;
        bool any_unpriced = false;
        for (const auto& t : trades_cache_) {
            Sum& s = by[t.model];
            ++s.trades;
            s.gross += t.gross;
            gross += t.gross;
            if (std::isfinite(t.expenses)) { s.exp += t.expenses; exp += t.expenses; } else { s.unpriced = any_unpriced = true; }
            if (std::isfinite(t.net)) s.net += t.net;
            if (t.date == engine_day_ && std::isfinite(t.net)) { s.today += t.net; net_today += t.net; }
        }
        for (const auto& [m, u] : open_pnl) by[m];
        by_model_->setRowCount(static_cast<int>(by.size()));
        int r = 0;
        for (const auto& [m, s] : by) {
            const auto it = open_pnl.find(m);
            const double o = it == open_pnl.end() ? 0.0 : it->second;
            live_set(by_model_, r, 0, m);
            if (auto* x = by_model_->item(r, 0)) x->setTextAlignment(Qt::AlignLeft | Qt::AlignVCenter);
            live_set(by_model_, r, 1, QString::number(s.trades));
            live_set(by_model_, r, 2, live_models_detail::rupees(s.gross), live_models_detail::pnl_color(s.gross));
            live_set(by_model_, r, 3, s.unpriced ? QStringLiteral("unpriced") : live_models_detail::rupees(s.exp));
            live_set(by_model_, r, 4, s.unpriced ? QStringLiteral("—") : live_models_detail::rupees(s.net), live_models_detail::pnl_color(s.net));
            live_set(by_model_, r, 5, live_models_detail::rupees(o), live_models_detail::pnl_color(o));
            live_set(by_model_, r, 6, s.unpriced ? QStringLiteral("—") : live_models_detail::rupees(s.today), live_models_detail::pnl_color(s.today));
            ++r;
        }
        // Each panel: its open positions, marked, and its money.
        std::map<QString, QStringList> legs;
        for (const Pos& p : positions_cache_)
            legs[p.model] << QStringLiteral("%1 %2 %3").arg(p.side > 0 ? QStringLiteral("long") : QStringLiteral("short"))
                                 .arg(p.qty).arg(p.symbol.toHtmlEscaped());
        for (auto& [name, c] : cards_) {
            const auto l = legs.find(name);
            c.pos->setText(l == legs.end() ? QStringLiteral("<span style='color:#9198A6'>flat</span>")
                                           : l->second.join(QStringLiteral(" · ")));
            const auto o = open_pnl.find(name);
            const double op = unmarked.count(name) != 0 ? std::numeric_limits<double>::quiet_NaN()
                            : o == open_pnl.end() ? 0.0 : o->second;
            const auto s = by.find(name);
            const bool priced = s == by.end() || !s->second.unpriced;
            const double td = s == by.end() ? 0.0 : s->second.today, all = s == by.end() ? 0.0 : s->second.net;
            const int n = s == by.end() ? 0 : s->second.trades;
            c.pnl->setText(QStringLiteral("<span style='color:#9198A6'>open</span> <b style='color:%1'>%2</b> "
                                          "<span style='color:#9198A6'>· today</span> <b style='color:%3'>%4</b> "
                                          "<span style='color:#9198A6'>· all %5 trips</span> <b style='color:%6'>%7</b>")
                               .arg(live_models_detail::pnl_color(op).name(), live_models_detail::rupees(op),
                                    live_models_detail::pnl_color(td).name(),
                                    priced ? live_models_detail::rupees(td) : QStringLiteral("—"))
                               .arg(n)
                               .arg(live_models_detail::pnl_color(all).name(),
                                    priced ? live_models_detail::rupees(all) : QStringLiteral("—")));
        }
        const QString muted = QString::fromLatin1(theme_token::kTextMuted);
        totals_->setText(QStringLiteral("<span style='color:%1'>%2 trips · gross</span> <b>%3</b> "
                                        "<span style='color:%1'>· expenses</span> <b>%4</b> "
                                        "<span style='color:%1'>· net</span> <b style='color:%5'>%6</b> &nbsp; "
                                        "<span style='color:%1'>today</span> <b>%7</b> &nbsp; "
                                        "<span style='color:%1'>open</span> <b style='color:%8'>%9</b>%10")
                             .arg(muted).arg(trades_cache_.size()).arg(live_models_detail::rupees(gross))
                             .arg(any_unpriced ? QStringLiteral("unpriced") : live_models_detail::rupees(exp))
                             .arg(live_models_detail::pnl_color(gross - exp).name())
                             .arg(any_unpriced ? QStringLiteral("—") : live_models_detail::rupees(gross - exp))
                             .arg(any_unpriced ? QStringLiteral("—") : live_models_detail::rupees(net_today))
                             .arg(live_models_detail::pnl_color(open_total).name())
                             .arg(live_models_detail::rupees(open_total))
                             .arg(open_complete ? QString() : QStringLiteral(" <span style='color:%1'>(some unquoted)</span>").arg(muted)));
    }

    void start_engine() {
        if (engine_ != nullptr) return;
        const QString exe = live_detail::find_helper(QStringLiteral("altair_live_engine"));
        if (exe.isEmpty()) {
            status_->setText(QStringLiteral("<span style='color:#FF7A85'>altair_live_engine is not built (it needs Boost and "
                                            "tomlplusplus; build the net preset).</span>"));
            return;
        }
        engine_ = new QProcess(this);
        engine_->setWorkingDirectory(root_);
        engine_->setProcessChannelMode(QProcess::MergedChannels);
        connect(engine_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus) {
            const QString tail = QString::fromLocal8Bit(engine_->readAll()).trimmed().section(QChar('\n'), -1);
            engine_->deleteLater();
            engine_ = nullptr;
            if (restart_after_ms_ != 0) restart_after_ms_ = QDateTime::currentMSecsSinceEpoch() + kRestartBackoffMs;
            else restart_after_ms_ = 1;   // a deliberate restart: at once
            show_running();
            status_->setText(status_->text() + QStringLiteral("<br><span style='color:%1'>engine exited %2: %3</span>")
                                                   .arg(code == 0 ? QStringLiteral("#9198A6") : QStringLiteral("#FF7A85"))
                                                   .arg(code).arg(tail.toHtmlEscaped()));
        });
        QStringList args;
        if (unverified_->isChecked()) args << QStringLiteral("--unverified-costs");
        engine_->start(exe, args);
        restart_after_ms_ = -1;   // running: an exit from here on waits the back-off
        show_running();
    }

    [[nodiscard]] static bool server_engine() {
        return QFile::exists(QStringLiteral("/etc/altair/engine.conf"));
    }

    void show_running() {
        if (running_ == nullptr) return;
        if (engine_ == nullptr && server_engine()) {
            running_->setText(QStringLiteral("<span style='color:#5FD4A0'>\u25CF Models: server service (altair-engine)</span>"));
            return;
        }
        running_->setText(engine_ != nullptr
                              ? QStringLiteral("<span style='color:#5FD4A0'>\u25CF Models running</span>")
                          : !auto_ ? QStringLiteral("<span style='color:#9198A6'>\u25CB Models off</span>")
                                   : QStringLiteral("<span style='color:#F0B429'>\u25CB Waiting for the feed</span>"));
    }

    void stop_engine() {
        if (engine_ == nullptr) return;
        engine_->terminate();
        if (!engine_->waitForFinished(5000)) engine_->kill();
    }

    const PriceClient* client_;
    QString root_;
    static constexpr qint64 kRestartBackoffMs = 15'000;
    QLabel* running_ = nullptr;
    QCheckBox* unverified_ = nullptr;
    bool auto_ = false;
    qint64 restart_after_ms_ = 0;   ///< epoch ms the engine may start again; -1 while it runs
    QLabel* status_ = nullptr;
    QLabel* totals_ = nullptr;
    QTabWidget* tabs_ = nullptr;
    QTableWidget* models_ = nullptr;
    QTableWidget* fields_ = nullptr;
    QTableWidget* positions_ = nullptr;
    QTableWidget* trades_ = nullptr;
    QWidget* trades_page_ = nullptr;
    QComboBox* day_pick_ = nullptr;
    QComboBox* model_pick_ = nullptr;
    bool filling_ = false;
    QString trades_day_;
    QTableWidget* by_model_ = nullptr;
    static constexpr int kCardMinWidth = 380;
    QTabWidget* view_ = nullptr;
    QScrollArea* cards_area_ = nullptr;
    QWidget* cards_host_ = nullptr;
    QGridLayout* cards_grid_ = nullptr;
    int cards_cols_ = 0;
    std::map<QString, Card> cards_;
    QStringList card_order_;
    QProcess* engine_ = nullptr;
    QTimer file_timer_, mark_timer_;
    std::map<std::string, live::ScoreRow> scoreboard_;
    QDateTime scoreboard_mtime_;
    std::vector<std::vector<std::pair<QString, QString>>> fields_by_row_;
    std::vector<Pos> positions_cache_;
    std::vector<LivePaperRow> trades_cache_;
    QString engine_day_;
    qint64 trades_stamp_ = -1;
};

} // namespace altair::ui
