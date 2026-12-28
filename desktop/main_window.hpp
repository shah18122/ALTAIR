// desktop/main_window.hpp -- the shell: nav, clock, replay, and the pages.
//
// P11Q-03.
//
// THE CLOCK ON SCREEN IS THE TICK'S, NOT THE WALL'S.
//
// Rule 7 at the most-read widget. Both clocks are shown, side by side and
// labelled, because the DIVERGENCE is the signal: live, they track; replaying,
// they are hours apart. One clock cannot tell you which mode you are in, and a
// dashboard showing only the wall clock says the market is open at 21:40 on a
// Thursday.
//
// A BACKWARD SCRUB REPLAYS FORWARD.
//
// `feed/replay.hpp` has no rewind -- deliberately, for the same reason it has
// no `peek()`. So seeking backwards rebuilds the `Replayer` and replays from
// the start through the SAME code path, and the model resets to NO DATA rather
// than to zero on the way. It is slower than a seek and it is the only version
// that cannot render a number the replay has not reached, which is exactly
// what P11-13 measured going wrong in the web client.
//
// THE PAGES THAT ARE NOT WIRED SAY SO.
//
// The nav holds the strategy and model pages Smit asked for. The ones with no
// engine behind them yet render a NAMED BLOCKER -- which card wires them and
// what it needs -- rather than a chart of plausible nothing. A dashboard panel
// showing invented numbers is indistinguishable from one showing real ones,
// and that is the whole reason this project has a rule 9.

#pragma once

#include <core/time/timestamp.hpp>
#include <feed/replay.hpp>

#include "theme.hpp"
#include "alert_box.hpp"
#include "news_ticker.hpp"
#include "backtests_page.hpp"
#include "trade_log_tabs.hpp"
#include "bank_pairs_panel.hpp"
#include "oi_live_panel.hpp"
#include "vol_surface_panel.hpp"
#include "daily_findings_page.hpp"
#include "work_log_page.hpp"
#include "server_page.hpp"
#include "pipeline_page.hpp"
#include "simulator_page.hpp"
#include "help_text.hpp"
#include "command_palette.hpp"
#include "saved_layouts.hpp"
#include "chart/chart_widget.hpp"
#include "analytics_panel.hpp"
#include "atlas.hpp"
#include "atlas_info.hpp"
#include "shell_pages.hpp"
#include "start_page.hpp"
#include "strategy_record.hpp"
#include "audit_panel.hpp"
#include "cost_panel.hpp"
#include "depth_ladder.hpp"
#include "obi_page.hpp"
#include "chain_panel.hpp"
#include "kill_switch.hpp"
#include "order_ticket.hpp"
#include "data/bar_csv.hpp"
#include "data/real_tape.hpp"
#include "broker_status.hpp"
#include <QDir>
#include "live_forecast.hpp"
#include "stream_forecast_page.hpp"
#include "terminal.hpp"
#include "quant_pages.hpp"
#include "workspace_navigation.hpp"
#include "workspace_pages.hpp"
#include "workspace_layout.hpp"

#include <QApplication>
#include <QMessageBox>

#include <cstdlib>
#include "feed_status.hpp"
#include "fyers_link.hpp"
#include "broker_page.hpp"
#include "demo_trading_page.hpp"
#include "threshold_page.hpp"
#include "arbitrage_workspace.hpp"
#include "panels.hpp"
#include "filter.hpp"
#include "market_clock.hpp"
#include "tick_model.hpp"

#include <QAction>
#include <QComboBox>
#include <QDateTime>
#include "simple_mode.hpp"
#include <QFrame>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QLabel>
#include <QMenuBar>
#include <QSettings>
#include <QScrollArea>
#include <QScrollBar>
#include <QTabBar>
#include <QTabWidget>
#include <QMainWindow>
#include <QMenu>
#include <QPushButton>
#include <QSlider>
#include <QSplitter>
#include <QProcess>
#include <QStackedWidget>
#include <QStatusBar>
#include <QTableView>
#include <QTimeZone>
#include <QTimer>
#include <QShortcut>
#include <QToolBar>
#include <QToolButton>
#include <QTextBrowser>
#include <QDialog>
#include <QInputDialog>
#include <QVBoxLayout>
#include <QWidget>

#include <vector>

namespace altair::ui {


/// IST, +05:30 with no DST -- the market's clock, and the one this window
/// displays. ONE definition: there were briefly two, and a second local
/// shadowed the first at /W4. A timezone constant is exactly the thing that
/// drifts when it is written twice.
[[nodiscard]] inline const QTimeZone& ist_tz() {
    static const QTimeZone tz =
        QTimeZone::fromSecondsAheadOfUtc(5 * 3600 + 30 * 60);
    return tz;
}

/// A page with nothing behind it yet, saying which card wires it.
///
/// Deliberately not a chart of placeholder data. A panel of invented numbers
/// looks exactly like a panel of real ones.
[[nodiscard]] inline QWidget* blocked_page(const QString& title,
                                           const QString& card,
                                           const QString& blocker) {
    auto* w = new QWidget;
    auto* v = new QVBoxLayout(w);
    v->addStretch();

    auto* h = new QLabel(QStringLiteral("<h2>%1</h2>").arg(title));
    h->setAlignment(Qt::AlignCenter);
    v->addWidget(h);

    auto* c = new QLabel(QStringLiteral("<b>%1</b>").arg(card));
    c->setAlignment(Qt::AlignCenter);
    set_role(c, QStringLiteral("warn"));
    v->addWidget(c);

    auto* b = new QLabel(blocker);
    b->setAlignment(Qt::AlignCenter);
    b->setWordWrap(true);
    set_role(b, QStringLiteral("note"));
    b->setMaximumWidth(560);
    v->addWidget(b, 0, Qt::AlignHCenter);

    v->addStretch();
    return w;
}

class MainWindow final : public QMainWindow {
    Q_OBJECT

public:
    /// Borrows `ticks`; the caller owns the storage and must outlive the
    /// window. Same contract as `Replayer`, for the same reason.
    /// `sessions` is the trading-day window the tape was loaded with, kept
    /// so a RELOAD asks for the same span the window opened with rather than
    /// silently changing how much tape is on screen.
    MainWindow(const ReplayTick* ticks, std::size_t count, Role role,
               const QString& user, std::size_t sessions,
               QWidget* parent = nullptr)
        : QMainWindow(parent),
          ticks_(ticks),
          count_(count),
          sessions_(sessions),
          replayer_(ticks, count),
          clock_(DemoSessionTimes::trading(), DemoSessionTimes::pre_open()),
          role_(role),
          user_(user) {
        // The UI is attached to a replay. Saying so in the source of truth
        // means the pill cannot claim otherwise.
        feed_.set_source(FeedSource::Replay);
        feed_.set_transport_up(true);
        setWindowTitle(QString::fromUtf8(kShellTitle));

        build_nav();
        build_watchlist();
        build_chart();
        build_pages();
        build_status();
        build_workspace_controls();

        // Pages show data, not paragraphs (desktop/help_text.hpp): the page on
        // screen is swept now, on every page change and every second (tabs
        // and panels build their labels late), and "? Help" shows what was hidden.
        help_sweep_.setInterval(1000);
        connect(&help_sweep_, &QTimer::timeout, this, [this] { help_text::sweep(pages_->currentWidget()); });
        connect(pages_, &QStackedWidget::currentChanged, this, [this] { help_text::sweep(pages_->currentWidget()); });
        help_text::sweep(pages_->currentWidget());
        help_sweep_.start();

        // The shell follows the LIVE stream the Terminal holds, not a replay.
        // The replay tape still exists for --prime and the chart's history,
        // but nothing plays it on a timer any more.
        if (terminal_ != nullptr && terminal_->stream() != nullptr) {
            auto* stream = terminal_->stream();
            connect(stream, &PriceClient::priceUpdated, this, [this, stream](unsigned token) {
                live_arrival_ms_ = QDateTime::currentMSecsSinceEpoch();
                const LivePrice* p = stream->price(token);
                if (p == nullptr) return;
                live_sim_ = p->simulated;
                live_replay_ = p->replay;
                if (p->exchange_ts_ns > live_ts_ns_) {
                    live_ts_ns_ = p->exchange_ts_ns;
                    live_clock_.observe(Timestamp(live_ts_ns_));
                }
            });
            connect(stream, &PriceClient::statusChanged, this, [this] { refresh_status(); });
        }
        status_timer_ = new QTimer(this);
        status_timer_->setInterval(500);
        connect(status_timer_, &QTimer::timeout, this, &MainWindow::refresh_status);
        status_timer_->start();

        // F11 + F12 together: halt everything; again while halted: resume.
        // The whole application is watched, so it works from any window.
        chord_ = new HaltChord(this);
        chord_->fired = [this] { halt_chord(); };
        qApp->installEventFilter(chord_);

        refresh_status();
    }

    TickModel* model() const noexcept { return model_; }
    /// The news bar. main() starts it; tests and scripted runs stay offline.
    NewsTicker* news_ticker() const noexcept { return news_; }

    /// Open on a given nav page. For screenshots and for launching straight
    /// into the panel you are working on; the nav is still the normal way in.
    void show_page(int index) {
        const int requested = index;
        index = nav_destination(index);
        if (index >= 0 && index < pages_->count()) {
            const bool changed = pages_->currentIndex() != index;
            if (index != atlas_target_page_) set_atlas_origin(QString(), -1);
            // Option Chain (45) is the Terminal's live chain, full width; the
            // Terminal itself opens back on the market watch.
            if (index == 45) {
                pages_->setCurrentWidget(terminal_);
                terminal_->show_view(QStringLiteral("chain"));
                chain_shown_ = true;
            } else {
                if (index == 2 && chain_shown_) terminal_->show_view(QStringLiteral("watch"));
                chain_shown_ = false;
                pages_->setCurrentIndex(index);
            }
            nav_->select_page(index);
            sync_screen_tabs(index);
            sync_header(index);
            if (changed && index == 1) rebuild_chart();
            refresh_workspace_controls();
            if (requested != index) statusBar()->showMessage(
                QStringLiteral("%1 moved to %2.")
                    .arg(QString::fromUtf8(kNavigationPages[static_cast<std::size_t>(requested)].label),
                         QString::fromUtf8(kNavigationPages[static_cast<std::size_t>(index)].label)), 10000);
        }
    }

    /// The app bar names the screen on show (a tab shows its main screen) and
    /// its sidebar group.
    void sync_header(int index) {
        if (header_title_ == nullptr) return;
        const int screen = nav_screen_of(index) >= 0 ? nav_screen_of(index) : index;
        const auto& page = kNavigationPages[static_cast<std::size_t>(screen)];
        header_title_->setText(QString::fromUtf8(page.label));
        header_crumb_->setText(QString::fromUtf8(kNavigationGroups[static_cast<std::size_t>(page.group)].label));
        // "Today / Today" says nothing twice: the crumb shows only when it adds.
        const bool crumb = header_crumb_->text() != header_title_->text();
        header_crumb_->setVisible(crumb);
        if (auto* sep = header_->findChild<QLabel*>(QStringLiteral("pageCrumbSep"))) sep->setVisible(crumb);
        // Never clipped by the controls beside it.
        header_title_->setMinimumWidth(header_title_->sizeHint().width());
        header_crumb_->setMinimumWidth(header_crumb_->sizeHint().width());
    }

    /// The tabs across the top of a main screen: the pages it is built from.
    void sync_screen_tabs(int index) {
        if (screen_tabs_ == nullptr) return;
        const NavigationScreen* screen = nav_screen(nav_screen_of(index));
        const QSignalBlocker block(screen_tabs_);
        while (screen_tabs_->count() > 0) screen_tabs_->removeTab(0);
        int shown = 0;
        if (screen != nullptr) {
            for (const int t : screen->tabs) {
                if (t < 0) break;
                const int i = screen_tabs_->addTab(t == screen->page
                    ? QString::fromUtf8(screen->first_tab)
                    : QString::fromUtf8(kNavigationPages[static_cast<std::size_t>(t)].label)
                        .replace(QLatin1Char('&'), QStringLiteral("&&")));
                screen_tabs_->setTabData(i, t);
                if (t == index) screen_tabs_->setCurrentIndex(i);
                ++shown;
            }
        }
        screen_tabs_->setVisible(shown > 1);
    }
    [[nodiscard]] QTabBar* screen_tabs() const noexcept { return screen_tabs_; }

    /// Say whether the tape is real instruments or the synthetic fallback.
    ///
    /// THE STATUS BAR MUST NAME THIS. A grid of real prices and a grid of
    /// fabricated ones look identical, and P11Q-01's first version put real
    /// tickers on a random walk -- so the one thing that cannot be left
    /// implicit is which of the two is on screen.
    void set_tape_is_real(bool real, std::size_t sessions,
                          const QString& why_not,
                          std::int64_t first_ns = 0,
                          std::int64_t last_ns = 0) {
        tape_real_ = real;
        tape_sessions_ = sessions;
        tape_first_ns_ = first_ns;
        tape_last_ns_ = last_ns;
        tape_error_ = why_not;
        refresh_status();
    }

    /// Run the Models page's walk-forward evaluation. For `--train`; the
    /// button is the normal way in.
    void train_selected() {
        if (models_panel_ != nullptr) {
            models_panel_->run_walk_forward();
        }
    }

