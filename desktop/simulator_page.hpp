// desktop/simulator_page.hpp -- Simulator: play a recorded session, and score
// strategies on every recorded session (docs/OBI_OPTION_SIM_PLAN.md, phases 2-3).
//
//   * PLAYER: altair_price_service --replay-tape <day> puts the day's tape on
//     the bus, every frame flagged REPLAY, so the Terminal, Order Book and
//     Option Chain show it as it was. This page writes the controls (play,
//     pause, step one event, step one minute, speed, jump) to
//     data/live/replay_control.json and shows replay_status.json. The models
//     engine on that bus paper-trades it with every row marked SIM, never LIVE.
//     A replay cannot start while the live feed holds the bus port.
//   * BATCH: altair_tune replays every recorded day through every setting of
//     the chosen strategies at 250 ms (the verdict) and 50 / 1000 ms, walk-
//     forward, net of costs; its tables (data/live/tune/) show here.
//   * DAYS: data/store/recorded_days.csv (ops/linux/session_check.py): which
//     days are complete. Only complete days count in a study.
//   * BACKTEST: ops/linux/chsim.py runs a strategy on the ClickHouse library
//     (altair.timeline_1m: FYERS first, recorder where FYERS has none) over any
//     date range; summary, days and trades show here. The oi_* strategies are
//     the OI study's rules (research/oi): daily, priced from NSE's daily F&O
//     files 2019 on, with the study's 2019-22 / 2023-on split in the summary;
//     oi_options sells options held 1-5 sessions or to expiry (timeframes.py).
//   * GAPS: data/live/chsim/gaps.csv (ops/linux/datalib.py gaps): per trading
//     day, what the library has and what is missing; conflicts.csv and
//     conflicts_worst.csv: where sources disagree (ops/linux/ticklib.py).

#pragma once

#include "live_market.hpp"

#include <QComboBox>
#include <QDateEdit>
#include <QJsonArray>
#include <QSplitter>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QProcess>
#include <QPushButton>
#include <QSaveFile>
#include <QTabWidget>
#include <QTableWidget>
#include <QTextStream>
#include <QTimer>
#include <QVBoxLayout>
#include <QWidget>

#include <algorithm>
#include <utility>

namespace altair::ui {

namespace simulator_detail {

/// Rows of a CSV file (simple: quoted fields with commas are kept whole).
[[nodiscard]] inline QList<QStringList> read_csv(const QString& path, int max_rows = 2000) {
    QList<QStringList> rows;
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly | QIODevice::Text)) return rows;
    QTextStream in(&f);
    while (!in.atEnd() && rows.size() <= max_rows) {
        const QString line = in.readLine();
        QStringList out{QString()};
        bool q = false;
        for (int i = 0; i < line.size(); ++i) {
            const QChar c = line[i];
            if (q) {
                if (c == QLatin1Char('"') && i + 1 < line.size() && line[i + 1] == QLatin1Char('"')) { out.back() += c; ++i; }
                else if (c == QLatin1Char('"')) q = false;
                else out.back() += c;
            } else if (c == QLatin1Char('"')) q = true;
            else if (c == QLatin1Char(',')) out << QString();
            else out.back() += c;
        }
        rows << out;
    }
    return rows;
}

inline void fill_table(QTableWidget* t, const QList<QStringList>& rows) {
    t->clear();
    if (rows.isEmpty()) { t->setRowCount(0); t->setColumnCount(0); return; }
    t->setColumnCount(static_cast<int>(rows.front().size()));
    t->setHorizontalHeaderLabels(rows.front());
    t->setRowCount(static_cast<int>(rows.size() - 1));
    for (int r = 1; r < rows.size(); ++r)
        for (int c = 0; c < rows[r].size() && c < rows.front().size(); ++c)
            t->setItem(r - 1, c, new QTableWidgetItem(rows[r][c]));
    t->resizeColumnsToContents();
}

}  // namespace simulator_detail

