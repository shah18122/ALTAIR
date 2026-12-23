// CX06 N1-N3: isolated native Qt navigation, no accounts, network or engine.
#include "../workspace_navigation.hpp"
#include <QApplication>
#include <QSet>
#include <QTemporaryDir>
#include <cstdio>

namespace {
int failures = 0;
void check(bool ok, const char* description) {
    std::printf("%s %s\n", ok ? "PASS" : "FAIL", description);
    if (!ok) ++failures;
}
void key(QWidget* widget, int code) {
    QKeyEvent event(QEvent::KeyPress, code, Qt::NoModifier);
    QApplication::sendEvent(widget, &event);
}
void routes(QMenu* menu, QList<QAction*>& out) {
    for (auto* action : menu->actions()) {
        if (action->menu()) routes(action->menu(), out);
        else if (action->data().isValid()) out.append(action);
    }
}
using namespace altair::ui;
void registry_contract() {
    const QStringList expected{
        "Live Grid", "Chart", "Terminal", "Models", "Data Flow", "Broker Account",
        "Cost", "Analytics", "Pair Trading", "Value — DCF", "Aggregator", "Audit Trail",
        "Execution", "Vol Forecasts", "Risk — VaR", "Risk", "ML — Trees", "Regimes",
        "Forecast", "Strategies", "Overnight Gap", "Options", "Basis", "Flagging",
        "Microstructure", "Sizing & Limits", "Cointegration", "Memory", "Link Broker",
        "Neural", "Features", "Arbitrage", "Scoreboard", "FYERS Primary", "Broker",
        "Demo Trading", "Threshold", "About", "Today", "Trades", "Daily findings", "Work log", "Order Book", "Server", "Data & Recorder", "Option Chain", "Simulator", "Live Models", "OI Live", "Vol Surface"};
    check(nav_page_names() == expected, "50 stable pages: the 2026-11-13 screen names, the Simulator, Live Models, OI Live and Vol Surface");
    // Old labels still resolve (CLI, saved links).
    const std::pair<const char*, int> legacy[]{{"Start here", 38}, {"Order Book Imbalance", 42},
        {"Model Atlas", 32}, {"Backtests", 39}, {"Volatility", 13}, {"Portfolio", 15}, {"Who Does What", 44}, {"Brokers", 34}};
    for (const auto& [label, index] : legacy)
        check(nav_page_index(QString::fromUtf8(label)) == index, "every old label opens its renamed screen");
    QSet<QString> ids;
    QSet<int> order;
    for (int i = 0; i < expected.size(); ++i) {
        ids.insert(nav_page_id(i));
        check(nav_page_index(expected[i]) == i && nav_page_index(nav_page_id(i)) == i,
              "label and stable ID resolve to the same legacy page");
    }
    for (const int i : kNavigationOrder) order.insert(i);
    check(ids.size() == 50 && order.size() == 30 && !ids.contains(QString{}),
          "50 identities and 30 sidebar destinations (14 main + 16 Archive)");
    check(kNavigationOrder.front() == 38, "Today heads the sidebar");
    int main_screens = 0;
    for (const int i : kNavigationOrder)
        main_screens += kNavigationPages[static_cast<std::size_t>(i)].group != static_cast<int>(kLabGroup) ? 1 : 0;
    check(main_screens == 14, "fourteen main screens; everything else is in the Archive");
    for (const int kept : {38, 2, 45, 42, 48, 47, 32, 13, 46, 39, 15, 44, 34, 41})
        check(nav_listed(kept) && kNavigationPages[static_cast<std::size_t>(kept)].group < 5, "a roadmap screen is in a main group");
    for (int i = 0; i < 50; ++i)
        if (nav_visible(i)) check(nav_listed(i) != (nav_screen_of(i) >= 0 && nav_screen_of(i) != i),
                                  "nothing is lost: every live page is in the sidebar or is a tab of one main screen");
    for (const auto& screen : kNavigationScreens)
        check(nav_listed(screen.page) && screen.tabs[0] == screen.page, "every screen with tabs is a main screen and opens on itself");
    check(nav_screen_of(14) == 15 && nav_screen_of(21) == 45 && nav_screen_of(49) == 45 && nav_screen_of(40) == 38
              && nav_screen_of(18) == -1,
          "VaR is in Risk, the Options pricer and Vol Surface in Option Chain, Daily findings in Today; Forecast is Archive");
    for (const int hidden : {0, 1, 5, 28, 33, 35})
        check(!order.contains(hidden) && !nav_visible(hidden), "removed routes never appear in traversal");
    check(nav_page_index(QStringLiteral("  MODEL   ATLAS ")) == 32 &&
          nav_page_index(QStringLiteral("scoreboard")) == 32 &&
          nav_page_index(QStringLiteral("market.terminal")) == 2 &&
          nav_page_index(QStringLiteral("strategies.ratio-spread")) == 8 &&
          nav_page_index(QStringLiteral("Ratio Spread")) == 8 &&
          nav_page_index(QStringLiteral("accounts.fyers")) == 33 &&
          nav_page_index(QStringLiteral("accounts.brokers")) == 34 &&
          nav_page_index(QStringLiteral("strategies.demo-trading")) == 35 &&
          nav_page_index(QStringLiteral("not a page")) == -1 &&
          nav_page_index(QStringLiteral("market.order-book-imbalance")) == 42 &&
          nav_page_index(QStringLiteral("market.order-flow")) == 42 &&
          nav_page_id(-1).isEmpty() && nav_page_id(50).isEmpty() && nav_screen_of(46) == -1 && nav_listed(46),
          "lookup boundary behavior; the Simulator is a screen of its own");
}
void tree_and_menu() {
    WorkspaceNavigation nav;
    nav.resize(258, 720);
    nav.show();
    QApplication::processEvents();
    int invoked = -1, calls = 0;
    nav.activate = [&](int index) { invoked = index; ++calls; };
    auto* tree = nav.findChild<QTreeWidget*>();
    tree->setCurrentItem(tree->topLevelItem(1));
    check(calls == 0 && nav.current_page() == 2, "group selection never routes to page zero");
    tree->topLevelItem(1)->setExpanded(false);
    key(tree, Qt::Key_Right);
    check(tree->topLevelItem(1)->isExpanded() && calls == 0, "native right arrow expands group without routing");
    key(tree, Qt::Key_Left);
    check(!tree->topLevelItem(1)->isExpanded(), "native left arrow collapses group");
    for (int g = 0; g < tree->topLevelItemCount(); ++g) {
        auto* group = tree->topLevelItem(g);
        group->setExpanded(true);
        for (int j = 0; j < group->childCount(); ++j) {
            auto* item = group->child(j);
            tree->setCurrentItem(item);
            check(invoked == item->data(0, Qt::UserRole).toInt(), "every tree page routes by legacy index");
        }
    }
    QMenu menu;
    nav.populate_menu(&menu);
    QList<QAction*> actions;
    routes(&menu, actions);
    check(actions.size() == 30 + nav.recent_pages().size(), "six native submenus and recent routes expose sidebar pages");
    int checked = 0;
    for (auto* action : actions) checked += action->isChecked() ? 1 : 0;
    check(checked >= 1, "workspace menus visibly mark the current route");
    for (auto* action : actions) {
        action->trigger();
        check(invoked == action->data().toInt(), "submenu action routes to its page");
    }
    for (int i = 0; i < 50; ++i) nav.populate_menu(&menu);
    check(menu.findChildren<QMenu*>(QString{}, Qt::FindDirectChildrenOnly).size() == 8,
          "reopening workspace menu does not accumulate submenu objects");
    const auto buttons = nav.findChildren<QToolButton*>();
    check(buttons.size() == 6, "compact rail has six groups");
    int compact_routes = 0;
    for (auto* button : buttons) {
        QList<QAction*> entries;
        routes(button->menu(), entries);
        compact_routes += static_cast<int>(entries.size());
        for (auto* entry : entries) {
            entry->trigger();
            check(invoked == entry->data().toInt(), "compact popup retains page mapping");
        }
    }
    check(compact_routes == 30, "all sidebar pages reachable in compact mode");
    int compact_checked = 0;
    for (auto* button : buttons)
        for (auto* entry : button->menu()->actions())
            compact_checked += entry->isChecked() ? 1 : 0;
    check(compact_checked == 1, "compact navbar marks exactly one current page");
}
void modes_and_favourites() {
    WorkspaceNavigation nav;
    nav.set_mode(NavigationMode::Compact);
    nav.toggle_visibility();
    check(nav.mode() == NavigationMode::Hidden && nav.isHidden(), "hidden sidebar consumes no layout");
    nav.toggle_visibility();
    check(nav.mode() == NavigationMode::Compact && !nav.isHidden(), "restore remembers compact mode");
    nav.set_mode(NavigationMode::Expanded);
    nav.toggle_visibility();
    nav.toggle_visibility();
    check(nav.mode() == NavigationMode::Expanded, "restore remembers expanded mode");
    nav.select_page(32);
    nav.toggle_favourite();
    check(nav.is_favourite(), "save current page");
    nav.toggle_favourite();
    check(!nav.is_favourite(), "saved page toggle removes without duplicates");
    nav.select_page(1000);
    check(nav.current_page() == 32, "out-of-range programmatic routing ignored");
}
void settings_contract() {
    QTemporaryDir directory;
    check(directory.isValid(), "isolated temporary settings available");
    QSettings settings(directory.filePath(QStringLiteral("nav.ini")), QSettings::IniFormat);
    WorkspaceNavigation nav;
    nav.select_page(32);
    nav.toggle_favourite();
    nav.set_mode(NavigationMode::Compact);
    nav.toggle_visibility();
    nav.save_state(settings);
    settings.sync();
    WorkspaceNavigation restored;
    restored.restore_state(settings);
    check(restored.current_page() == 32 && restored.is_favourite() &&
          restored.mode() == NavigationMode::Hidden, "settings round trip preserves hidden page and favourites");
    restored.toggle_visibility();
    check(restored.mode() == NavigationMode::Compact, "round trip preserves last visible mode");
    settings.setValue(QStringLiteral("favourites"), QStringList{"models.atlas", "models.atlas"});
    restored.restore_state(settings);
    restored.save_state(settings);
    check(settings.value(QStringLiteral("favourites")).toStringList().size() == 1,
          "duplicate saved IDs are canonicalized");
    for (const QString& bad : {QStringLiteral("removed.page"), QStringLiteral("32"), QStringLiteral("Model Atlas")}) {
        settings.setValue(QStringLiteral("page"), bad);
        restored.restore_state(settings);
        check(restored.current_page() == 2 && restored.mode() == NavigationMode::Expanded &&
              !restored.recovery_notice().isEmpty(), "invalid persisted identity visibly recovers to Terminal");
        restored.save_state(settings);
    }
    check(settings.childGroups().contains(QStringLiteral("recovery")), "malformed settings backup preserved");
    for (const QVariant& bad : {QVariant(-1), QVariant(3), QVariant(QStringLiteral("broken"))}) {
        settings.setValue(QStringLiteral("mode"), bad);
        restored.restore_state(settings);
        check(restored.mode() == NavigationMode::Expanded && !restored.recovery_notice().isEmpty(),
              "invalid mode visibly recovers");
        restored.save_state(settings);
    }
    settings.setValue(QStringLiteral("expanded"), QStringList{"unknown"});
    restored.restore_state(settings);
    check(!restored.recovery_notice().isEmpty(), "unknown group ID rejected");
    restored.save_state(settings);
    restored.select_page(32);
    restored.save_state(settings);
    settings.setValue(QStringLiteral("expanded"), QStringList{"options", "accounts", "models", "market", "data"});
    restored.restore_state(settings);
    restored.save_state(settings);
    check(restored.recovery_notice().isEmpty() && restored.current_page() == 32
              && settings.value(QStringLiteral("expanded")).toStringList()
                     == QStringList({"today", "models", "trade", "system"}),
          "retired group IDs map to their new groups without losing the saved page");
    restored.save_state(settings);
    settings.setValue(QStringLiteral("expanded"), 123);
    restored.restore_state(settings);
    check(!restored.recovery_notice().isEmpty(), "non-list group setting visibly recovers");
    restored.save_state(settings);
    settings.setValue(QStringLiteral("favourites"), QStringList{});
    settings.setValue(QStringLiteral("expanded"), QStringList{});
    settings.sync();
    {
        // Re-read from disk: the empty list is stored as @Invalid().
        QSettings reread(directory.filePath(QStringLiteral("nav.ini")), QSettings::IniFormat);
        restored.restore_state(reread);
    }
    check(restored.recovery_notice().isEmpty(), "empty favourites and groups round-trip without a recovery notice");
    restored.save_state(settings);
    settings.remove(QStringLiteral("favourites"));
    restored.restore_state(settings);
    check(!restored.recovery_notice().isEmpty(), "incomplete settings schema visibly recovers");
}
void search_keyboard() {
    int invoked = -1;
    NavigationSearch search({"models.atlas"}, [&](int i) { invoked = i; });
    search.show();
    auto* query = search.findChild<QLineEdit*>();
    auto* results = search.findChild<QListWidget*>();
    check(results->count() == 44, "search exposes every canonical destination, model pages and the Simulator, OI Live and Vol Surface included");
    for (const auto& alias : {QStringLiteral("Broker Account"), QStringLiteral("FYERS"), QStringLiteral("Link Broker")}) {
        query->setText(alias);
        check(results->count() == 1 && results->item(0)->data(Qt::UserRole).toInt() == 34,
              "old broker labels search to the single Brokers destination");
    }
    query->setText(QStringLiteral("market.chart"));
    check(results->count() == 1 && results->item(0)->data(Qt::UserRole).toInt() == 2,
          "removed chart search redirects to Terminal");
    query->setText(QStringLiteral("MODELS.ATLAS"));
    check(results->count() == 1, "search supports stable IDs without case sensitivity");
    key(query, Qt::Key_Return);
    check(invoked == 32, "Enter activates matching page");
    search.show();
    query->setText(QStringLiteral("favourite"));
    check(results->count() == 1, "saved pages are searchable");
    query->setText(QStringLiteral("zz-no-matches"));
    key(query, Qt::Key_Return);
    check(search.isVisible() && results->count() == 0, "empty search never activates page zero");
    query->clear();
    const int first = results->currentRow();
    key(query, Qt::Key_Down);
    check(results->currentRow() == first + 1, "Down moves selection while typing");
    key(query, Qt::Key_Up);
    check(results->currentRow() == first, "Up moves selection while typing");
    key(query, Qt::Key_Escape);
    check(!search.isVisible(), "Escape dismisses search without changing fullscreen");
}
void schema_migration_and_layout() {
    QTemporaryDir directory;
    QSettings settings(directory.filePath("migration.ini"), QSettings::IniFormat);
    NavigationState old;
    old.page = 32;
    old.mode = NavigationMode::Compact;
    old.favourites = {"models.atlas"};
    write_navigation_state(settings, old);
    settings.setValue("schema", 1);
    settings.remove("expandedWidth");
    settings.remove("recent");
    bool recovered = false;
    const auto migrated = read_navigation_state(settings, recovered);
    check(!recovered && migrated.page == 32 && migrated.mode == NavigationMode::Compact &&
          migrated.favourites == old.favourites && migrated.expanded_width == 258 &&
          migrated.recent == QStringList{"models.atlas"}, "schema1 migrates without losing preferences");
    WorkspaceNavigation nav;
    nav.restore_state(settings);
    check(nav.set_expanded_width(320) && nav.expanded_width() == 320, "valid sidebar width accepted");
    check(!nav.set_expanded_width(219) && !nav.set_expanded_width(361) &&
          nav.expanded_width() == 320, "invalid widths refuse without mutation");
    nav.save_state(settings);
    WorkspaceNavigation restored;
    restored.restore_state(settings);
    check(restored.expanded_width() == 320 && restored.current_page() == 32,
          "schema2 width and page survive roundtrip");
    for (const int bad : {-1, 219, 361, 1000000}) {
        settings.setValue("expandedWidth", bad);
        restored.restore_state(settings);
        check(restored.expanded_width() == 258 && !restored.recovery_notice().isEmpty(),
              "corrupt saved width visibly recovers");
        nav.save_state(settings);
    }
    settings.setValue("recent", QStringList{"missing.page"});
    restored.restore_state(settings);
    check(!restored.recovery_notice().isEmpty(), "unknown recent identity refused");
    nav.save_state(settings);
    settings.setValue("schema", 99);
    restored.restore_state(settings);
    check(!restored.recovery_notice().isEmpty(), "unknown future schema refused");
}
void recent_route_order() {
    WorkspaceNavigation nav;
    for (int i = 0; i < 42; ++i) nav.select_page(i);
    nav.select_page(2);
    nav.select_page(32);
    const auto recent = nav.recent_pages();
    check(recent.size() == 36 && recent[0] == "models.atlas" && recent[1] == "market.terminal",
          "recent history contains 36 canonical identities without duplicates");
    QMenu menu;
    nav.populate_menu(&menu);
    QMenu* recent_menu = nullptr;
    for (auto* action : menu.actions())
        if (action->text() == "Recent pages") recent_menu = action->menu();
    check(recent_menu && recent_menu->actions().size() == 36, "recent submenu contains full bounded visible history");
    int activated = -1;
    nav.activate = [&](int index) { activated = index; };
    if (recent_menu) for (auto* action : recent_menu->actions()) {
        action->trigger();
        check(activated == action->data().toInt(), "recent route retains legacy destination");
    }
}
void legacy_route_migration() {
    QTemporaryDir directory;
    QSettings settings(directory.filePath("legacy.ini"), QSettings::IniFormat);
    for (const int old_page : {0, 1, 5, 28, 33}) {
        NavigationState state;
        state.page = old_page;
        state.favourites = {"market.grid", "market.chart", "accounts.account", "accounts.connections", "accounts.fyers"};
        state.recent = {nav_page_id(old_page), "market.grid", "accounts.account", "accounts.fyers"};
        state.expanded_width = 320;
        write_navigation_state(settings, state);
        WorkspaceNavigation nav;
        nav.restore_state(settings);
        check(nav.current_page() == nav_destination(old_page) && nav.expanded_width() == 320,
              "saved alias migrates without losing sidebar width");
        check(!nav.recovery_notice().isEmpty(), "migration notice is visible");
        nav.save_state(settings);
        check(settings.value("favourites").toStringList()
              == QStringList{"market.terminal", "accounts.brokers"}, "aliased favourites deduplicate");
        for (const auto& id : nav.recent_pages())
            check(nav_visible(nav_page_index(id)), "recent history removes retired identities");
    }
}
void mouse_resize() {
    WorkspaceNavigation nav;
    nav.resize(258, 720);
    nav.show();
    QApplication::processEvents();
    auto* edge = nav.findChild<QWidget*>("navigationResizeHandle");
    check(edge && edge->isVisible() && edge->width() == 6, "visible sidebar drag edge");
    if (!edge) return;
    const QPointF local{3, 100};
    const QPointF start = edge->mapToGlobal(local.toPoint());
    QMouseEvent press(QEvent::MouseButtonPress, local, start, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
    QApplication::sendEvent(edge, &press);
    QMouseEvent move(QEvent::MouseMove, local, start + QPointF{62, 0}, Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
    QApplication::sendEvent(edge, &move);
    check(nav.expanded_width() == 320, "mouse drag changes width in logical pixels");
    QMouseEvent huge(QEvent::MouseMove, local, start + QPointF{1000, 0}, Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
    QApplication::sendEvent(edge, &huge);
    check(nav.expanded_width() == 320, "out of bounds drag refuses without mutation");
    QMouseEvent release(QEvent::MouseButtonRelease, local, start + QPointF{62, 0}, Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
    QApplication::sendEvent(edge, &release);
    key(edge, Qt::Key_Left);
    check(nav.expanded_width() == 310, "keyboard resizes focused edge");
    QTemporaryDir directory;
    QSettings settings(directory.filePath("drag.ini"), QSettings::IniFormat);
    nav.save_state(settings);
    WorkspaceNavigation restored;
    restored.restore_state(settings);
    check(restored.expanded_width() == 310, "dragged width persists");
    nav.set_mode(NavigationMode::Compact);
    check(edge->isHidden(), "drag edge hidden in compact mode");
    nav.set_mode(NavigationMode::Expanded);
    QMouseEvent reset(QEvent::MouseButtonDblClick, local, start, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
    QApplication::sendEvent(edge, &reset);
    check(nav.expanded_width() == 258, "double click restores default width");
}
void atlas_catalogue_routes() {
    // The Atlas's models are not listed in the sidebar or its menus: they
    // open from the Model Atlas page, which has the way back.
    WorkspaceNavigation nav;
    QMenu menu;
    nav.populate_menu(&menu);
    int entries = 0;
    for (auto* child : menu.findChildren<QMenu*>())
        for (auto* action : child->actions()) entries += action->property("atlasModel").isValid() ? 1 : 0;
    auto* tree = nav.findChild<QTreeWidget*>();
    int tree_models = 0;
    QList<QTreeWidgetItem*> stack;
    for (int i = 0; i < tree->topLevelItemCount(); ++i) stack << tree->topLevelItem(i);
    while (!stack.isEmpty()) {
        auto* it = stack.takeLast();
        if (it->data(0, Qt::UserRole + 2).isValid()) ++tree_models;
        for (int j = 0; j < it->childCount(); ++j) stack << it->child(j);
    }
    check(entries == 0 && tree_models == 0, "no Atlas model is listed in the sidebar or its menus");
    nav.select_page(18);   // Forecast, opened from the Atlas, sits in the Lab
    check(tree->currentItem() != nullptr && tree->currentItem()->data(0, Qt::UserRole).toInt() == 18
              && tree->currentItem()->parent()->data(0, Qt::UserRole + 1).toString() == QStringLiteral("lab")
              && tree->currentItem()->parent()->isExpanded(),
          "a Lab page opens the collapsed Lab group and highlights itself");
}
void lab_collapsed_by_default() {
    WorkspaceNavigation nav;
    auto* tree = nav.findChild<QTreeWidget*>();
    auto* lab = tree->topLevelItem(tree->topLevelItemCount() - 1);
    check(lab->data(0, Qt::UserRole + 1).toString() == QStringLiteral("lab") && !lab->isExpanded()
              && lab->childCount() == 16 && tree->topLevelItem(0)->isExpanded(),
          "Lab is last, collapsed and holds 16 pages; Today is open");
}
} // namespace
int main(int argc, char** argv) {
    QApplication app(argc, argv);
    app.setFont(QFont(QStringLiteral("Segoe UI"), 9));
    registry_contract();
    tree_and_menu();
    modes_and_favourites();
    settings_contract();
    search_keyboard();
    schema_migration_and_layout();
    recent_route_order();
    legacy_route_migration();
    mouse_resize();
    atlas_catalogue_routes();
    lab_collapsed_by_default();
    if (argc == 2) {
        WorkspaceNavigation nav;
        nav.select_page(32);
        nav.toggle_favourite();
        nav.resize(258, 760);
        nav.show();
        QApplication::processEvents();
        check(nav.grab().save(QString::fromLocal8Bit(argv[1])), "native navigation render saved");
    }
    std::printf("Navigation: %d failure(s)\n", failures);
    return failures == 0 ? 0 : 1;
}