    /// The same, by name. Returns false if nothing matched.
    ///
    /// THE INDEX FORM FAILS SILENTLY, WHICH IS WHY THIS EXISTS. `--page models`
    /// went through `QString::toInt()`, which returns 0 for anything
    /// unparseable, so a mistyped page name opened page 0 and looked like it
    /// had worked. A capture taken that way shows the wrong panel and says
    /// nothing about it -- and one was, in this session. Rule 9 (an ambiguous
    /// input blocks and raises rather than guessing) applies to the tooling as
    /// much as to the engine, because tooling that guesses is how a wrong
    /// screenshot reaches a review.
    bool show_page(const QString& name) {
        const int i = nav_page_index(name);
        if (i < 0 || i >= pages_->count()) {
            return false;
        }
        show_page(i);
        return true;
    }

    /// Drain `n` ticks immediately, so a screenshot or a test starts with a
    /// populated chart instead of an empty one.
    void prime(std::size_t n) {
        seek(static_cast<int>(n));
    }

    /// Press the current page's compute button, if it has one.
    ///
    /// P31-02. `--page` opens on a compute page and the page says "Not run
    /// yet. Press the button above." -- which is correct behaviour and makes
    /// a screenshot of it useless: every one of these pages computes on
    /// demand, deliberately, so that nothing on screen is a cached number
    /// nobody can reproduce.
    ///
    /// This is the same escape `--train` already is for the Models panel, and
    /// it exists for the reason the comment beside `--page` in main.cpp gives:
    /// a capture cannot click, and synthesising a keystroke sends it to
    /// whatever window has focus. It calls click() on the page's own button,
    /// so it runs EXACTLY the path a person's click runs -- it does not reach
    /// past the widget to call the report function itself, which would make
    /// the capture prove something the button does not.
    ///
    /// Returns false when the current page has no compute button, which is
    /// most of them: the grid, the chart and the watchlist are live and have
    /// nothing to press.
    /// Connect the Terminal's price stream, as its button would.
    ///
    /// For --stream, which exists for the reason --compute and --train do: a
    /// capture script must not synthesise a click, because a synthesised click
    /// goes to whatever window has focus.
    void connect_stream() {
        if (terminal_ != nullptr && terminal_->stream() != nullptr) {
            terminal_->stream()->start(QStringLiteral("127.0.0.1"), 7421);
        }
    }

    /// Run the live feed by itself during market hours (09:00-15:45 IST,
    /// weekdays); off for scripted runs.
    void set_live_feed_on_open(bool on) {
        if (terminal_ != nullptr) terminal_->set_autostart_feed(on);
    }

    /// Open one of the Terminal's views (watch, chain, models, positions,
    /// operations), for --terminal-view: the same reason as --stream.
    /// False when there is no such view.
    bool show_terminal_view(const QString& view) {
        return terminal_ != nullptr && terminal_->show_view(view);
    }

    bool compute_current() {
        // dynamic_cast, not qobject_cast: ComputePage is a plain QWidget
        // subclass with no Q_OBJECT macro, and adding one would put it in
        // AUTOMOC's path for every target that includes quant_pages.hpp --
        // five test binaries, each of which would then need the header in its
        // own source list or link against a moc generated for a different
        // target. RTTI is on and this is a UI action, not a hot path.
        auto* page = dynamic_cast<ComputePage*>(pages_->currentWidget());
        // A study page in trade-log tabs (desktop/trade_log_tabs.hpp): its first tab.
        if (auto* tabs = qobject_cast<QTabWidget*>(pages_->currentWidget());
            page == nullptr && tabs != nullptr && tabs->objectName() == QLatin1String("tradeLogTabs")) {
            for (int t = 0; t < tabs->count() && page == nullptr; ++t)
                if ((page = dynamic_cast<ComputePage*>(tabs->widget(t))) != nullptr) tabs->setCurrentIndex(t);
        }
        if (page == nullptr) { return false; }
        page->button()->click();
        return true;
    }

    /// Route a stable Atlas identity to the workspace declared by its row.
    [[nodiscard]] bool open_model(const QString& id) {
        const AtlasRow* row = atlas_row_by_id(id);
        if (row == nullptr) return false;
        int page = row->page >= 0 ? nav_destination(row->page)
                                  : nav_page_index(QStringLiteral("models.overview"));
        if (page < 0 || page >= pages_->count()) return false;
        if (page == nav_page_index(QStringLiteral("models.overview"))) {
            if (models_panel_ == nullptr || !models_panel_->focus_atlas_model(id)) {
                return false;
            }
        }
        atlas_target_page_ = page;
        show_page(page);
        set_atlas_origin(id, page);
        return true;
    }

    /// Back to the Model Atlas from a model page (the bar's button, Backspace).
    bool atlas_back() {
        if (atlas_origin_.isEmpty()) return false;
        const QString id = atlas_origin_;
        set_atlas_origin(QString(), -1);
        show_page(32);
        if (auto* atlas = qobject_cast<QWidget*>(pages_->widget(32)); atlas != nullptr) {
            if (auto* panel = dynamic_cast<AtlasPanel*>(atlas); panel != nullptr) {
                if (const AtlasRow* row = atlas_row_by_id(id)) panel->focus_model(QString::fromUtf8(row->model));
            }
        }
        return true;
    }
    [[nodiscard]] QWidget* atlas_bar() const noexcept { return atlas_bar_; }
    [[nodiscard]] QString atlas_origin() const { return atlas_origin_; }

    // ---- halt (F11 + F12) ----------------------------------------------------
    /// The chord: halt when trading runs, offer resume when it is halted.
    void halt_chord() {
        if (terminal_ == nullptr) return;
        if (!terminal_->halted()) { (void)halt_now(); return; }
        HaltResumeDialog d(terminal_->halt_summary(), this);
        if (resume_answer_) {                       // tests answer for the dialog
            const QString why = resume_answer_();
            if (!why.isEmpty()) (void)resume(why);
            return;
        }
        if (d.exec() == QDialog::Accepted) (void)resume(d.reason());
    }
    bool halt_now(const QString& how = QStringLiteral("F11+F12 on the desktop")) {
        const bool ok = terminal_ != nullptr && terminal_->halt_trading(user_, how);
        statusBar()->showMessage(ok ? QStringLiteral("HALTED: no new orders or entries. F11+F12 again to resume.")
                                    : QStringLiteral("HALT NOT WRITTEN: data/kill_request.json could not be written."), 15000);
        refresh_status();
        return ok;
    }
    bool resume(const QString& reason) {
        if (role_ != Role::Admin) {
            statusBar()->showMessage(QStringLiteral("Only an admin can resume after a halt."), 15000);
            return false;
        }
        const bool ok = terminal_ != nullptr && terminal_->resume_trading(user_, reason);
        statusBar()->showMessage(ok ? QStringLiteral("Resumed. LIVE is off; switch it on in the Terminal for real orders.")
                                    : QStringLiteral("Not resumed: the halt request changed or could not be cleared."), 15000);
        refresh_status();
        return ok;
    }
    /// Tests: answer the resume dialog with this reason ("" = stay halted).
    void set_resume_answer(std::function<QString()> f) { resume_answer_ = std::move(f); }
    [[nodiscard]] HaltChord* halt_chord_filter() const noexcept { return chord_; }

    // ---- PAPER / LIVE / HALTED on every page ---------------------------------
    /// "PAPER", "LIVE" or "HALTED", as the top edge and the status bar show it.
    [[nodiscard]] QString trading_mode() const {
        if (terminal_ == nullptr) return QStringLiteral("PAPER");
        return terminal_->halted() ? QStringLiteral("HALTED") : terminal_->live_on() ? QStringLiteral("LIVE") : QStringLiteral("PAPER");
    }
    /// Tests: answer the halt question ("" = keep trading).
    void set_halt_answer(std::function<bool()> f) { halt_answer_ = std::move(f); }

    // ---- Ctrl+K --------------------------------------------------------------
    [[nodiscard]] CommandPalette* palette() const noexcept { return palette_; }
    void open_palette() {
        palette_->set_entries(palette_entries());
        palette_->open_over(this);
    }

    // ---- layouts -------------------------------------------------------------
    /// Arrange the window as `l` says. Presentation only.
    void apply_layout(const SavedLayout& l) {
        nav_->set_mode(l.sidebar_compact ? NavigationMode::Compact : NavigationMode::Expanded);
        news_->setVisible(l.news);
        nav_settings_->setValue(QStringLiteral("news/visible"), l.news);
        if (l.simple >= 0) simple_mode::set(l.simple == 1);
        if (auto* split = terminal_->findChild<QSplitter*>(QString{}, Qt::FindDirectChildrenOnly);
            split != nullptr && l.terminal_sizes.size() == split->count()) {
            QList<int> sizes;
            for (const QString& v : l.terminal_sizes) sizes << std::max(1, v.toInt());
            split->setSizes(sizes);
            (void)save_terminal_layout(split, *nav_settings_);
        }
        (void)show_page(l.page);
        if (!l.terminal_view.isEmpty()) (void)show_terminal_view(l.terminal_view);
        nav_->save_state(*nav_settings_);
        statusBar()->showMessage(QStringLiteral("Layout: %1").arg(l.name), 4000);
    }
    /// The window as it is now, under `name`.
    [[nodiscard]] SavedLayout current_layout(const QString& name) const {
        SavedLayout l;
        l.name = name;
        l.page = nav_page_id(pages_->currentIndex());
        l.sidebar_compact = nav_->mode() == NavigationMode::Compact;
        l.news = news_->isVisible();
        l.simple = simple_mode::on() ? 1 : 0;
        if (auto* split = terminal_->findChild<QSplitter*>(QString{}, Qt::FindDirectChildrenOnly))
            for (const int v : split->sizes()) l.terminal_sizes << QString::number(v);
        return l;
    }
    /// Save the window as it is under `name`; false for an empty name.
    bool save_current_layout(const QString& name) {
        const QString n = name.simplified();
        if (n.isEmpty()) return false;
        save_layout(*nav_settings_, current_layout(n));
        nav_settings_->sync();
        statusBar()->showMessage(QStringLiteral("Saved layout %1").arg(n), 4000);
        return true;
    }
    [[nodiscard]] std::vector<SavedLayout> saved_layouts() const { return load_layouts(*nav_settings_); }

    /// Select a chart data source by index. Same reason as `show_page`:
    /// starting where the work is, without simulating a click.
    void show_source(int index) {
        if (source_ != nullptr && index >= 0 && index < source_->count()) {
            source_->setCurrentIndex(index);
        }
    }

    /// Re-read dataset/ into the grid's tape. Returns what happened, in
    /// one line, for the caller to show where the user is already looking.
    ///
    /// P34-01. The tape was read once, in main(), before the window existed.
    /// So altair_dataset_update could bring every series current and the grid
    /// would go on replaying the bars it loaded at startup -- the status line
    /// would even keep reporting the OLD last-bar date, which is worse than
    /// showing nothing because it is a specific wrong answer.
    ///
    /// IT REFUSES ON THE SYNTHETIC TAPE, and that is not laziness. When
    /// dataset/ was unreadable at startup, main() registered the FABRICATED
    /// instruments -- different tokens, names suffixed "(syn)". Swapping the
    /// tape underneath them would feed real ticks to rows that cannot match
    /// them: every tick unknown, every row frozen at its fake price, and the
    /// window looking like it had updated. Rule 9 -- say so and change
    /// nothing.
    [[nodiscard]] QString reload_tape() {
        if (!tape_real_) {
            return QStringLiteral(
                "· grid NOT reloaded -- this window opened on the SYNTHETIC "
                "tape, so its rows are fabricated instruments and real ticks "
                "would not match them. Restart to pick up the real tape.");
        }
        RealTape fresh =
            load_real_tape(QStringLiteral(ALTAIR_DATASET_DIR), sessions_);
        if (!fresh.ok()) {
            // The tape ON SCREEN is left exactly as it was. A failed reload
            // must not empty a grid that was working.
            return QStringLiteral("· grid NOT reloaded, and the old tape is "
                                  "untouched: %1").arg(fresh.error);
        }
        const std::size_t was = count_;
        owned_tape_ = std::move(fresh.ticks);
        ticks_ = owned_tape_.data();
        count_ = owned_tape_.size();
        set_tape_is_real(true, fresh.sessions, QString(), fresh.first_ns,
                         fresh.last_ns);
        restart();
        return QStringLiteral("· grid reloaded: %1 bars over %2 session(s), "
                              "last %3  (was %4 bars)")
            .arg(count_)
            .arg(fresh.sessions)
            .arg(QDateTime::fromMSecsSinceEpoch(fresh.last_ns / 1'000'000,
                                                ist_tz())
                     .toString(QStringLiteral("yyyy-MM-dd HH:mm")))
            .arg(was);
    }

    void add_instrument(std::uint32_t token, const QString& symbol,
                        bool reports_volume = true) {
        model_->add_instrument(token, symbol, reports_volume);
        instrument_->addItem(symbol, token);
    }

protected:
    void keyPressEvent(QKeyEvent* event) override {
        // Backspace reaches the window only when nothing focused used it (a
        // text field keeps its own Backspace), so typing never navigates.
        if (event->key() == Qt::Key_Backspace && event->modifiers() == Qt::NoModifier && atlas_back()) {
            event->accept();
            return;
        }
        QMainWindow::keyPressEvent(event);
    }

private:
    void set_atlas_origin(const QString& id, int page) {
        atlas_origin_ = id;
        atlas_target_page_ = id.isEmpty() ? -1 : page;
        if (atlas_bar_ == nullptr) return;
        const AtlasRow* row = id.isEmpty() ? nullptr : atlas_row_by_id(id);
        atlas_bar_->setVisible(row != nullptr);
        if (row != nullptr)
            atlas_title_->setText(QStringLiteral("<b>%1</b> <span style='color:#9198A6'>· %2</span>")
                                      .arg(QString::fromUtf8(row->model).toHtmlEscaped(),
                                           QString::fromUtf8(row->family).toHtmlEscaped()));
    }