class SimulatorPage final : public QWidget {
public:
    explicit SimulatorPage(QString root, QWidget* parent = nullptr) : QWidget(parent), root_(std::move(root)) {
        setObjectName(QStringLiteral("simulatorPage"));
        auto* v = new QVBoxLayout(this);
        v->setContentsMargins(8, 8, 8, 8);
        v->setSpacing(6);

        // ---- player strip ---------------------------------------------------------
        auto* bar = new QHBoxLayout;
        day_ = new QComboBox(this);
        day_->setObjectName(QStringLiteral("simDay"));
        day_->setMinimumWidth(240);
        speed_ = new QComboBox(this);
        speed_->setObjectName(QStringLiteral("simSpeed"));
        for (const auto& [label, x] : {std::pair{"1x", 1.0}, {"10x", 10.0}, {"100x", 100.0}, {"max", 0.0}})
            speed_->addItem(QString::fromLatin1(label), x);
        auto* play = button(QStringLiteral("Play"), QStringLiteral("simPlay"));
        auto* pause = button(QStringLiteral("Pause"), QStringLiteral("simPause"));
        auto* step = button(QStringLiteral("+1 event"), QStringLiteral("simStepEvent"));
        auto* stepm = button(QStringLiteral("+1 min"), QStringLiteral("simStepMinute"));
        jump_ = new QLineEdit(this);
        jump_->setObjectName(QStringLiteral("simJump"));
        jump_->setPlaceholderText(QStringLiteral("HH:MM"));
        jump_->setMaximumWidth(70);
        auto* go = button(QStringLiteral("Jump"), QStringLiteral("simJumpGo"));
        auto* stop = button(QStringLiteral("Stop"), QStringLiteral("simStop"));
        bar->addWidget(new QLabel(QStringLiteral("Day"), this));
        bar->addWidget(day_);
        bar->addWidget(speed_);
        for (auto* b : {play, pause, step, stepm}) bar->addWidget(b);
        bar->addWidget(jump_);
        bar->addWidget(go);
        bar->addWidget(stop);
        bar->addStretch();
        v->addLayout(bar);
        status_ = new QLabel(this);
        status_->setObjectName(QStringLiteral("simStatus"));
        status_->setTextFormat(Qt::RichText);
        v->addWidget(status_);

        connect(play, &QPushButton::clicked, this, [this] { this->play(); });
        connect(pause, &QPushButton::clicked, this, [this] { command(QStringLiteral("\"paused\": true")); });
        connect(step, &QPushButton::clicked, this, [this] { command(QStringLiteral("\"paused\": true, \"step\": \"event\"")); });
        connect(stepm, &QPushButton::clicked, this, [this] { command(QStringLiteral("\"paused\": true, \"step\": \"minute\"")); });
        connect(go, &QPushButton::clicked, this, [this] {
            const QString t = jump_->text().trimmed();
            if (!QTime::fromString(t, QStringLiteral("H:mm")).isValid() && !QTime::fromString(t, QStringLiteral("HH:mm")).isValid()) {
                status_->setText(QStringLiteral("Jump: HH:MM"));
                return;
            }
            command(QStringLiteral("\"paused\": false, \"jump\": \"%1\"").arg(t));
        });
        connect(speed_, &QComboBox::currentIndexChanged, this, [this] {
            if (player_ != nullptr) command(QStringLiteral("\"paused\": false"));
        });
        connect(stop, &QPushButton::clicked, this, [this] { stop_player(); });

        // ---- tabs: batch, days ------------------------------------------------------
        tabs_ = new QTabWidget(this);
        auto* batch = new QWidget(tabs_);
        auto* bv = new QVBoxLayout(batch);
        auto* bb = new QHBoxLayout;
        strategy_ = new QComboBox(batch);
        strategy_->setObjectName(QStringLiteral("simStrategy"));
        strategy_->setEditable(true);
        for (const char* k : {"obi", "obiq", "arbitrage", "ohl", "all"}) strategy_->addItem(QString::fromLatin1(k));
        auto* run = button(QStringLiteral("Run batch"), QStringLiteral("simRunBatch"));
        result_pick_ = new QComboBox(batch);
        result_pick_->setObjectName(QStringLiteral("simResult"));
        result_pick_->setMinimumWidth(220);
        bb->addWidget(new QLabel(QStringLiteral("Strategy"), batch));
        bb->addWidget(strategy_);
        bb->addWidget(run);
        bb->addSpacing(16);
        bb->addWidget(new QLabel(QStringLiteral("Result"), batch));
        bb->addWidget(result_pick_);
        bb->addStretch();
        bv->addLayout(bb);
        results_ = new QTableWidget(batch);
        results_->setObjectName(QStringLiteral("simResults"));
        results_->setEditTriggers(QAbstractItemView::NoEditTriggers);
        bv->addWidget(results_);
        tabs_->addTab(batch, QStringLiteral("Batch"));
        days_ = new QTableWidget(tabs_);
        days_->setObjectName(QStringLiteral("simDays"));
        days_->setEditTriggers(QAbstractItemView::NoEditTriggers);
        tabs_->addTab(days_, QStringLiteral("Days"));
        tabs_->addTab(build_backtest(), QStringLiteral("Backtest"));
        tabs_->addTab(build_gaps(), QStringLiteral("Gaps"));
        v->addWidget(tabs_, 1);

        connect(run, &QPushButton::clicked, this, [this] { run_batch(); });
        connect(result_pick_, &QComboBox::currentIndexChanged, this, [this] { show_result(); });

        refresh_days();
        refresh_results();
        connect(&timer_, &QTimer::timeout, this, [this] { if (isVisible()) poll(); });
        timer_.start(500);
        poll();
    }

    ~SimulatorPage() override {
        if (player_ != nullptr) { player_->terminate(); player_->waitForFinished(3000); }
        if (batch_ != nullptr) { batch_->terminate(); batch_->waitForFinished(3000); }
        if (bt_ != nullptr) { bt_->terminate(); bt_->waitForFinished(3000); }
        if (gap_job_ != nullptr) { gap_job_->terminate(); gap_job_->waitForFinished(3000); }
    }
    SimulatorPage(const SimulatorPage&) = delete;
    SimulatorPage& operator=(const SimulatorPage&) = delete;

    /// The days on offer: recorded tapes, marked with the session check's verdict.
    void refresh_days() {
        const auto rows = simulator_detail::read_csv(root_ + QStringLiteral("/data/store/recorded_days.csv"));
        simulator_detail::fill_table(days_, rows);
        QHash<QString, QString> verdict;
        if (!rows.isEmpty()) {
            const int d = static_cast<int>(rows.front().indexOf(QStringLiteral("day")));
            const int c = static_cast<int>(rows.front().indexOf(QStringLiteral("complete")));
            const int w = static_cast<int>(rows.front().indexOf(QStringLiteral("why")));
            for (int r = 1; r < rows.size(); ++r)
                if (d >= 0 && c >= 0 && d < rows[r].size() && c < rows[r].size())
                    verdict[rows[r][d]] = rows[r][c] == QLatin1String("yes") ? QStringLiteral("complete")
                                                                             : (w >= 0 && w < rows[r].size() ? rows[r][w] : QString());
        }
        const QString keep = day_->currentData().toString();
        day_->clear();
        const QDir tapes(root_ + QStringLiteral("/data/store/tapes"));
        QStringList days = tapes.entryList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name | QDir::Reversed);
        for (const QString& d : days) {
            const QString why = verdict.value(d, QStringLiteral("not checked"));
            day_->addItem(QStringLiteral("%1  %2 %3").arg(d, why == QLatin1String("complete") ? QStringLiteral("✓") : QStringLiteral("✗"),
                                                          why.left(60)),
                          tapes.filePath(d));
        }
        const QDir own(root_ + QStringLiteral("/data/live/tapes"));
        for (const QString& f : own.entryList({QStringLiteral("*.tape")}, QDir::Files, QDir::Name | QDir::Reversed))
            day_->addItem(QStringLiteral("%1  (engine tape)").arg(f.left(f.size() - 5)), own.filePath(f));
        const int i = day_->findData(keep);
        if (i >= 0) day_->setCurrentIndex(i);
    }

    void refresh_results() {
        const QString keep = result_pick_->currentData().toString();
        result_pick_->clear();
        const QDir d(root_ + QStringLiteral("/data/live/tune"));
        for (const QString& f : d.entryList({QStringLiteral("*.csv")}, QDir::Files, QDir::Name))
            result_pick_->addItem(f.left(f.size() - 4), d.filePath(f));
        const int i = result_pick_->findData(keep);
        result_pick_->setCurrentIndex(i >= 0 ? i : 0);
        show_result();
    }