    void restart() {
        replayer_ = Replayer(ticks_, count_);
        model_->reset_values();
        applied_ = 0;
        last_ts_ns_ = 0;
        clock_ = MarketClock(DemoSessionTimes::trading(),
                             DemoSessionTimes::pre_open());
        refresh_status();
    }

    /// Seek to a tick index. Backwards means REPLAYING FORWARD from the start,
    /// because `Replayer` has no rewind and should not grow one.
    void seek(int target) {
        const auto want = static_cast<std::size_t>(target);
        if (want < applied_) {
            replayer_ = Replayer(ticks_, count_);
            model_->reset_values();
            applied_ = 0;
            last_ts_ns_ = 0;
        }
        while (applied_ < want) {
            const auto t = replayer_.next();
            if (!t.has_value()) {
                break;
            }
            model_->apply_tick(*t);
            last_ts_ns_ = t->ts.ns_since_epoch();
            clock_.observe(t->ts);
            ++applied_;
        }
        refresh_status();
    }

    void open_filter(int column) {
        QStringList values;
        int blanks = 0;
        model_->column_values(column, values, blanks);

        const QString label =
            model_->headerData(column, Qt::Horizontal).toString();
        const bool numeric = column != TickModel::ColSymbol;

        FilterDialog dlg(label, column, numeric, values, blanks,
                         proxy_->filter_for(column), this);
        if (dlg.exec() != QDialog::Accepted) {
            return;
        }
        const ColumnFilter f = dlg.result();
        if (f.active()) {
            proxy_->set_filter(column, f);
        } else {
            proxy_->clear_filter(column);
        }
        mark_filtered_headers();
        refresh_status();
    }

    void header_context_menu(const QPoint& pos) {
        const int col = view_->horizontalHeader()->logicalIndexAt(pos);
        if (col < 0) {
            return;
        }
        QMenu menu(this);
        auto* filter = menu.addAction(QStringLiteral("Filter…"));
        auto* clear = menu.addAction(QStringLiteral("Clear this filter"));
        clear->setEnabled(proxy_->has_filter(col));
        menu.addSeparator();
        auto* clear_all = menu.addAction(QStringLiteral("Clear all filters"));
        clear_all->setEnabled(proxy_->active_filter_count() > 0);

        QAction* chosen = menu.exec(
            view_->horizontalHeader()->mapToGlobal(pos));
        if (chosen == filter) {
            open_filter(col);
        } else if (chosen == clear) {
            proxy_->clear_filter(col);
            mark_filtered_headers();
            refresh_status();
        } else if (chosen == clear_all) {
            proxy_->clear_all();
            mark_filtered_headers();
            refresh_status();
        }
    }

private:
    ModelPanel* models_panel_ = nullptr;
    TerminalPage* terminal_ = nullptr;
    AuditPanel* audit_panel_ = nullptr;
    bool tape_real_ = false;
    std::size_t tape_sessions_ = 0;
    std::int64_t tape_first_ns_ = 0;
    std::int64_t tape_last_ns_ = 0;
    QString tape_error_;
    DepthLadder* ladder_ = nullptr;
    NewsTicker* news_ = nullptr;

    std::function<bool()> halt_answer_;

    void refresh_mode() {
        if (mode_btn_ == nullptr || mode_bar_ == nullptr) return;
        const QString mode = trading_mode();
        if (mode == mode_shown_) return;
        mode_shown_ = mode;
        set_style_property(mode_bar_, "mode", mode.toLower());
        if (mode == QLatin1String("HALTED")) {
            const QString why = terminal_->halt_summary();
            nav_settings_->setValue(QStringLiteral("safety/last_halt"), why);
            mode_btn_->setText(QStringLiteral("\u25A0 HALTED \u00B7 Resume\u2026"));
            set_variant(mode_btn_, QStringLiteral("halted"));
            mode_btn_->setToolTip(QStringLiteral("%1.\nNo new orders or entries. Click (or F11+F12) to resume; an admin gives the reason.").arg(why));
        } else {
            const QString last = nav_settings_ != nullptr ? nav_settings_->value(QStringLiteral("safety/last_halt")).toString() : QString{};
            const bool live = mode == QLatin1String("LIVE");
            // The label is the mode AND what a click does (it halts): a switch
            // that read "PAPER · no real orders" and then halted surprised people.
            mode_btn_->setText(live ? QStringLiteral("\u25CF LIVE \u00B7 Halt\u2026") : QStringLiteral("PAPER \u00B7 Halt\u2026"));
            set_variant(mode_btn_, live ? QStringLiteral("live") : QStringLiteral("paper"));
            mode_btn_->setToolTip(QStringLiteral("%1\nClick to HALT all trading now (asks first). F11+F12 does the same.%2")
                                      .arg(live ? QStringLiteral("LIVE: orders go to FYERS within the Terminal's caps.")
                                                : QStringLiteral("PAPER: the models trade on paper; nothing reaches a broker."),
                                           last.isEmpty() ? QString{} : QStringLiteral("\nLast halt: ") + last));
        }
    }

    void mode_clicked() {
        if (terminal_ == nullptr) return;
        if (terminal_->halted()) { halt_chord(); return; }
        const bool yes = halt_answer_ ? halt_answer_()
            : QMessageBox::question(this, QStringLiteral("Halt all trading"),
                                    QStringLiteral("Halt all trading now?\n\nOpen orders are cancelled at the broker, nothing new is "
                                                   "sent and LIVE switches off. An admin resumes with a reason."),
                                    QMessageBox::Yes | QMessageBox::No, QMessageBox::No) == QMessageBox::Yes;
        if (yes) (void)halt_now(QStringLiteral("status bar switch"));
    }

    void fill_layout_menu(QMenu* m) {
        m->clear();
        for (const auto& l : builtin_layouts())
            m->addAction(l.name, this, [this, l] { apply_layout(l); });
        const auto mine = saved_layouts();
        if (!mine.empty()) {
            m->addSeparator();
            for (const auto& l : mine) m->addAction(l.name, this, [this, l] { apply_layout(l); });
        }
        m->addSeparator();
        m->addAction(QStringLiteral("Save this layout\u2026"), this, [this] {
            bool ok = false;
            const QString n = QInputDialog::getText(this, QStringLiteral("Save layout"), QStringLiteral("Name"), QLineEdit::Normal, {}, &ok);
            if (ok) (void)save_current_layout(n);
        });
        if (!mine.empty()) {
            auto* del = m->addMenu(QStringLiteral("Delete a saved layout"));
            for (const auto& l : mine)
                del->addAction(l.name, this, [this, n = l.name] {
                    remove_layout(*nav_settings_, n);
                    nav_settings_->sync();
                });
        }
    }

    [[nodiscard]] std::vector<PaletteEntry> palette_entries() {
        std::vector<PaletteEntry> e;
        for (const int i : kNavigationOrder) {
            const auto& p = kNavigationPages[static_cast<std::size_t>(i)];
            e.push_back({QString::fromUtf8(p.label), QStringLiteral("Page"),
                         QString::fromUtf8(kNavigationGroups[static_cast<std::size_t>(p.group)].label), [this, i] { show_page(i); }});
        }
        for (int i = 0; i < static_cast<int>(kNavigationPages.size()); ++i) {
            if (nav_listed(i) || !nav_visible(i)) continue;   // a tab of a main screen
            const auto& p = kNavigationPages[static_cast<std::size_t>(i)];
            const int screen = nav_screen_of(i);
            e.push_back({QString::fromUtf8(p.label), QStringLiteral("Page"),
                         screen >= 0 ? QString::fromUtf8(kNavigationPages[static_cast<std::size_t>(screen)].label) : QStringLiteral("model page"),
                         [this, i] { show_page(i); }});
        }
        for (const auto& [view, label] : {std::pair{"watch", "Terminal: market watch"}, std::pair{"chain", "Terminal: option chain"},
                                         std::pair{"positions", "Terminal: net positions"},
                                         std::pair{"operations", "Terminal: operations"}})
            e.push_back({QString::fromUtf8(label), QStringLiteral("View"), QString{}, [this, v = QString::fromLatin1(view)] {
                             show_page(QStringLiteral("market.terminal"));
                             (void)show_terminal_view(v);
                         }});
        for (const auto& row : kAtlasRows) {
            const QString id = QStringLiteral("atlas.%1").arg(QString::number(static_cast<qulonglong>(atlas_model_id(row)), 16));
            e.push_back({QString::fromUtf8(row.model), QStringLiteral("Model"), QString::fromUtf8(row.family),
                         [this, id] { if (!open_model(id)) show_page(32); }});
        }
        for (const auto& l : builtin_layouts())
            e.push_back({QStringLiteral("Layout: ") + l.name, QStringLiteral("Layout"), QString{}, [this, l] { apply_layout(l); }});
        for (const auto& l : saved_layouts())
            e.push_back({QStringLiteral("Layout: ") + l.name, QStringLiteral("Layout"), QStringLiteral("saved"), [this, l] { apply_layout(l); }});
        e.push_back({QStringLiteral("Show or hide the news bar"), QStringLiteral("Action"), QStringLiteral("Ctrl+Shift+N"), [this] {
                         news_->setVisible(!news_->isVisible());
                         nav_settings_->setValue(QStringLiteral("news/visible"), news_->isVisible());
                     }});
        e.push_back({QStringLiteral("Collapse or expand the sidebar"), QStringLiteral("Action"), QStringLiteral("Ctrl+B"), [this] {
                         nav_->set_mode(nav_->mode() == NavigationMode::Expanded ? NavigationMode::Compact : NavigationMode::Expanded);
                     }});
        e.push_back({QStringLiteral("Simple view"), QStringLiteral("Action"), QString{}, [] { simple_mode::set(true); }});
        e.push_back({QStringLiteral("Advanced view"), QStringLiteral("Action"), QString{}, [] { simple_mode::set(false); }});
        e.push_back({QStringLiteral("Search pages in the sidebar"), QStringLiteral("Action"), QString{}, [this] { nav_->show_search(); }});
        return e;
    }

    /// The tree that holds data/ (the source tree in a build, else the working directory).
    [[nodiscard]] static QString source_root() {
#ifdef ALTAIR_SOURCE_DIR
        return QStringLiteral(ALTAIR_SOURCE_DIR);
#else
        return QDir::currentPath();
#endif
    }

    void build_nav() {
        nav_ = new WorkspaceNavigation(this);
        nav_->set_account(user_, role_name(role_));
        pages_ = new WorkspacePages;
        // One gutter for every page, so content never touches the chrome.
        pages_->setContentsMargins(20, 14, 20, 12);
        nav_->activate = [this](int index) { show_page(index); };
        auto* viewport = new QScrollArea;
        viewport->setObjectName(QStringLiteral("workspaceViewport"));
        viewport->setAccessibleName(QStringLiteral("Scrollable workspace"));
        viewport->setWidgetResizable(true);
        viewport->setFrameShape(QFrame::NoFrame);
        viewport->setWidget(pages_);
        connect(pages_, &QStackedWidget::currentChanged, viewport, [viewport] {
            viewport->horizontalScrollBar()->setValue(0);
            viewport->verticalScrollBar()->setValue(0);
        });

        // A model page opened from the Model Atlas carries a bar: back to the
        // Atlas (Backspace) and the model's ⓘ.
        atlas_bar_ = new QWidget;
        atlas_bar_->setObjectName(QStringLiteral("atlasBackBar"));

        auto* bar = new QHBoxLayout(atlas_bar_);
        bar->setContentsMargins(10, 4, 10, 4);
        auto* back = new QPushButton(QStringLiteral("\u2190  Scoreboard"), atlas_bar_);
        back->setObjectName(QStringLiteral("atlasBackButton"));
        back->setToolTip(QStringLiteral("Back to the Model Atlas  ·  Backspace"));
        bar->addWidget(back);
        atlas_title_ = new QLabel(atlas_bar_);
        atlas_title_->setTextFormat(Qt::RichText);
        bar->addWidget(atlas_title_, 1);
        auto* info = new QPushButton(QStringLiteral("\u24D8"), atlas_bar_);
        info->setObjectName(QStringLiteral("atlasPageInfo"));
        info->setToolTip(QStringLiteral("What this model is for, how it was trained, on what data, and what it does in the real market"));
        bar->addWidget(info);
        connect(back, &QPushButton::clicked, this, [this] { (void)atlas_back(); });
        connect(info, &QPushButton::clicked, this, [this] {
            if (const AtlasRow* row = atlas_row_by_id(atlas_origin_)) show_atlas_info(this, *row);
        });
        atlas_bar_->hide();
        auto* right = new QWidget;
        auto* rv = new QVBoxLayout(right);
        rv->setContentsMargins(0, 0, 0, 0);
        rv->setSpacing(0);
        // The news bar, across the top of every page (desktop/news_ticker.hpp).
#ifdef ALTAIR_SOURCE_DIR
        news_ = new NewsTicker(QStringLiteral(ALTAIR_SOURCE_DIR), live_detail::find_helper(QStringLiteral("altair_news")), right);
#else
        news_ = new NewsTicker(QDir::currentPath(), live_detail::find_helper(QStringLiteral("altair_news")), right);
#endif
        // The window's top edge says PAPER, LIVE or HALTED on every page.
        mode_bar_ = new QFrame(right);
        mode_bar_->setObjectName(QStringLiteral("tradingModeBar"));
        mode_bar_->setFixedHeight(3);
        rv->addWidget(mode_bar_);
        // The app bar (UI v3, 2026-12-07): where you are on the left, the
        // app-wide controls on the right, in one fixed order on every page:
        // Search, Simple/Advanced, Layout, Help | PAPER/LIVE. Nothing global
        // lives inside a page or the status bar any more.
        header_ = new QWidget(right);
        header_->setObjectName(QStringLiteral("appHeader"));
        auto* hh = new QHBoxLayout(header_);
        // UI v5: "Trade / Live Models" on one line, the screen's tabs
        // underneath it, inside the bar (no separate strip).
        hh->setContentsMargins(24, 10, 16, 0);
        hh->setSpacing(8);
        auto* titles = new QVBoxLayout;
        titles->setContentsMargins(0, 0, 0, 0);
        titles->setSpacing(2);
        auto* title_row = new QHBoxLayout;
        title_row->setContentsMargins(0, 2, 0, 0);
        title_row->setSpacing(8);
        header_crumb_ = new QLabel(header_);
        header_crumb_->setObjectName(QStringLiteral("pageCrumb"));
        header_crumb_->setTextFormat(Qt::PlainText);
        auto* crumb_sep = new QLabel(QStringLiteral("/"), header_);
        crumb_sep->setObjectName(QStringLiteral("pageCrumbSep"));
        header_title_ = new QLabel(header_);
        header_title_->setObjectName(QStringLiteral("pageTitle"));
        header_title_->setTextFormat(Qt::PlainText);
        title_row->addWidget(header_crumb_, 0, Qt::AlignBaseline);
        title_row->addWidget(crumb_sep, 0, Qt::AlignBaseline);
        title_row->addWidget(header_title_, 0, Qt::AlignBaseline);
        title_row->addStretch(1);
        titles->addLayout(title_row);
        screen_tabs_ = new QTabBar(header_);
        screen_tabs_->setObjectName(QStringLiteral("screenTabs"));
        screen_tabs_->setDrawBase(false);
        screen_tabs_->setExpanding(false);
        screen_tabs_->hide();
        connect(screen_tabs_, &QTabBar::tabBarClicked, this, [this](int i) {
            if (i >= 0) show_page(screen_tabs_->tabData(i).toInt());
        });
        titles->addWidget(screen_tabs_, 0, Qt::AlignLeft);
        titles->addSpacing(8);
        hh->addLayout(titles);
        // A market alert sits in the bar's empty middle while it runs: the tabs keep their width, no page moves.
        auto* alert = new AlertBox(source_root(), header_);
        alert->open = [this] { show_page(48); };
        hh->addWidget(alert, 1, Qt::AlignTop);
        auto* actions = new QHBoxLayout;
        actions->setContentsMargins(0, 0, 0, 10);
        actions->setSpacing(6);
        hh->addLayout(actions);
        hh->setAlignment(actions, Qt::AlignTop);
        hh = actions;
        auto* find = new QPushButton(QStringLiteral("Search      Ctrl K"), header_);
        find->setIcon(line_icon(QStringLiteral("search"), 16));
        find->setIconSize(QSize(16, 16));
        find->setObjectName(QStringLiteral("headerSearch"));
        find->setToolTip(QStringLiteral("Pages, models and actions · Ctrl+K"));
        find->setCursor(Qt::PointingHandCursor);
        connect(find, &QPushButton::clicked, this, [this] { open_palette(); });
        hh->addWidget(find);
        hh->addWidget(simple_mode::button(header_));
        header_actions_ = hh;
        rv->addWidget(header_);
        rv->addWidget(atlas_bar_);
        rv->addWidget(viewport, 1);
        // The news runs along the bottom, like a ticker, out of the way of the page.
        rv->addWidget(news_);

        auto* split = new QWidget;
        auto* h = new QHBoxLayout(split);
        h->setContentsMargins(0, 0, 0, 0);
        h->setSpacing(0);
        h->addWidget(nav_);
        h->addWidget(right, 1);
        setCentralWidget(split);
    }

    void refresh_workspace_controls() {}

    void build_workspace_controls() {
        // Full screen: no toolbar, no menu bar. Per-user presentation state
        // stays (sidebar width and groups, the terminal's pane sizes, the GETS
        // settings). Hex encoding prevents settings path injection.
        nav_settings_ = new QSettings(QSettings::defaultFormat(), QSettings::UserScope,
                                     QStringLiteral("Altair"), QStringLiteral("Desktop"), this);
        nav_settings_->beginGroup(QStringLiteral("workspace/v1/") +
                                  QString::fromLatin1(user_.toUtf8().toHex()));
        nav_->restore_state(*nav_settings_);
        // The sidebar is always shown: a hidden-navigation state saved by an
        // older build would otherwise leave no way back.
        if (nav_->mode() == NavigationMode::Hidden) nav_->set_mode(NavigationMode::Expanded);
        if (terminal_->gets() != nullptr) terminal_->gets()->set_settings(nav_settings_);
        auto* terminal_split = terminal_->findChild<QSplitter*>(QString{}, Qt::FindDirectChildrenOnly);
        if (terminal_split) {
            terminal_split->setChildrenCollapsible(false);
            if (!restore_terminal_layout(terminal_split, *nav_settings_))
                statusBar()->showMessage(QStringLiteral("Saved terminal layout is invalid; defaults retained."), 15000);
            connect(terminal_split, &QSplitter::splitterMoved, this, [this, terminal_split] {
                if (!save_terminal_layout(terminal_split, *nav_settings_))
                    statusBar()->showMessage(QStringLiteral("Terminal layout could not be saved."), 15000);
            });
        }
        // Ctrl+K: the command palette (desktop/command_palette.hpp). The
        // sidebar keeps its own page search.
        palette_ = new CommandPalette(this);
        auto* search = new QAction(QStringLiteral("Command palette"), this);
        search->setShortcut(QKeySequence(QStringLiteral("Ctrl+K")));
        connect(search, &QAction::triggered, this, [this] { open_palette(); });
        addAction(search);
        // The news bar: shown unless the person hid it; Ctrl+Shift+N toggles.
        news_->setVisible(nav_settings_->value(QStringLiteral("news/visible"), true).toBool());
        news_->on_hidden = [this] { nav_settings_->setValue(QStringLiteral("news/visible"), false); };
        auto* news_toggle = new QShortcut(QKeySequence(QStringLiteral("Ctrl+Shift+N")), this);
        connect(news_toggle, &QShortcut::activated, this, [this] {
            news_->setVisible(!news_->isVisible());
            nav_settings_->setValue(QStringLiteral("news/visible"), news_->isVisible());
        });
        nav_->on_state_changed = [this] { nav_->save_state(*nav_settings_); };
        show_page(nav_->current_page());
        nav_->save_state(*nav_settings_);
        nav_settings_->sync();
        if (!nav_->recovery_notice().isEmpty())
            statusBar()->showMessage(nav_->recovery_notice(), 15000);
        if (nav_settings_->status() != QSettings::NoError)
            statusBar()->showMessage(QStringLiteral("Navigation preferences could not be saved."), 15000);
        menuBar()->hide();
    }

    void build_watchlist() {
        model_ = new TickModel(this);
        proxy_ = new FilterProxy(this);
        proxy_->setSourceModel(model_);

        view_ = new QTableView;
        view_->setModel(proxy_);
        view_->setSelectionBehavior(QAbstractItemView::SelectRows);
        view_->setAlternatingRowColors(true);
        view_->verticalHeader()->setVisible(false);
        view_->setEditTriggers(QAbstractItemView::NoEditTriggers);
        view_->setSortingEnabled(true);   // sorts on SortRole, not the string
        view_->sortByColumn(TickModel::ColSymbol, Qt::AscendingOrder);

        auto* hh = view_->horizontalHeader();
        hh->setStretchLastSection(false);
        hh->setSectionResizeMode(TickModel::ColSymbol, QHeaderView::Stretch);
        for (int c = TickModel::ColLast; c < TickModel::ColumnCount; ++c) {
            hh->setSectionResizeMode(c, QHeaderView::ResizeToContents);
        }
        hh->setContextMenuPolicy(Qt::CustomContextMenu);
        connect(hh, &QHeaderView::customContextMenuRequested,
                this, &MainWindow::header_context_menu);
        connect(hh, &QHeaderView::sectionDoubleClicked,
                this, &MainWindow::open_filter);

        auto* page = new QWidget;
        auto* v = new QVBoxLayout(page);
        auto* hint = new QLabel(QStringLiteral(
            "Click a header to sort · double-click or right-click a header to "
            "filter"));
        set_role(hint, QStringLiteral("note"));
        v->addWidget(hint);

        // P11Q-03. The ladder sits BESIDE the grid, in a splitter, because
        // the card puts it "on the tick grid" and depth is read against the
        // trade that just printed. It is given nullptr today: `ReplayTick`
        // carries a last price and a quantity and no depth at all, and the
        // ladder says exactly that rather than drawing an empty book — which
        // would be indistinguishable from an instrument with nothing resting.
        auto* split = new QSplitter(Qt::Horizontal, page);
        split->addWidget(view_);
        ladder_ = new DepthLadder;
        split->addWidget(ladder_);
        split->setStretchFactor(0, 3);
        split->setStretchFactor(1, 1);
        v->addWidget(split, 1);
        ladder_->show_book(nullptr);

        pages_->addWidget(page);
    }