private:
    // ---- Backtest (ClickHouse) ----------------------------------------------------
    QWidget* build_backtest() {
        auto* w = new QWidget(tabs_);
        auto* bv = new QVBoxLayout(w);
        auto* row = new QHBoxLayout;
        bt_strategy_ = new QComboBox(w);
        bt_strategy_->setObjectName(QStringLiteral("btStrategy"));
        for (const char* k : {"orb", "ma_cross", "straddle_sell", "strangle_sell", "oi_options", "oi_direction", "oi_option_side", "oi_straddle"})
            bt_strategy_->addItem(QString::fromLatin1(k));
        bt_under_ = new QComboBox(w);
        bt_under_->setObjectName(QStringLiteral("btUnder"));
        bt_under_->addItems({QStringLiteral("NIFTY"), QStringLiteral("BANKNIFTY")});
        bt_from_ = new QDateEdit(QDate::currentDate().addYears(-1), w);
        bt_to_ = new QDateEdit(QDate::currentDate(), w);
        for (auto* d : {bt_from_, bt_to_}) { d->setCalendarPopup(true); d->setDisplayFormat(QStringLiteral("yyyy-MM-dd")); }
        bt_from_->setObjectName(QStringLiteral("btFrom"));
        bt_to_->setObjectName(QStringLiteral("btTo"));
        bt_params_ = new QLineEdit(w);
        bt_params_->setObjectName(QStringLiteral("btParams"));
        bt_params_->setMinimumWidth(220);
        auto* run = new QPushButton(QStringLiteral("Run"), w);
        run->setObjectName(QStringLiteral("btRun"));
        row->addWidget(bt_strategy_);
        row->addWidget(bt_under_);
        row->addWidget(bt_from_);
        row->addWidget(new QLabel(QStringLiteral("to"), w));
        row->addWidget(bt_to_);
        row->addWidget(bt_params_, 1);
        row->addWidget(run);
        bv->addLayout(row);
        bt_summary_ = new QLabel(w);
        bt_summary_->setObjectName(QStringLiteral("btSummary"));
        bt_summary_->setTextFormat(Qt::RichText);
        bt_summary_->setWordWrap(true);
        bv->addWidget(bt_summary_);
        auto* split = new QSplitter(Qt::Vertical, w);
        bt_days_ = new QTableWidget(split);
        bt_days_->setObjectName(QStringLiteral("btDays"));
        bt_trades_ = new QTableWidget(split);
        bt_trades_->setObjectName(QStringLiteral("btTrades"));
        for (auto* t : {bt_days_, bt_trades_}) t->setEditTriggers(QAbstractItemView::NoEditTriggers);
        bv->addWidget(split, 1);
        const auto defaults = [this] {
            static const QHash<QString, QString> d{
                {QStringLiteral("orb"), QStringLiteral("range_min=15,target_r=2,exit=15:20")},
                {QStringLiteral("ma_cross"), QStringLiteral("tf=5,fast=9,slow=21,exit=15:20")},
                {QStringLiteral("straddle_sell"), QStringLiteral("entry=09:20,exit=15:20,sl_pct=30")},
                {QStringLiteral("strangle_sell"), QStringLiteral("entry=09:20,exit=15:20,sl_pct=50,otm=4")},
                {QStringLiteral("oi_direction"), QStringLiteral("signal=F1,on=spot,cost_bp=4")},
                {QStringLiteral("oi_option_side"), QStringLiteral("signal=F1,cost_pct=1.25,cost_pts=auto")},
                {QStringLiteral("oi_straddle"), QStringLiteral("cond=A0,when=skip,cost_pct=1.25,cost_pts=auto")},
                {QStringLiteral("oi_options"), QStringLiteral("structure=straddle,hold=1,strikes=open,when=all,cond=A0,signal=F1,slip=1")}};
            bt_params_->setText(d.value(bt_strategy_->currentText()));
            // Options exist in the library only from FYERS's first saved chain on.
            if (bt_strategy_->currentText().endsWith(QLatin1String("_sell")) && bt_from_->date() < QDate(2026, 10, 29))
                bt_from_->setDate(QDate(2026, 10, 29));
            // OI rules run on NSE daily prices from the OI study's first day.
            if (bt_strategy_->currentText().startsWith(QLatin1String("oi_"))) bt_from_->setDate(QDate(2019, 2, 1));
        };
        connect(bt_strategy_, &QComboBox::currentIndexChanged, this, defaults);
        defaults();
        connect(run, &QPushButton::clicked, this, [this] { run_backtest(); });
        show_backtest(read_text(root_ + QStringLiteral("/data/live/chsim/latest.txt")).trimmed());
        return w;
    }

    static QString read_text(const QString& path) {
        QFile f(path);
        return f.open(QIODevice::ReadOnly | QIODevice::Text) ? QString::fromUtf8(f.readAll()) : QString();
    }

    void run_backtest() {
        if (bt_ != nullptr) return;
        bt_ = new QProcess(this);
        bt_->setWorkingDirectory(root_);
        bt_->setProcessChannelMode(QProcess::MergedChannels);
        connect(bt_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus) {
            const QString tail = QString::fromLocal8Bit(bt_->readAll()).trimmed().section(QChar('\n'), -1);
            bt_->deleteLater();
            bt_ = nullptr;
            if (code != 0) { bt_summary_->setText(QStringLiteral("Failed: %1").arg(tail.toHtmlEscaped())); return; }
            show_backtest(read_text(root_ + QStringLiteral("/data/live/chsim/latest.txt")).trimmed());
        });
        bt_->start(QStringLiteral("python3"),
                   {root_ + QStringLiteral("/ops/linux/chsim.py"), QStringLiteral("run"), QStringLiteral("--strategy"), bt_strategy_->currentText(),
                    QStringLiteral("--under"), bt_under_->currentText(), QStringLiteral("--from"), bt_from_->date().toString(Qt::ISODate),
                    QStringLiteral("--to"), bt_to_->date().toString(Qt::ISODate), QStringLiteral("--params"), bt_params_->text().trimmed()});
        bt_summary_->setText(bt_strategy_->currentText().startsWith(QLatin1String("oi_")) ? QStringLiteral("Running on NSE daily prices…")
                                                                                          : QStringLiteral("Running on ClickHouse…"));
    }

    void show_backtest(const QString& dir) {
        if (dir.isEmpty() || !QFileInfo(dir).isDir()) {
            bt_summary_->setText(QStringLiteral("Pick a strategy and dates, then Run. Data: ClickHouse library."));
            return;
        }
        const QJsonObject o = QJsonDocument::fromJson(read_text(dir + QStringLiteral("/summary.json")).toUtf8()).object();
        const auto n = [&o](const char* k) { return o.value(QLatin1String(k)).toDouble(); };
        const QString col = n("net") >= 0 ? QStringLiteral("#4FD1A5") : QStringLiteral("#F26D6D");
        bt_summary_->setText(QStringLiteral("<b>%1 %2</b> %3 → %4 &nbsp;·&nbsp; net <b style='color:%5'>₹%6</b> (gross ₹%14) &nbsp;·&nbsp; "
                                            "%7 days, %8 trades, win %9%, Sharpe %10, max DD ₹%11, costs ₹%12 &nbsp;·&nbsp; %13 days skipped (no data)")
                                 .arg(o.value(QStringLiteral("strategy")).toString(), o.value(QStringLiteral("under")).toString(),
                                      o.value(QStringLiteral("from")).toString(), o.value(QStringLiteral("to")).toString(), col)
                                 .arg(n("net"), 0, 'f', 0)
                                 .arg(n("days"))
                                 .arg(n("trades"))
                                 .arg(n("win_rate") * 100, 0, 'f', 0)
                                 .arg(n("sharpe"), 0, 'f', 2)
                                 .arg(n("max_dd"), 0, 'f', 0)
                                 .arg(n("costs"), 0, 'f', 0)
                                 .arg(n("skipped"))
                                 .arg(n("gross"), 0, 'f', 0));
        // OI rules: the study's split, 2019-22 (dev) and 2023 on (holdout).
        const QJsonObject split = o.value(QStringLiteral("split")).toObject();
        if (!split.isEmpty()) {
            const auto part = [](double v) {
                return QStringLiteral("<b style='color:%1'>₹%2</b>").arg(v >= 0 ? QStringLiteral("#4FD1A5") : QStringLiteral("#F26D6D")).arg(v, 0, 'f', 0);
            };
            bt_summary_->setText(bt_summary_->text() + QStringLiteral(" &nbsp;·&nbsp; 2019-22 %1, 2023 on %2")
                                                           .arg(part(split.value(QStringLiteral("2019-2022")).toDouble()),
                                                                part(split.value(QStringLiteral("2023 on")).toDouble())));
        }
        simulator_detail::fill_table(bt_days_, simulator_detail::read_csv(dir + QStringLiteral("/days.csv"), 5000));
        simulator_detail::fill_table(bt_trades_, simulator_detail::read_csv(dir + QStringLiteral("/trades.csv"), 20000));
    }

    // ---- Gaps ---------------------------------------------------------------------
    QWidget* build_gaps() {
        auto* w = new QWidget(tabs_);
        auto* gv = new QVBoxLayout(w);
        auto* row = new QHBoxLayout;
        gap_note_ = new QLabel(w);
        gap_note_->setObjectName(QStringLiteral("gapNote"));
        gap_note_->setWordWrap(true);
        auto* refresh = new QPushButton(QStringLiteral("Refresh"), w);
        refresh->setObjectName(QStringLiteral("gapRefresh"));
        gap_view_ = new QComboBox(w);
        gap_view_->setObjectName(QStringLiteral("gapView"));
        gap_view_->addItem(QStringLiteral("Gaps"), QStringLiteral("gaps.csv"));
        gap_view_->addItem(QStringLiteral("Conflicts"), QStringLiteral("conflicts.csv"));
        gap_view_->addItem(QStringLiteral("Worst conflicts"), QStringLiteral("conflicts_worst.csv"));
        connect(gap_view_, &QComboBox::currentIndexChanged, this, [this] { show_gaps(); });
        row->addWidget(gap_view_);
        row->addWidget(gap_note_, 1);
        row->addWidget(refresh);
        gv->addLayout(row);
        gaps_ = new QTableWidget(w);
        gaps_->setObjectName(QStringLiteral("gapTable"));
        gaps_->setEditTriggers(QAbstractItemView::NoEditTriggers);
        gv->addWidget(gaps_, 1);
        connect(refresh, &QPushButton::clicked, this, [this] {
            if (gap_job_ != nullptr) return;
            gap_job_ = new QProcess(this);
            gap_job_->setWorkingDirectory(root_);
            connect(gap_job_, &QProcess::finished, this, [this](int, QProcess::ExitStatus) {
                gap_job_->deleteLater();
                gap_job_ = nullptr;
                show_gaps();
            });
            gap_job_->start(QStringLiteral("python3"), {root_ + QStringLiteral("/ops/linux/datalib.py"), QStringLiteral("gaps")});
            gap_note_->setText(QStringLiteral("Checking ClickHouse…"));
        });
        show_gaps();
        return w;
    }

    void show_gaps() {
        const QString base = root_ + QStringLiteral("/data/live/chsim/");
        const QJsonObject o = QJsonDocument::fromJson(read_text(base + QStringLiteral("gaps.json")).toUtf8()).object();
        QStringList full;
        for (const auto& d : o.value(QStringLiteral("complete")).toArray()) full << d.toString();
        gap_note_->setText(o.isEmpty() ? QStringLiteral("No gap report yet. Refresh builds it.")
                                       : QStringLiteral("%1 trading days since %2. Complete: %3")
                                             .arg(o.value(QStringLiteral("days")).toInt())
                                             .arg(o.value(QStringLiteral("since")).toString(), full.isEmpty() ? QStringLiteral("none") : full.join(QStringLiteral(", "))));
        simulator_detail::fill_table(gaps_, simulator_detail::read_csv(base + gap_view_->currentData().toString(), 5000));
    }

    QPushButton* button(const QString& text, const QString& name) {
        auto* b = new QPushButton(text, this);
        b->setObjectName(name);
        return b;
    }

    QString control_path() const { return root_ + QStringLiteral("/data/live/replay_control.json"); }

    /// One command to the player; `seq` grows so it acts once.
    void command(const QString& fields) {
        ++seq_;
        QDir().mkpath(root_ + QStringLiteral("/data/live"));
        QSaveFile f(control_path());
        if (!f.open(QIODevice::WriteOnly | QIODevice::Text)) return;
        const QString j = QStringLiteral("{\"seq\": %1, \"speed\": %2, %3}\n").arg(seq_).arg(speed_->currentData().toDouble()).arg(fields);
        f.write(j.toUtf8());
        f.commit();
    }

    void play() {
        if (player_ != nullptr) { command(QStringLiteral("\"paused\": false")); return; }
        const QString tape = day_->currentData().toString();
        if (tape.isEmpty()) { status_->setText(QStringLiteral("No recorded day here.")); return; }
        const QString exe = live_detail::find_helper(QStringLiteral("altair_price_service"));
        if (exe.isEmpty()) { status_->setText(QStringLiteral("altair_price_service is not built.")); return; }
        player_ = new QProcess(this);
        player_->setWorkingDirectory(root_);
        player_->setProcessChannelMode(QProcess::MergedChannels);
        connect(player_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus) {
            const QString tail = QString::fromLocal8Bit(player_->readAll()).trimmed().section(QChar('\n'), -1);
            player_->deleteLater();
            player_ = nullptr;
            last_exit_ = code == 0 ? QStringLiteral("Replay ended.") : QStringLiteral("Replay stopped: %1").arg(tail.toHtmlEscaped());
        });
        seq_ = 1;
        player_->start(exe, {QStringLiteral("--replay-tape"), tape, QStringLiteral("--speed"),
                             QString::number(std::max(1.0, speed_->currentData().toDouble()))});
        last_exit_.clear();
        if (speed_->currentData().toDouble() <= 0.0) QTimer::singleShot(400, this, [this] { command(QStringLiteral("\"paused\": false")); });
    }

    void stop_player() {
        if (player_ != nullptr) player_->terminate();
    }

    void run_batch() {
        if (batch_ != nullptr) return;
        const QString exe = live_detail::find_helper(QStringLiteral("altair_tune"));
        if (exe.isEmpty()) { status_->setText(QStringLiteral("altair_tune is not built.")); return; }
        batch_ = new QProcess(this);
        batch_->setWorkingDirectory(root_);
        batch_->setProcessChannelMode(QProcess::MergedChannels);
        connect(batch_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus) {
            const QString tail = QString::fromLocal8Bit(batch_->readAll()).trimmed().section(QChar('\n'), -1);
            batch_->deleteLater();
            batch_ = nullptr;
            batch_note_ = code == 0 ? QStringLiteral("Batch done.") : QStringLiteral("Batch exit %1: %2").arg(code).arg(tail.toHtmlEscaped());
            refresh_results();
        });
        // --dry-run: the Simulator scores; only the nightly's run may write model_params.
        batch_->start(exe, {QStringLiteral("--root"), root_, QStringLiteral("--strategy"), strategy_->currentText().trimmed(),
                            QStringLiteral("--latency-ms"), QStringLiteral("250,50,1000"), QStringLiteral("--dry-run")});
        batch_note_ = QStringLiteral("Batch running…");
    }

    void show_result() {
        simulator_detail::fill_table(results_, simulator_detail::read_csv(result_pick_->currentData().toString()));
    }

    void poll() {
        QString s;
        if (player_ != nullptr) {
            QFile f(root_ + QStringLiteral("/data/live/replay_status.json"));
            if (f.open(QIODevice::ReadOnly)) {
                const QJsonObject o = QJsonDocument::fromJson(f.readAll()).object();
                const double sp = o.value(QStringLiteral("speed")).toDouble();
                s = QStringLiteral("<b style='color:#F4C95D'>REPLAY</b> %1 &nbsp;%2 &nbsp;%3 frames%4")
                        .arg(o.value(QStringLiteral("time")).toString(),
                             sp <= 0.0 ? QStringLiteral("max") : QStringLiteral("%1x").arg(sp))
                        .arg(static_cast<qint64>(o.value(QStringLiteral("frames")).toDouble()))
                        .arg(o.value(QStringLiteral("paused")).toBool() ? QStringLiteral(" &nbsp;<b>paused</b>") : QString());
            } else {
                s = QStringLiteral("<b style='color:#F4C95D'>REPLAY</b> starting…");
            }
        } else {
            s = last_exit_.isEmpty() ? QStringLiteral("Pick a day, then Play. Pages show it flagged REPLAY.") : last_exit_;
        }
        if (!batch_note_.isEmpty()) s += QStringLiteral(" &nbsp;·&nbsp; ") + batch_note_;
        status_->setText(s);
    }

    QString root_;
    QComboBox *day_ = nullptr, *speed_ = nullptr, *strategy_ = nullptr, *result_pick_ = nullptr;
    QLineEdit* jump_ = nullptr;
    QLabel* status_ = nullptr;
    QTabWidget* tabs_ = nullptr;
    QTableWidget *results_ = nullptr, *days_ = nullptr;
    QProcess *player_ = nullptr, *batch_ = nullptr, *bt_ = nullptr, *gap_job_ = nullptr;
    QComboBox *bt_strategy_ = nullptr, *bt_under_ = nullptr;
    QDateEdit *bt_from_ = nullptr, *bt_to_ = nullptr;
    QLineEdit* bt_params_ = nullptr;
    QLabel *bt_summary_ = nullptr, *gap_note_ = nullptr;
    QComboBox* gap_view_ = nullptr;
    QTableWidget *bt_days_ = nullptr, *bt_trades_ = nullptr, *gaps_ = nullptr;
    QTimer timer_;
    quint64 seq_ = 1;
    QString last_exit_, batch_note_;
};

}  // namespace altair::ui