    void build_chart() {
        chart_ = new ChartWidget;

        // WHAT THE CHART IS LOOKING AT. The synthetic replay and the real
        // series on disk are DIFFERENT KINDS OF THING -- one is a tape being
        // bucketed live, the other is bars that were already aggregated by
        // whoever produced the file -- so they are separate entries rather
        // than one list with a hidden mode.
        // P32-05. FIVE ENTRIES FOR A TREE THAT HOLDS TWENTY SERIES.
        //
        // BANKNIFTY arrived at P25 and India VIX got its full intraday set at
        // P30, and this list still offered NIFTY at three intervals plus one
        // VIX daily. The Data Flow page's inventory listed everything on disk
        // while the chart could draw a quarter of it.
        //
        // BUILT FROM THE SAME PARTITION TABLE THE INVENTORY WALKS, so the two
        // cannot drift: a series that appears in one appears in the other, and
        // an entry here for a directory that does not exist is impossible
        // rather than merely unlikely.
        source_ = new QComboBox;
        rebuild_sources();
        connect(source_, &QComboBox::currentIndexChanged, this,
                [this](int) { rebuild_chart(); });

        instrument_ = new QComboBox;
        connect(instrument_, &QComboBox::currentIndexChanged, this,
                [this](int) { rebuild_chart(); });

        bucket_ = new QComboBox;
        bucket_->addItem(QStringLiteral("1 second"),  1'000'000'000LL);
        bucket_->addItem(QStringLiteral("5 seconds"), 5'000'000'000LL);
        bucket_->addItem(QStringLiteral("15 seconds"), 15'000'000'000LL);
        bucket_->addItem(QStringLiteral("1 minute"),  60'000'000'000LL);
        bucket_->setCurrentIndex(3);   // 1 minute
        connect(bucket_, &QComboBox::currentIndexChanged, this,
                [this](int) { rebuild_chart(); });

        auto* controls = new QHBoxLayout;
        controls->addWidget(new QLabel(QStringLiteral("Source")));
        controls->addWidget(source_);
        controls->addSpacing(16);
        controls->addWidget(new QLabel(QStringLiteral("Instrument")));
        controls->addWidget(instrument_);
        controls->addSpacing(16);
        controls->addWidget(new QLabel(QStringLiteral("Bucket")));
        controls->addWidget(bucket_);
        controls->addStretch();

        // P32-05. ZOOM, AS BUTTONS AS WELL AS A WHEEL.
        //
        // The wheel and the drag are discoverable only by trying them. A
        // chart of 8,755 daily candles in 1,500 pixels is five candles a
        // pixel, so every wick, body and colour on it is a lie -- and a
        // reader who does not know the wheel does anything has no way to see
        // an individual bar at all.
        auto* zoom_out = new QPushButton(QStringLiteral("\u2212"));
        auto* zoom_in = new QPushButton(QStringLiteral("+"));
        auto* zoom_all = new QPushButton(QStringLiteral("Fit"));
        for (QPushButton* b : {zoom_out, zoom_in}) {
            b->setFixedWidth(34);
            b->setStyleSheet(QStringLiteral("font-size:15px;font-weight:600;padding:4px;"));
        }
        zoom_out->setToolTip(QStringLiteral("Zoom out  (wheel down)"));
        zoom_in->setToolTip(QStringLiteral("Zoom in  (wheel up)"));
        zoom_all->setToolTip(QStringLiteral("Show the whole series"));
        controls->addWidget(zoom_out);
        controls->addWidget(zoom_in);
        controls->addWidget(zoom_all);
        connect(zoom_in, &QPushButton::clicked, this,
                [this] { chart_->zoom_in(); });
        connect(zoom_out, &QPushButton::clicked, this,
                [this] { chart_->zoom_out(); });
        connect(zoom_all, &QPushButton::clicked, this,
                [this] { chart_->zoom_reset(); });

        auto* page = new QWidget;
        auto* v = new QVBoxLayout(page);
        v->addLayout(controls);
        v->addWidget(chart_, 1);
        pages_->addWidget(page);
    }

    /// Rebuild from the ticks DELIVERED SO FAR -- never the whole array.
    ///
    /// `applied_` is the count the replayer has handed over. Passing
    /// `count_` here instead would let the chart draw the afternoon while the
    /// scrubber sits at 10:15, which is precisely the look-ahead P11-13
    /// measured. The bound is the argument, not a filter applied afterwards.
    /// A bar width in words. Used when the file's native span is what is
    /// actually drawn, so the header names it rather than repeating whatever
    /// the bucket box happens to say.
    [[nodiscard]] static QString describe_span(std::int64_t ns) {
        const std::int64_t s = ns / 1'000'000'000LL;
        if (s % 86400 == 0) {
            return QStringLiteral("%1 day").arg(s / 86400)
                 + (s / 86400 == 1 ? QString() : QStringLiteral("s"));
        }
        if (s % 3600 == 0) {
            return QStringLiteral("%1 hour").arg(s / 3600)
                 + (s / 3600 == 1 ? QString() : QStringLiteral("s"));
        }
        if (s % 60 == 0) {
            return QStringLiteral("%1 minute").arg(s / 60)
                 + (s / 60 == 1 ? QString() : QStringLiteral("s"));
        }
        return QStringLiteral("%1 s").arg(s);
    }

    void rebuild_chart() {
        if (chart_ == nullptr || source_ == nullptr) {
            return;
        }
        const QString spec = source_->currentData().toString();
        if (spec.isEmpty()) {
            rebuild_from_replay();
        } else {
            rebuild_from_disk(spec);
        }
    }

    void rebuild_from_replay() {
        if (instrument_ == nullptr || applied_ == 0) {
            return;
        }
        instrument_->setEnabled(true);
        const auto token = instrument_->currentData().toUInt();
        const auto bucket = bucket_->currentData().toLongLong();
        auto built = build_candles(ticks_, applied_, token, bucket,
                                   last_ts_ns_);
        const auto k = check_conservation(ticks_, applied_, token, built);
        chart_->set_note(QString());   // the reconciliation shows instead
        chart_->set_title(QStringLiteral("%1 - %2  (synthetic replay)")
                              .arg(instrument_->currentText(),
                                   bucket_->currentText()));
        chart_->set_candles(std::move(built), k);
    }

    /// Load a real series off disk.
    ///
    /// Bars load DIRECTLY into candles. They are NOT pushed through the tick
    /// pipeline: a bar's close is not a tick, and re-bucketing closes throws
    /// away the high and the low -- measured at 37.8% of the range on the real
    /// 2026-08-27 session.
    void rebuild_from_disk(const QString& spec) {
        instrument_->setEnabled(false);   // the path names the instrument
        const QStringList parts = spec.split(QLatin1Char('|'));
        if (parts.size() != 2) {
            return;
        }
        const QString rel = parts[0];
        const std::int64_t native_span =
            parts[1].toLongLong() * 1'000'000'000LL;

        const QString dir = QStringLiteral("%1/%2")
                                .arg(QStringLiteral(ALTAIR_DATASET_DIR), rel);

        LoadResult r = load_bars_dir(dir, native_span,
                                     DailyStamp::SessionClose,
                                     /*zero_volume_is_absent=*/true);
        if (!r.ok()) {
            chart_->set_note(r.error);
            chart_->set_candles({}, Conservation{});
            chart_->set_title(rel);
            return;
        }

        // Aggregate UP if the chosen bucket is coarser than the file's native
        // one. Never DOWN: a coarser file cannot be split into finer bars, and
        // interpolating one would invent prices that never traded.
        // Aggregate UP only. A request for a bucket FINER than the file's
        // native one is not an error -- it is a request the data cannot
        // satisfy -- so the native bars are drawn and the title says which
        // bucket is actually on screen. Silently labelling daily bars
        // "1 minute" is how a chart stops meaning what its header says.
        const std::int64_t want = bucket_->currentData().toLongLong();
        const bool aggregated = want > native_span;
        std::vector<Candle> bars =
            aggregated ? aggregate_bars(r.bars, want) : r.bars;
        const QString drawn_bucket =
            aggregated ? bucket_->currentText() : describe_span(native_span);

        const double rounded_pct =
            r.bars.empty() ? 0.0
                           : 100.0 * static_cast<double>(r.rounded_fields)
                                 / static_cast<double>(r.bars.size() * 4);
        chart_->set_note(
            QStringLiteral("%1 bars - %2 price fields rounded to the paisa"
                           " (%3%) - %4 zero volume, %5 no volume field%6")
                .arg(r.bars.size())
                .arg(r.rounded_fields)
                .arg(rounded_pct, 0, 'f', 1)
                .arg(r.zero_volume_rows)
                .arg(r.absent_volume_rows)
                // A skipped row is DATA LOSS and says so in the header rather
                // than only in a struct field nobody reads.
                .arg(r.skipped_rows > 0
                         ? QStringLiteral(" - %1 ROWS SKIPPED")
                               .arg(r.skipped_rows)
                         : QString()));
        chart_->set_title(
            QStringLiteral("%1 - %2%3")
                .arg(rel, drawn_bucket,
                     aggregated ? QStringLiteral(" (aggregated)")
                                : QStringLiteral(" (file's native bars)")));
        chart_->set_candles(std::move(bars), Conservation{});
    }

    /// Rebuild the chart's source list from what is ON DISK.
    ///
    /// P34-01. It was built once, in the constructor. altair_dataset_update can
    /// create a partition that did not exist when the window opened -- and
    /// the list only offers directories it can see, deliberately, because an
    /// entry that selects to an empty chart reads as a broken chart rather
    /// than as absent data. So a series that arrives mid-session was
    /// invisible until a restart.
    ///
    /// The selection is preserved across the rebuild by its DATA, not its
    /// index: the whole point is that entries may have been inserted, so an
    /// index means something different afterwards.
    void rebuild_sources() {
        const QString keep = source_->currentData().toString();
        source_->clear();
        source_->addItem(QStringLiteral("Synthetic replay"), QString());
        {
            struct Iv { const char* dir; const char* label; long long secs; };
            const Iv ivs[] = {{"1m", "1-minute", 60},
                              {"5m", "5-minute", 300},
                              {"15m", "15-minute", 900},
                              {"60m", "60-minute", 3600},
                              {"1d", "daily", 86400}};
            std::size_t nsym = 0;
            const QuantSymbol* syms = quant_symbols(nsym);
            for (std::size_t i = 0; i < nsym; ++i) {
                for (const Iv& iv : ivs) {
                    const QString rel = QStringLiteral("spot/%1/%2")
                                            .arg(QLatin1String(syms[i].dir),
                                                 QLatin1String(iv.dir));
                    // ONLY WHAT IS ACTUALLY THERE. An entry that selects to an
                    // empty chart is worse than a shorter list: it reads as a
                    // broken chart rather than as absent data.
                    if (!QDir(QStringLiteral(ALTAIR_DATASET_DIR "/") + rel)
                             .exists()) {
                        continue;
                    }
                    source_->addItem(
                        QStringLiteral("%1 %2")
                            .arg(QLatin1String(syms[i].label),
                                 QLatin1String(iv.label)),
                        QStringLiteral("%1|%2").arg(rel).arg(iv.secs));
                }
            }
            // The near future, which is neither spot nor selectable above.
            if (QDir(QStringLiteral(ALTAIR_DATASET_DIR "/fut/nifty/1d"))
                    .exists()) {
                source_->addItem(QStringLiteral("NIFTY future daily"),
                                 QStringLiteral("fut/nifty/1d|86400"));
            }
        }
        const int at = source_->findData(keep);
        if (at >= 0) { source_->setCurrentIndex(at); }
    }

    void build_pages() {
        // P32-01. The terminal: the watchlist, the ticket and the halt
        // control, composed rather than rewritten. See desktop/terminal.hpp
        // for why it is a composition and what the one wire between them is.
        terminal_ = new TerminalPage(role_, user_);
        pages_->addWidget(terminal_);
        models_panel_ = new ModelPanel(role_);
        models_panel_->on_open_page = [this](const QString& id) {
            const int page = nav_page_index(id);
            if (page >= 0 && page < pages_->count()) show_page(page);
        };
        pages_->addWidget(models_panel_);

        {
            auto* page = new QWidget;
            auto* v = new QVBoxLayout(page);
            v->addWidget(new QLabel(QStringLiteral(
                "<h3>Data flow — FYERS to the models and back to FYERS</h3>")));
#ifdef ALTAIR_SOURCE_DIR
            const QString flow_root = QStringLiteral(ALTAIR_SOURCE_DIR);
#else
            const QString flow_root = QDir::currentPath();
#endif
            v->addWidget(new LiveDataflowWidget(flow_root));
            auto* flow_notes = new QLabel(live_flow_notes_html());
            flow_notes->setWordWrap(true);
            flow_notes->setTextFormat(Qt::RichText);
            flow_notes->setContentsMargins(4, 4, 4, 4);
            v->addWidget(flow_notes);

            // P30-03. THE DIAGRAM SHOWS THE PIPE AND SAID NOTHING ABOUT WHAT
            // IS IN IT.
            //
            // A reader could see every stage light up and still not know
            // whether the tree holds a week of data or eleven years, or which
            // instruments. The inventory is COUNTED FROM DISK on each build
            // of this page rather than typed, because a hand-maintained list
            // of what has been ingested is the first thing to go stale --
            // NIFTY BANK arrived and this page would not have mentioned it.
            v->addWidget(new QLabel(QStringLiteral(
                "<h3>What is actually in dataset/</h3>")));
            auto* inv = new QLabel(page);
            inv->setStyleSheet(QStringLiteral(
                "font-family:'Cascadia Mono',Consolas,monospace;color:#C9CDD6;"
                "background:#08090B;border:1px solid #1E2128;border-radius:8px;padding:10px;"));
            inv->setText(dataset_inventory());
            v->addWidget(inv);
            v->addStretch();

            pages_->addWidget(page);
        }

        // Slot 5, the retired second-broker account route. It redirects to
        // Brokers (navigation_registry.hpp: nav_destination), so the slot
        // holds a placeholder only to keep every later page index stable.
        pages_->addWidget(new QWidget);
        pages_->addWidget(new CostPanel);
        pages_->addWidget(new AnalyticsPanel);

        // Pair Trading: the bank pairs paper model first (desktop/bank_pairs_panel.hpp),
        // then the BANKNIFTY/NIFTY pair with its trades and saved runs (desktop/trade_log_tabs.hpp).
        {
            auto* pair_tabs = with_trade_logs(new ChainPanel,
                {{}, {QStringLiteral("Pairs BANKNIFTY/NIFTY")}, {QStringLiteral("pairs")},
                 QStringLiteral("BANKNIFTY/NIFTY futures pair: paper round trips, and real fills when LIVE is on.")},
                QStringLiteral(ALTAIR_DATASET_DIR), source_root());
            pair_tabs->insertTab(0, new BankPairsPanel(source_root()), QStringLiteral("Bank pairs"));
            pair_tabs->setTabText(1, QStringLiteral("BANKNIFTY/NIFTY"));
            pair_tabs->setCurrentIndex(0);
            pages_->addWidget(pair_tabs);
        }

        // P25-02. Was a blocked_page. Still true that no filings are
        // ingested, and the page says so first — but leaving the arithmetic
        // unexercised because the INPUTS are typed was the wrong call: a DCF
        // is built from typed assumptions in any case, and the sensitivity
        // grid is the actual deliverable.
        auto* dcf_page = new ComputePage(
            QStringLiteral("VALUE — DCF — P11Q-05"),
            QStringLiteral("Value it, then show how little that means"),
            this);
        connect(dcf_page->button(), &QPushButton::clicked, this,
                [dcf_page] { dcf_page->set_text(dcf_report()); });
        pages_->addWidget(dcf_page);

        // P32-03. WAS A BLOCKED PAGE, AND HAD STOPPED BEING TRUE.
        //
        // Its text said the aggregator "has no members to combine until the
        // Models page above has something in it". That was right when it was
        // written and wrong from P16 onward: the gradient-boosted spot
        // forecast fits on real closes at several lag counts under two growth
        // strategies, and every one of those produces a net edge and a
        // standard error. They were simply never combined.
        //
        // A blocked page that is no longer blocked is worse than a wrong
        // number: it says the machinery is untested while the machinery sits
        // there, and it removes the one page that would show what P8-11 and
        // P8-12 exist to show.
        auto* agg_page = new ComputePage(
            QStringLiteral("AGGREGATOR — P8-11 / P8-12"),
            QStringLiteral("Combine six real members, and price the interval"),
            this);
        (void)agg_page->add_symbols();
        connect(agg_page->button(), &QPushButton::clicked, this,
                [agg_page] {
                    const QString sym = agg_page->symbol();
                    const QString root = QStringLiteral(ALTAIR_DATASET_DIR);
                    const QString sub = QStringLiteral("/spot/%1/1d/").arg(sym);
                    const QByteArray label = QStringLiteral("%1 daily")
                        .arg(quant_symbol_by_dir(sym).label).toUtf8();
                    agg_page->run_async(
                        QStringLiteral("family=ensemble; model=aggregator; symbol=%1; interval=1d")
                            .arg(sym),
                        [root, sub, label](const ModelJobContext& context) {
                            context.progress(10, QStringLiteral("Loading members"));
                            if (context.cancelled()) return QString{};
                            context.progress(35, QStringLiteral("Fitting member forecasts"));
                            return aggregator_report(root, sub, label.constData());
                        });
                });
        pages_->addWidget(agg_page);

        audit_panel_ = new AuditPanel;
        pages_->addWidget(audit_panel_);

        // ---- P19-01..06 ------------------------------------------------
        //
        // Six pages for Phases 13-18. Each one computes ON DEMAND, behind a
        // button, and each calls the same function its acceptance test calls.
        //
        // On demand because P11Q learned it the expensive way: a model fit run
        // at construction froze the window for seven seconds before anything
        // was drawn, and the freeze arrived late enough to read as a different
        // bug. And the SAME function because a number that exists in two
        // places has already contradicted itself twice in this UI.
        const QString ds = QStringLiteral(ALTAIR_DATASET_DIR);

        auto* exec_page = new ComputePage(
            QStringLiteral("EXECUTION — P13"),
            QStringLiteral("Show schedules and the Almgren-Chriss limits"),
            this);
        connect(exec_page->button(), &QPushButton::clicked, this,
                [exec_page] { exec_page->set_text(execution_report()); });
        pages_->addWidget(exec_page);

        auto* vol_page = new ComputePage(
            QStringLiteral("VOLATILITY — P14"),
            QStringLiteral("Fit GARCH and race it against EWMA "
                           "(a few seconds)"),
            this);
        connect(vol_page->button(), &QPushButton::clicked, this,
                [vol_page, ds] {
                    const QString sym = vol_page->symbol();
                    vol_page->run_async(
                        QStringLiteral("family=volatility; model=garch-vs-ewma; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(20, QStringLiteral("Loading returns"));
                            return volatility_report(ds, sym);
                        });
                });
        (void)vol_page->add_symbols();
        // 13: Vol Forecasts, the GARCH-vs-EWMA race. The live surface (49) and
        // OI live (48) were tabs here; they are screens of their own now.
        pages_->addWidget(vol_page);

        auto* var_page = new ComputePage(
            QStringLiteral("RISK — P15"),
            QStringLiteral("Compute VaR and Expected SlippageShortfall three ways"),
            this);
        connect(var_page->button(), &QPushButton::clicked, this,
                [var_page, ds] {
                    const QString sym = var_page->symbol();
                    var_page->run_async(
                        QStringLiteral("family=risk; model=var-es; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(25, QStringLiteral("Computing loss distribution"));
                            return risk_report(ds, sym);
                        });
                });
        (void)var_page->add_symbols();
        pages_->addWidget(var_page);

        auto* port_page = new ComputePage(
            QStringLiteral("PORTFOLIO — P15"),
            QStringLiteral("Run the optimisers against the 1/N control"),
            this);
        connect(port_page->button(), &QPushButton::clicked, this,
                [port_page] {
                    port_page->run_async(
                        QStringLiteral("family=risk; model=portfolio-optimisers; fixture=typed-demo"),
                        [](const ModelJobContext& context) {
                            context.progress(30, QStringLiteral("Solving constrained weights"));
                            return portfolio_report();
                        });
                });
        pages_->addWidget(port_page);

        auto* ml_page = new ComputePage(
            QStringLiteral("ML — P16"),
            QStringLiteral("Fit gradient-boosted trees "
                           "(a few seconds)"),
            this);
        connect(ml_page->button(), &QPushButton::clicked, this,
                [ml_page] {
                    ml_page->run_async(
                        QStringLiteral("family=machine-learning; model=gbdt; fixture=typed-demo"),
                        [](const ModelJobContext& context) {
                            context.progress(25, QStringLiteral("Boosting trees"));
                            return ml_report();
                        });
                });
        pages_->addWidget(ml_page);

        auto* reg_page = new ComputePage(
            QStringLiteral("REGIMES — P14-06 / P18"),
            QStringLiteral("Fit the HMM, against its noise baseline "
                           "(a few seconds)"),
            this);
        connect(reg_page->button(), &QPushButton::clicked, this,
                [reg_page, ds] {
                    const QString sym = reg_page->symbol();
                    reg_page->run_async(
                        QStringLiteral("family=regime; model=hmm-kmeans; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(20, QStringLiteral("Fitting regime models"));
                            return regime_report(ds, sym);
                        });
                });
        (void)reg_page->add_symbols();
        pages_->addWidget(reg_page);

        // P19-07. ONE horizon per press, not all four. The 5-minute fit is
        // 214,000 rows across five folds and two growth strategies, which is
        // tens of seconds -- a page that ran every horizon on open would
        // freeze the window exactly the way P11Q's startup fit did, and the
        // freeze would arrive late enough to read as a different bug.
        // Fit off the UI thread. The retained terminal PriceClient provides
        // read-only trade updates; each admitted trade runs cached inference.
        // The repository root, not dataset/: the page trains on FYERS candles
        // (data/store/fyers/) and the recorder's depth (data/store/depth_bars/).
        pages_->addWidget(new StreamForecastPage(
            terminal_->stream(), QStringLiteral(ALTAIR_SOURCE_DIR), this));


        // P21-03. Momentum and mean reversion. The button label says what
        // will be computed rather than "Run", because the order of this page
        // IS the argument: the cost hurdle is shown before any return.
        auto* strat_page = new ComputePage(
            QStringLiteral("STRATEGIES — P21-01/02"),
            QStringLiteral("Cost hurdle, noise control, then real NIFTY"),
            this);
        connect(strat_page->button(), &QPushButton::clicked, this,
                [strat_page, ds] {
                    const QString sym = strat_page->symbol();
                    strat_page->run_async(
                        QStringLiteral("family=statistical-alpha; model=momentum-mean-reversion; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(10, QStringLiteral("Running noise controls"));
                            return strategies_report(ds, sym);
                        });
                });
        (void)strat_page->add_symbols();
        pages_->addWidget(with_trade_logs(strat_page,
            {{Study::Momentum, Study::MeanReversion}, engine_strategy_names(),
             {QStringLiteral("study/momentum"), QStringLiteral("study/mean_reversion"), QStringLiteral("altair_trader"),
              QStringLiteral("band_option"), QStringLiteral("vol_premium"), QStringLiteral("resid_reversion"),
              QStringLiteral("threshold")}, {}},
            ds, source_root()));

        // P22-03. Reads 140 monthly files to rebuild 2,873 sessions, so it
        // stays behind a button like every other page here.
        auto* on_page = new ComputePage(
            QStringLiteral("OVERNIGHT GAP — P22-01/02"),
            QStringLiteral("Decompose the day, then price the gap"),
            this);
        connect(on_page->button(), &QPushButton::clicked, this,
                [on_page, ds] {
                    const QString sym = on_page->symbol();
                    on_page->run_async(
                        QStringLiteral("family=statistical-alpha; model=overnight-gap; symbol=%1; interval=5m")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(15, QStringLiteral("Rebuilding sessions"));
                            return overnight_report(ds, sym);
                        });
                });
        (void)on_page->add_symbols();
        pages_->addWidget(with_trade_logs(on_page, {{Study::Overnight}, {}, {QStringLiteral("overnight")}, {}}, ds,
                                          source_root()));

        // P23-01. Cheap enough to run on press without a warning.
        auto* opt_page = new ComputePage(
            QStringLiteral("OPTIONS — P23-01"),
            QStringLiteral("Round-trip the pricer, fit a surface, "
                           "find the arbitrage"),
            this);
        connect(opt_page->button(), &QPushButton::clicked, this,
                [opt_page] { opt_page->set_text(options_report()); });
        pages_->addWidget(opt_page);

        auto* basis_page = new ComputePage(
            QStringLiteral("BASIS — P23-03"),
            QStringLiteral("Futures against spot, 11 years"),
            this);
        connect(basis_page->button(), &QPushButton::clicked, this,
                [basis_page, ds] {
                    basis_page->run_async(
                        QStringLiteral("family=statistical-alpha; model=cash-futures-basis; dataset=nifty"),
                        [ds](const ModelJobContext& context) {
                            context.progress(20, QStringLiteral("Aligning cash and futures"));
                            return basis_report(ds);
                        });
                });
        // Basis measures; it has no trading rule yet, so only saved runs.
        pages_->addWidget(with_trade_logs(basis_page, {{}, {}, {QStringLiteral("basis")}, {}}, ds, source_root()));

        auto* flag_page = new ComputePage(
            QStringLiteral("FLAGGING — P23-06"),
            QStringLiteral("Has the distribution moved? PSI, KS, "
                           "Page-Hinkley, ADWIN"),
            this);
        connect(flag_page->button(), &QPushButton::clicked, this,
                [flag_page, ds] {
                    const QString sym = flag_page->symbol();
                    flag_page->run_async(
                        QStringLiteral("family=model-governance; model=drift-detectors; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(20, QStringLiteral("Comparing distributions"));
                            return flagging_report(ds, sym);
                        });
                });
        (void)flag_page->add_symbols();
        pages_->addWidget(flag_page);

        auto* micro_page = new ComputePage(
            QStringLiteral("MICROSTRUCTURE — P23-07"),
            QStringLiteral("Imbalance, microprice, VPIN, Kyle's lambda"),
            this);
        connect(micro_page->button(), &QPushButton::clicked, this,
                [micro_page] {
                    micro_page->set_text(microstructure_report());
                });
        pages_->addWidget(micro_page);

        auto* size_page = new ComputePage(
            QStringLiteral("SIZING AND LIMITS — P24-01"),
            QStringLiteral("Size on the lower bound, and what caps it"),
            this);
        connect(size_page->button(), &QPushButton::clicked, this,
                [size_page] { size_page->set_text(sizing_report()); });
        pages_->addWidget(size_page);

        auto* coint_page = new ComputePage(
            QStringLiteral("COINTEGRATION — P24-02"),
            QStringLiteral("Spot against futures, and against noise"),
            this);
        connect(coint_page->button(), &QPushButton::clicked, this,
                [coint_page, ds] {
                    const QString sym = coint_page->symbol();
                    coint_page->run_async(
                        QStringLiteral("family=statistical-alpha; model=cointegration; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(20, QStringLiteral("Estimating hedge ratio"));
                            return cointegration_report(ds, sym);
                        });
                });
        (void)coint_page->add_symbols();
        pages_->addWidget(coint_page);

        auto* mem_page = new ComputePage(
            QStringLiteral("MEMORY — P24-03"),
            QStringLiteral("Hurst and EWMA, with their error bars"),
            this);
        connect(mem_page->button(), &QPushButton::clicked, this,
                [mem_page, ds] {
                    const QString sym = mem_page->symbol();
                    mem_page->run_async(
                        QStringLiteral("family=time-series; model=hurst-ewma; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(20, QStringLiteral("Estimating memory"));
                            return memory_report(ds, sym);
                        });
                });
        (void)mem_page->add_symbols();
        pages_->addWidget(mem_page);

        // The callback repaints the pill the instant a session is written,
        // rather than leaving it stale until the next five-second poll. A
        // person who just linked and sees a stale pill concludes it failed and
        // retries with a token that is now spent.
        // P34-01. The callback now does two things: repaint the pill, and
        // rebuild the chart's source list. The updater may have created a
        // partition that did not exist when this window opened -- the list is
        // built from what is ON DISK, so a series that arrives mid-session is
        // invisible until it is rebuilt.
        // Slot 28, the retired second-broker login route: redirected to
        // Brokers like slot 5.
        pages_->addWidget(new QWidget);

        auto* neural_page = new ComputePage(
            QStringLiteral("NEURAL TIER — P8-16"),
            QStringLiteral("Run the walk-forward (about 6 s)"),
            this);
        connect(neural_page->button(), &QPushButton::clicked, this,
                [neural_page] {
                    neural_page->run_async(
                        QStringLiteral("family=machine-learning; model=neural-tier; interval=5m; folds=5"),
                        [](const ModelJobContext& context) {
                            context.progress(5, QStringLiteral("Starting neural evaluation process"));
                            return neural_report();
                        });
                });
        pages_->addWidget(neural_page);

        auto* feat_page = new ComputePage(
            QStringLiteral("FEATURES AND KINEMATICS — P26-04"),
            QStringLiteral("Seal a registry, then measure a velocity"),
            this);
        connect(feat_page->button(), &QPushButton::clicked, this,
                [feat_page, ds] {
                    const QString sym = feat_page->symbol();
                    feat_page->run_async(
                        QStringLiteral("family=features; model=registry-kinematics; symbol=%1; interval=1d")
                            .arg(sym),
                        [ds, sym](const ModelJobContext& context) {
                            context.progress(25, QStringLiteral("Building feature measurements"));
                            return features_report(ds, sym);
                        });
                });
        (void)feat_page->add_symbols();
        pages_->addWidget(feat_page);

        auto* arb_page = new QTabWidget(this);
        auto* live_arb = new ArbitrageWorkspace(arb_page);
        live_arb->open_broker_diagnostics = [this] { show_page(34); };
        arb_page->addTab(live_arb, QStringLiteral("Live opportunities"));
        auto* parity_page = new ComputePage(
            QStringLiteral("PARITY AND CALENDAR — P5-06 / P5-07"),
            QStringLiteral("Butterfly, parity, box, and the two alignments"),
            arb_page);
        connect(parity_page->button(), &QPushButton::clicked, parity_page,
                [parity_page] { parity_page->set_text(arbitrage_scans_report()); });
        arb_page->addTab(parity_page, QStringLiteral("Parity & calendar"));
        {
            // Each strategy's round trips, demo and real, before and after expenses.
#ifdef ALTAIR_SOURCE_DIR
            const QString root = QStringLiteral(ALTAIR_SOURCE_DIR);
#else
            const QString root = QDir::currentPath();
#endif
            const auto record_tab = [&](const QString& model, const QString& name, const QString& text) {
                auto* w = new QWidget(arb_page);
                w->setObjectName(QStringLiteral("arbRecord_") + name);
                auto* v = new QVBoxLayout(w);
                auto* head = new QLabel(text, w);
                head->setWordWrap(true);
                head->setTextFormat(Qt::RichText);
                v->addWidget(head);
                v->addWidget(new StrategyRecordPanel(model, root, w), 1);
                arb_page->addTab(w, name);
            };
            record_tab(QStringLiteral("Cross-exchange arbitrage"), QStringLiteral("NSE \u2194 BSE record"),
                       QStringLiteral("<b>NSE \u2194 BSE arbitrage.</b> Demo trades always; real orders only while LIVE is on "
                                      "<b>and</b> Auto: Arbitrage is ticked in the LIVE switch, within its caps. Both legs go "
                                      "as IOC limits at the touch; a leg that does not fill has the other flattened at once "
                                      "(a legging loss). Every round trip, gross and net of expenses."));
            record_tab(QStringLiteral("Option arbitrage"), QStringLiteral("Option arbitrage record"),
                       QStringLiteral("<b>Option arbitrage.</b> Put-call parity (conversion / reversal against the future) and "
                                      "box spreads, entered when the lock beats every leg's expenses and spreads in and out; "
                                      "the order book's imbalance orders the legs and stops a lock the book says is about to "
                                      "vanish. Paper only: every lock buys an option, and ALTAIR never buys options."));
        }
        pages_->addWidget(arb_page);

        // P36-01. THE MODEL ATLAS.
        //
        // It takes a callback that opens a nav page, so a row can be
        // double-clicked to run the thing it describes. The panel does not
        // know this window exists -- same contract as FyersLinkPanel.
        auto* atlas = new AtlasPanel([this](const QString& id) { (void)open_model(id); });
        pages_->addWidget(atlas);
        nav_->open_atlas_model = [this](const QString& model) { (void)open_model(model); };

        // FYERS login: the pill repaints the instant a session is written.
        pages_->addWidget(new FyersLinkPanel(role_, [this] {
            refresh_broker_pill();
            if (broker_page_ != nullptr) broker_page_->refresh();
        }));

        // One operator-facing broker page. The older account, link and FYERS
        // Primary routes stay stable for scripts and saved workspaces and
        // redirect here.
        broker_page_ = new BrokerPage(role_, [this] {
            refresh_broker_pill();
            if (broker_page_ != nullptr) broker_page_->refresh();
        });
        pages_->addWidget(broker_page_);

        // Slot 35, the retired Demo Trading page (Smit, 2026-11-12). It
        // redirects to Backtests (navigation_registry.hpp: nav_destination);
        // the placeholder keeps every later page index stable.
        pages_->addWidget(new QWidget);

        // Threshold strategies: the OHL rule's live record, and the owner's
        // threshold_strategy/ demos and TradingView results (paper only).
        {
#ifdef ALTAIR_SOURCE_DIR
            const QString root = QStringLiteral(ALTAIR_SOURCE_DIR);
#else
            const QString root = QDir::currentPath();
#endif
            pages_->addWidget(new ThresholdPage(root));
        }
        pages_->addWidget(new AboutPage);
        {
#ifdef ALTAIR_SOURCE_DIR
            auto* start = new StartPage(QStringLiteral(ALTAIR_SOURCE_DIR));
#else
            auto* start = new StartPage(QDir::currentPath());
#endif
            start->open_page = [this](int page) { show_page(page); };
            pages_->addWidget(start);
        }
        // Every backtest's trades in one place (desktop/backtests_page.hpp).
#ifdef ALTAIR_SOURCE_DIR
        pages_->addWidget(new BacktestsPage(QStringLiteral(ALTAIR_SOURCE_DIR)));
#else
        pages_->addWidget(new BacktestsPage(QDir::currentPath()));
#endif
        // 40, 41: the day's findings, and all the work done (desktop/daily_findings_page.hpp,
        // desktop/work_log_page.hpp).
        pages_->addWidget(new DailyFindingsPage(source_root()));
        pages_->addWidget(new WorkLogPage(source_root()));
        // 42: order-book imbalance, as Smit's formulas define it, for any instrument
        // the feed streams, off the Terminal's own stream (desktop/obi_page.hpp).
        pages_->addWidget(new OrderBookImbalancePage(terminal_->stream(), source_root()));
        // 43: the Linux server: scheduled jobs, latency tuning, Install or update (desktop/server_page.hpp).
        pages_->addWidget(new ServerPage(source_root()));
        // 44: who does what -- every job and model, what it reads and writes (desktop/pipeline_page.hpp).
        pages_->addWidget(new PipelinePage(source_root()));
        // 45: Option Chain. show_page() turns it into the Terminal's live
        // chain; the placeholder keeps the page count equal to the names.
        pages_->addWidget(new QWidget);
        // 46: Simulator -- a recorded session on the bus, and the batch scorer (desktop/simulator_page.hpp).
        pages_->addWidget(new SimulatorPage(source_root()));
        // 47: Live Models -- the Terminal's models panel, moved to a page of
        // its own (one panel per model). The Terminal still runs it, on its stream.
        {
            auto* live_models = new QWidget;
            live_models->setObjectName(QStringLiteral("liveModelsPage"));
            auto* lv = new QVBoxLayout(live_models);
            lv->setContentsMargins(0, 0, 0, 0);
            lv->addWidget(terminal_->live_models());
            terminal_->live_models()->show();
            terminal_->open_models = [this] { show_page(47); };
            pages_->addWidget(live_models);
        }
        // 48: OI Live -- OI, who is winning, today's option ideas (desktop/oi_live_panel.hpp).
        {
            auto* oi_live = new OiLivePanel(source_root());
            oi_live->set_stream(terminal_ != nullptr ? terminal_->stream() : nullptr);   // tick by tick between passes
            pages_->addWidget(oi_live);
        }
        // 49: Vol Surface -- the live surface and the IV/RV strangle sellers (desktop/vol_surface_panel.hpp),
        // a tab of Option Chain.
        pages_->addWidget(new VolSurfacePanel(source_root()));

        // NAV ROWS AND PAGES MUST BE THE SAME NUMBER, and this is checked
        // rather than trusted.
        //
        // Row N opens page N. If a name is added without a widget -- or a
        // widget without a name -- every page after the gap shifts by one and
        // the window opens the wrong panel with no error anywhere. `--page
        // models` opening the Live Grid was that failure once already, from a
        // different cause, and it cost an afternoon because nothing looked
        // broken.
        //
        // A hard failure at startup rather than a log line: a UI whose nav is
        // off by one is not a UI to trade from, and it should not be possible
        // to run it.
        if (pages_->count() != nav_page_names().size()) {
            QMessageBox::critical(
                nullptr, QStringLiteral("Altair — nav mismatch"),
                QStringLiteral(
                    "%1 nav entries but %2 pages.\n\n"
                    "Row N opens page N, so every page after the gap is "
                    "showing the wrong panel. Fix nav_page_names() or the "
                    "page construction below it.")
                    .arg(nav_page_names().size()).arg(pages_->count()));
            std::abort();
        }

        // P36-01. AND EVERY ATLAS ROW MUST POINT AT A REAL PAGE.
        //
        // The atlas carries a nav index per model so a row can be
        // double-clicked to run the thing it describes. cmake/AtlasAudit.cmake
        // checks the FILE paths but cannot know how many nav pages exist, and
        // this is the one place that holds both facts.
        //
        // A stale index is worse than a missing one: -1 politely does nothing,
        // while an index left behind by a nav change opens the WRONG page and
        // looks like it worked. Same failure the check above exists for.
        for (const auto& r : kAtlasRows) {
            if (r.page < -1 || r.page >= nav_page_names().size()) {
                QMessageBox::critical(
                    nullptr, QStringLiteral("Altair — atlas page out of range"),
                    QStringLiteral(
                        "Model Atlas row \"%1\" names page %2, but there are "
                        "%3 pages.\n\nFix the `page` field in "
                        "desktop/atlas_data.hpp.")
                        .arg(QString::fromUtf8(r.model))
                        .arg(r.page)
                        .arg(nav_page_names().size()));
                std::abort();
            }
        }
    }

    void build_status() {
        pill_ = new QLabel;
        pill_->setObjectName(QStringLiteral("liveFeedPill"));
        pill_->setTextFormat(Qt::RichText);
        set_role(pill_, QStringLiteral("chip"));
        // Wide enough for its longest state, so the chips beside it never
        // shift left and right as the seconds count changes.
        pill_->setMinimumWidth(pill_->fontMetrics().horizontalAdvance(QStringLiteral("● REPLAY · last 99.9 s · STALE")) + 24);
        pill_->setAlignment(Qt::AlignCenter);
        broker_status_ = new QLabel;
        broker_status_->setObjectName(QStringLiteral("brokerStatus"));
        broker_status_->setTextFormat(Qt::RichText);
        set_role(broker_status_, QStringLiteral("chip"));
        broker_status_->setCursor(Qt::PointingHandCursor);
        // One quiet line for both brokers; a click opens the Brokers page,
        // where logging in happens.
        connect(broker_status_, &QLabel::linkActivated, this, [this] {
            show_page(QStringLiteral("accounts.brokers"));
        });
        // Today's token, the recorder and the models engine: the three things
        // that decide whether anything is happening (desktop/pipeline_page.hpp).
        // Each is a link: token -> Brokers, recorder -> Server, models -> Who Does What.
        const auto pill_link = [this](QLabel*& label, const char* name, const QString& page) {
            label = new QLabel;
            label->setObjectName(QString::fromLatin1(name));
            label->setTextFormat(Qt::RichText);
            set_role(label, QStringLiteral("chip"));
            label->setCursor(Qt::PointingHandCursor);
            connect(label, &QLabel::linkActivated, this, [this, page] { show_page(page); });
        };
        pill_link(token_status_, "tokenStatus", QStringLiteral("accounts.brokers"));
        pill_link(recorder_status_, "recorderStatus", QStringLiteral("system.server"));
        pill_link(engine_status_, "engineStatus", QStringLiteral("data.pipeline"));
        recorder_probe_ = new QProcess(this);
        connect(recorder_probe_, &QProcess::finished, this, [this](int, QProcess::ExitStatus) {
            recorder_state_ = QString::fromLatin1(recorder_probe_->readAllStandardOutput()).trimmed();
            refresh_pipeline_pills();
        });
        connect(recorder_probe_, &QProcess::errorOccurred, this, [this](QProcess::ProcessError e) {
            if (e == QProcess::FailedToStart) { recorder_state_.clear(); refresh_pipeline_pills(); }
        });
        who_ = new QLabel;
        phase_ = new QLabel;
        engine_clock_ = new QLabel;
        wall_clock_ = new QLabel;

        // Data first ("is anything arriving"), broker sessions second ("can we
        // talk to the broker"): independent questions, so two separate items.
        statusBar()->addWidget(pill_);
        statusBar()->addWidget(broker_status_);
        statusBar()->addWidget(token_status_);
        statusBar()->addWidget(recorder_status_);
        statusBar()->addWidget(engine_status_);
        halt_badge_ = new QLabel;
        halt_badge_->setObjectName(QStringLiteral("haltBadge"));
        set_role(halt_badge_, QStringLiteral("pill-halt"));
        halt_badge_->setText(QStringLiteral("■ HALTED · F11+F12 to resume"));
        halt_badge_->hide();
        statusBar()->addPermanentWidget(halt_badge_);
        // PAPER / LIVE / HALTED, on every page, and the kill switch with it.
        mode_btn_ = new QPushButton(QStringLiteral("PAPER"));
        mode_btn_->setObjectName(QStringLiteral("tradingModeSwitch"));
        mode_btn_->setCursor(Qt::PointingHandCursor);
        // One width for PAPER, LIVE and HALTED: the status bar never jumps.
        // Measured in the bold face the stylesheet draws it in, plus its padding.
        {
            QFont bold = mode_btn_->font();
            bold.setWeight(QFont::Bold);
            mode_btn_->setMinimumWidth(QFontMetrics(bold).horizontalAdvance(QStringLiteral("\u25A0 HALTED \u00B7 Resume\u2026")) + 44);
        }
        connect(mode_btn_, &QPushButton::clicked, this, [this] { mode_clicked(); });
        layout_btn_ = new QToolButton;
        layout_btn_->setObjectName(QStringLiteral("layoutMenu"));
        layout_btn_->setText(QStringLiteral("Layout"));
        layout_btn_->setIcon(line_icon(QStringLiteral("layout"), 18));
        layout_btn_->setIconSize(QSize(18, 18));
        layout_btn_->setToolButtonStyle(Qt::ToolButtonIconOnly);
        layout_btn_->setToolTip(QStringLiteral("Morning, Trading, Review, or one you saved"));
        layout_btn_->setPopupMode(QToolButton::InstantPopup);
        auto* layouts = new QMenu(layout_btn_);
        connect(layouts, &QMenu::aboutToShow, this, [this, layouts] { fill_layout_menu(layouts); });
        layout_btn_->setMenu(layouts);
        header_actions_->addWidget(layout_btn_);
        auto* help = new QToolButton;
        help->setObjectName(QStringLiteral("pageHelp"));
        help->setText(QStringLiteral("Help"));
        help->setIcon(line_icon(QStringLiteral("help"), 18));
        help->setIconSize(QSize(18, 18));
        help->setToolButtonStyle(Qt::ToolButtonIconOnly);
        help->setToolTip(QStringLiteral("What this page is and how it works"));
        connect(help, &QToolButton::clicked, this, [this] { show_page_help(); });
        header_actions_->addWidget(help);
        auto* sep = new QFrame(header_);
        sep->setProperty("role", QStringLiteral("rule"));
        sep->setFixedHeight(22);
        header_actions_->addWidget(sep);
        header_actions_->addWidget(mode_btn_);
        statusBar()->addPermanentWidget(who_);
        statusBar()->addPermanentWidget(phase_);
        statusBar()->addPermanentWidget(engine_clock_);
        statusBar()->addPermanentWidget(wall_clock_);
    }

    void mark_filtered_headers() {
        // A filtered column says so in its header. Excel draws a funnel; this
        // appends one, which is the same signal and needs no custom painting.
        for (int c = 0; c < TickModel::ColumnCount; ++c) {
            const QString base =
                model_->headerData(c, Qt::Horizontal).toString();
            view_->horizontalHeader()->model()->setHeaderData(
                c, Qt::Horizontal,
                proxy_->has_filter(c) ? base + QStringLiteral("  ▼") : base);
        }
    }

    /// Re-read broker metadata and repaint the FYERS pill.
    ///
    /// `verified` is 0 here and stays 0 until something actually calls the
    /// API, so this build can reach `Unverified` and never `Authenticated`.
    /// That is correct rather than a limitation: nothing in this process has
    /// made a call, so nothing in this process has grounds to claim the token
    /// works.
    void refresh_broker_pill() {
        const QDateTime service_now = QDateTime::currentDateTimeUtc();
#ifdef ALTAIR_FYERS_ACCOUNT_FILE
        const auto fyers_service = probe_service_snapshot(
            QStringLiteral(ALTAIR_FYERS_ACCOUNT_FILE), broker_view::BrokerId::Fyers,
            service_now);
#else
        const auto fyers_service = probe_service_snapshot(
            QStringLiteral("data/fyers_account.json"), broker_view::BrokerId::Fyers,
            service_now);
#endif
        const FyersState fyers = probe_fyers();
        const QString fyers_text = fyers_service
            ? service_broker_label(*fyers_service) : fyers_label(fyers.link);
        const QColor fyers_dot = fyers_service
            ? broker_colour(fyers_service->authentication) : fyers_colour(fyers.link);

        broker_status_->setText(QStringLiteral(
            "<a href='brokers' style='color:#B4BAC6;text-decoration:none'>"
            "<span style='color:%1'>●</span> %2</a>")
            .arg(fyers_dot.name(), fyers_text.toHtmlEscaped()));
        // The label is the state; the tooltip is what to DO about it.
        broker_status_->setToolTip(QStringLiteral("FYERS: %1\n\nClick to open Brokers.")
            .arg(fyers_service ? QStringLiteral("fresh service evidence from a verified read-only call.")
                               : fyers.detail));
    }

    void show_page_help() {
        help_text::sweep(pages_->currentWidget());
        const QString body = help_text::collected(pages_->currentWidget());
        QDialog dlg(this);
        dlg.setWindowTitle(QStringLiteral("Help"));
        dlg.resize(720, 520);
        auto* v = new QVBoxLayout(&dlg);
        auto* text = new QTextBrowser(&dlg);
        text->setOpenExternalLinks(false);
        text->setHtml(body.isEmpty() ? QStringLiteral("Nothing more to explain on this page.") : body);
        v->addWidget(text);
        auto* close = new QPushButton(QStringLiteral("Close"), &dlg);
        connect(close, &QPushButton::clicked, &dlg, &QDialog::accept);
        v->addWidget(close, 0, Qt::AlignRight);
        dlg.exec();
    }

    void refresh_pipeline_pills() {
        if (token_status_ == nullptr) return;
        const auto p = pipeline_pills(source_root(), QDateTime::currentDateTimeUtc());
        const auto paint = [](QLabel* l, const QString& href, const QString& colour, const QString& text, const QString& tip) {
            const qsizetype dot = text.indexOf(QChar(0x25CF));
            l->setText(QStringLiteral("<a href='%1' style='color:#B4BAC6;text-decoration:none'><span style='color:%2'>●</span>%3</a>")
                .arg(href, colour, text.mid(dot + 1).toHtmlEscaped()));
            l->setToolTip(tip);
        };
        paint(token_status_, QStringLiteral("token"), token_pill_colour(p.token), token_pill_text(p.token),
              QStringLiteral("data/fyers_session.json, written by the 08:30 auto-login (backstop 08:40). "
                             "A FYERS token lasts one trading day.\n\nClick to open Brokers."));
        paint(recorder_status_, QStringLiteral("recorder"), recorder_pill_colour(recorder_state_, p.feed),
              recorder_pill_text(recorder_state_, p.feed),
              QStringLiteral("altair-recorder.service (08:50 to 15:45) and the feed's data/live/feed_status.json.\n\n"
                             "Click to open Server."));
        paint(engine_status_, QStringLiteral("engine"),
              p.engine.health == StepHealth::Fresh ? health_colour(StepHealth::Fresh) : QStringLiteral("#9198A6"),
              engine_pill_text(p.engine),
              QStringLiteral("altair_live_engine's data/live/engine_state.json. The models run only while this desktop "
                             "is open.\n\nClick to see who does what."));
    }

    void refresh_status() {
        // Rule 10's one live field. Pushed IN rather than the panel reaching
        // for the replayer: the audit page reports what the engine did.
        if (audit_panel_ != nullptr) {
            audit_panel_->set_tick_seqno(static_cast<std::uint64_t>(applied_));
        }
        // The broker probe opens a file, so it runs every ~5 s: a session's
        // state changes on the scale of a login, not a repaint.
        if (since_broker_-- <= 0) {
            since_broker_ = 10;
            refresh_broker_pill();
            // systemctl answers in milliseconds, asynchronously; never twice at once.
            if (recorder_probe_ != nullptr && recorder_probe_->state() == QProcess::NotRunning)
                recorder_probe_->start(QStringLiteral("systemctl"),
                                       {QStringLiteral("is-active"), QStringLiteral("altair-recorder.service")});
            refresh_pipeline_pills();
        }
        if (halt_badge_ != nullptr && terminal_ != nullptr) halt_badge_->setVisible(terminal_->halted());
        refresh_mode();
        who_->setText(QStringLiteral(" %1 (%2) ").arg(user_, role_name(role_)));

        // THE LIVE FEED, as the Terminal's stream sees it. SIM and REPLAY are
        // named by the frames' own flags and are never shown as LIVE.
        const PriceClient* stream = terminal_ != nullptr ? terminal_->stream() : nullptr;
        const qint64 now_ms = QDateTime::currentMSecsSinceEpoch();
        // Short on purpose: state and age. The tick and gap counts are on hover.
        QString text, colour, tip;
        if (stream == nullptr || !stream->connected()) {
            text = QStringLiteral("NO FEED");
            colour = QStringLiteral("#646B7A");
            tip = QStringLiteral("Not connected to the price service. The Terminal reconnects by itself.");
        } else if (live_arrival_ms_ == 0) {
            text = QStringLiteral("CONNECTED · no tick yet");
            colour = QStringLiteral("#F0B429");
            tip = QStringLiteral("Connected; waiting for the first tick.");
        } else {
            const double age_s = static_cast<double>(now_ms - live_arrival_ms_) / 1000.0;
            const bool stale = age_s > 30.0;
            const QString kind = live_sim_ ? QStringLiteral("SIM")
                               : live_replay_ ? QStringLiteral("REPLAY") : QStringLiteral("LIVE");
            // Whole seconds past 10 s: a tenth that changes twice a second is noise.
            text = QStringLiteral("%1 · last %2 s%3")
                       .arg(kind)
                       .arg(age_s, 0, 'f', age_s < 10.0 ? 1 : 0)
                       .arg(stale ? QStringLiteral(" · STALE") : QString());
            colour = stale ? QStringLiteral("#F6465D")
                   : (live_sim_ || live_replay_) ? QStringLiteral("#F0B429") : QStringLiteral("#2EBD85");
            tip = QStringLiteral("%1 ticks · %2 gaps")
                      .arg(QLocale().toString(static_cast<qulonglong>(stream->frames())))
                      .arg(stream->gaps());
        }
        const QString html = QStringLiteral("<span style='color:%1'>●</span> <b>%2</b>").arg(colour, text.toHtmlEscaped());
        if (pill_->text() != html) pill_->setText(html);
        pill_->setToolTip(tip);

        // Phase and clock from the FEED's time stamps, never the wall clock:
        // a SIM session at 30x runs its own day.
        const SessionPhase p = live_clock_.phase();
        phase_->setText(live_clock_.has_engine_time() ? QStringLiteral(" %1 ").arg(phase_label(p))
                                                      : QStringLiteral(" — "));
        set_style_sheet_if_changed(phase_, QStringLiteral("color:%1;font-weight:bold;").arg(phase_colour(p).name()));
        if (live_clock_.has_engine_time()) {
            const auto feed_time = QDateTime::fromMSecsSinceEpoch(live_ts_ns_ / 1'000'000, ist_tz());
            engine_clock_->setText(QStringLiteral(" feed %1 IST ")
                                       .arg(feed_time.toString(QStringLiteral("HH:mm:ss"))));
        } else {
            // No tick yet, so there is no feed time. Blank, not 00:00:00.
            engine_clock_->setText(QStringLiteral(" feed — "));
        }
        wall_clock_->setText(QStringLiteral(" wall %1 ")
                                 .arg(QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss"))));
    }

    // BORROWED until the first reload, OWNED after it. `ticks_` starts
    // pointing at main()'s vector (the contract on the constructor) and, once
    // reload_tape() succeeds, points into `owned_tape_` instead. The borrowed
    // storage outlives the window either way, so neither pointer can dangle.
    const ReplayTick* ticks_ = nullptr;
    std::size_t count_ = 0;
    std::vector<ReplayTick> owned_tape_;
    std::size_t sessions_ = 0;
    Replayer replayer_;
    MarketClock clock_;

    TickModel* model_ = nullptr;
    FilterProxy* proxy_ = nullptr;
    QTableView* view_ = nullptr;
    WorkspaceNavigation* nav_ = nullptr;
    QStackedWidget* pages_ = nullptr;
    BrokerPage* broker_page_ = nullptr;
    QSettings* nav_settings_ = nullptr;
    QWidget* atlas_bar_ = nullptr;
    QWidget* header_ = nullptr;          ///< the app bar (title left, global controls right)
    QLabel* header_title_ = nullptr;
    QLabel* header_crumb_ = nullptr;
    QHBoxLayout* header_actions_ = nullptr;
    QTabBar* screen_tabs_ = nullptr;   // the pages a main screen is built from
    bool chain_shown_ = false;
    QLabel* atlas_title_ = nullptr;
    QString atlas_origin_;
    int atlas_target_page_ = -1;
    HaltChord* chord_ = nullptr;
    std::function<QString()> resume_answer_;
    QLabel* halt_badge_ = nullptr;
    QFrame* mode_bar_ = nullptr;          ///< the window's top edge: PAPER, LIVE or HALTED
    QPushButton* mode_btn_ = nullptr;     ///< the same in the status bar; a click halts (asks) or resumes
    QToolButton* layout_btn_ = nullptr;   ///< the Layout menu
    CommandPalette* palette_ = nullptr;   ///< Ctrl+K
    QString mode_shown_;

    ChartWidget* chart_ = nullptr;
    QComboBox* source_ = nullptr;
    QComboBox* instrument_ = nullptr;
    QComboBox* bucket_ = nullptr;


    QLabel* pill_ = nullptr;
    QLabel* broker_status_ = nullptr;
    int since_broker_ = 0;
    QLabel* who_ = nullptr;
    QLabel* token_status_ = nullptr;
    QLabel* recorder_status_ = nullptr;
    QLabel* engine_status_ = nullptr;
    QProcess* recorder_probe_ = nullptr;
    QTimer help_sweep_;
    QString recorder_state_;
    QLabel* phase_ = nullptr;
    QLabel* engine_clock_ = nullptr;
    QLabel* wall_clock_ = nullptr;

    QTimer* status_timer_ = nullptr;
    // The live stream's state, for the status bar.
    qint64 live_arrival_ms_ = 0;
    std::int64_t live_ts_ns_ = 0;
    bool live_sim_ = false;
    bool live_replay_ = false;
    MarketClock live_clock_{DemoSessionTimes::trading(), DemoSessionTimes::pre_open()};
    std::size_t applied_ = 0;
    std::int64_t last_ts_ns_ = 0;

    FeedStatus feed_;
    Role role_ = Role::None;
    QString user_;
};

} // namespace altair::ui
