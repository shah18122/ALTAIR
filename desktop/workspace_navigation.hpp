// Native cold-path workspace navigation. No market events or broker handles.
#pragma once
#include "icons.hpp"
#include "navigation_search.hpp"
#include "navigation_state.hpp"
#include "navigation_resize_handle.hpp"
#include "atlas_data.hpp"
#include "simple_mode.hpp"
#include <QKeySequence>
#include <QShortcut>
#include <QDateTime>
#include <QMenu>
#include <QPushButton>
#include <QSignalBlocker>
#include <QToolButton>
#include <QTreeWidget>
#include <array>
#include <functional>

namespace altair::ui {
/// The rail's icon for a sidebar group (kNavigationGroups order).
[[nodiscard]] inline QString nav_group_icon_name(int group) {
    static const char* const k[] = {"today", "terminal", "live", "trades", "data", "archive"};
    return group >= 0 && group < 6 ? QString::fromLatin1(k[group]) : QStringLiteral("page");
}
class WorkspaceNavigation final : public QWidget {
public:
    std::function<void(int)> activate;
    std::function<void(QString)> open_atlas_model;
    std::function<void()> on_state_changed;

    explicit WorkspaceNavigation(QWidget* parent = nullptr) : QWidget(parent) {
        setObjectName(QStringLiteral("workspaceNavigation"));
        setAccessibleName(QStringLiteral("Workspace navigation"));
        // Same tokens as desktop/theme.hpp: the sidebar is the canvas with a
        // hairline edge, the selected page carries the one accent.
        // UI v3 (2026-12-07): one surface darker than the page, section
        // labels instead of glyph rows, the selected page marked by an accent
        // bar on its left edge.
        // UI v5 "Graphite" (2026-12-22): the sidebar is the darkest surface,
        // line icons (icons.hpp) instead of font glyphs, the selected page a
        // raised pill with a violet icon, and who is signed in at the foot.
        setStyleSheet(QStringLiteral(
            "#workspaceNavigation{background:#08090B;color:#ECEEF2;border-right:1px solid #16181D;}"
            "#navBrand{background:transparent;border:0;padding:0 0 6px 0;}"
            "#navBrandMark{color:#FFFFFF;font-size:15px;font-weight:900;border-radius:8px;"
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #A5A6FF,stop:1 #6366F1);}"
            "#navBrandTitle{color:#F7F8FA;font-size:15px;font-weight:800;letter-spacing:2.5px;}"
            "#navBrandSub{color:#565D6B;font-size:10px;letter-spacing:0.4px;}"
            "#navSearch{color:#9198A6;background:#111317;border:1px solid #23262E;"
            "border-radius:7px;padding:7px 10px;text-align:left;}"
            "#workspaceTree{background:transparent;color:#B4BAC6;border:0;font-size:13px;outline:0;}"
            "#workspaceTree::item{height:34px;padding:0 6px;border:0;border-radius:8px;margin:1px 10px;}"
            "#workspaceTree::item:selected{background:#1A1C26;color:#F7F8FA;font-weight:600;}"
            "#workspaceTree::item:hover:!selected{background:#121419;color:#ECEEF2;}"
            "#workspaceTree::branch{background:transparent;image:none;border:0;}"
            "#workspaceNavigation QToolButton{color:#B4BAC6;background:transparent;"
            "border:1px solid transparent;border-radius:9px;padding:8px 2px;}"
            "#workspaceNavigation QToolButton:hover{background:#121419;border-color:#1E2128;}"
            "#workspaceNavigation QToolButton:checked{background:#1A1C26;border-color:#2C2D5A;}"
            "#workspaceNavigation QToolButton::menu-indicator{image:none;width:0;}"
            "#navFooter{border-top:1px solid #16181D;}"
            "#navKeys{color:#565D6B;font-size:10px;}"
            "#navAvatar{color:#FFFFFF;background:#2C2D5A;border-radius:15px;font-weight:700;font-size:11px;}"
            "#navWho{color:#ECEEF2;font-weight:600;}"
            "#navRole{color:#646B7A;font-size:11px;}"
            "QPushButton#navCollapse, QPushButton#navExpand{color:#9198A6;background:transparent;border:1px solid transparent;"
            "border-radius:6px;font-size:13px;padding:4px;}"
            "QPushButton#navCollapse:hover, QPushButton#navExpand:hover{color:#AEB0FF;background:#121419;border-color:#1E2128;}"));
        auto* layout = new QVBoxLayout(this);
        layout->setContentsMargins(0, 12, 0, 8);
        layout->setSpacing(8);
        auto* brand = new QWidget(this);
        brand->setObjectName(QStringLiteral("navBrand"));
        auto* brand_layout = new QVBoxLayout(brand);
        brand_layout->setContentsMargins(16, 2, 10, 2);
        // Full screen has no title bar: minimise and close live beside the name.
        auto* title_row = new QHBoxLayout;
        title_row->setContentsMargins(0, 0, 0, 0);
        // The mark: a rounded tile with the A, beside the name.
        auto* mark = new QLabel(QStringLiteral("A"), brand);
        mark->setObjectName(QStringLiteral("navBrandMark"));
        mark->setAlignment(Qt::AlignCenter);
        mark->setFixedSize(32, 32);
        title_row->addWidget(mark);
        title_row->addSpacing(8);
        heading_ = new QLabel(QStringLiteral("ALTAIR"), brand);
        heading_->setObjectName(QStringLiteral("navBrandTitle"));
        title_row->addWidget(heading_);
        title_row->addStretch();
        const auto chrome_button = [brand, title_row](const QString& text, const QString& name, const QString& tip) {
            auto* b = new QPushButton(text, brand);
            b->setObjectName(name);
            b->setToolTip(tip);
            b->setFlat(true);
            b->setFixedSize(24, 22);
            b->setStyleSheet(QStringLiteral("QPushButton{color:#646B7A;background:transparent;border:0;font-size:13px;}"
                                            "QPushButton:hover{color:#ECEEF2;background:#15171C;border-radius:4px;}"));
            title_row->addWidget(b);
            return b;
        };
        // Collapse to the icon rail (Ctrl+B); the rail's » brings it back.
        auto* collapse = chrome_button(QStringLiteral("\u00AB"), QStringLiteral("navCollapse"), QStringLiteral("Collapse the sidebar to icons · Ctrl+B"));
        connect(collapse, &QPushButton::clicked, this, [this] { set_mode(NavigationMode::Compact); });
        auto* minimise = chrome_button(QStringLiteral("\u2013"), QStringLiteral("navMinimise"), QStringLiteral("Minimise"));
        auto* close = chrome_button(QStringLiteral("\u2715"), QStringLiteral("navClose"), QStringLiteral("Close ALTAIR"));
        connect(minimise, &QPushButton::clicked, this, [this] { window()->showMinimized(); });
        connect(close, &QPushButton::clicked, this, [this] { window()->close(); });
        auto* subheading = new QLabel(QStringLiteral("Gautam Global LLP"), brand);
        subheading->setObjectName(QStringLiteral("navBrandSub"));
        brand_layout->addLayout(title_row);
        brand_layout->addWidget(subheading);
        layout->addWidget(brand);
        search_button_ = new QPushButton(QStringLiteral("⌕   Search pages…        Ctrl+K"), this);
        search_button_->setObjectName(QStringLiteral("navSearch"));
        search_button_->setAccessibleName(QStringLiteral("Search workspaces"));
        search_button_->setToolTip(QStringLiteral(
            "Search pages and saved favourites · Ctrl+K"));
        auto* search_row = new QHBoxLayout;
        search_row->setContentsMargins(12, 0, 12, 4);
        search_row->addWidget(search_button_);
        layout->addLayout(search_row);
        // The old "31 workspaces · 7 groups" count line said nothing a
        // trader uses; the tree below is the summary.
        summary_ = new QLabel(this);
        summary_->setObjectName(QStringLiteral("navSummary"));
        summary_->hide();
        tree_ = new QTreeWidget(this);
        tree_->setObjectName(QStringLiteral("workspaceTree"));
        tree_->setAccessibleName(QStringLiteral("Workspaces grouped by function"));
        tree_->setHeaderHidden(true);
        tree_->setIndentation(0);
        tree_->setRootIsDecorated(false);
        tree_->setAnimated(true);
        tree_->setUniformRowHeights(false);   // Home's header is a thin gap
        tree_->setExpandsOnDoubleClick(false);
        tree_->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        tree_->setIconSize(QSize(18, 18));
        layout->addWidget(tree_, 1);
        compact_ = new QWidget(this);
        auto* rail = new QVBoxLayout(compact_);
        rail->setContentsMargins(0, 0, 0, 0);
        rail->setSpacing(6);
        auto* expand = new QPushButton(QStringLiteral("\u00BB"), compact_);
        expand->setObjectName(QStringLiteral("navExpand"));
        expand->setToolTip(QStringLiteral("Expand the sidebar · Ctrl+B"));
        expand->setFlat(true);
        connect(expand, &QPushButton::clicked, this, [this] { set_mode(NavigationMode::Expanded); });
        rail->addWidget(expand);
        for (const int gi : kNavigationGroupOrder) {
            const auto g = static_cast<std::size_t>(gi);
            const auto& group = kNavigationGroups[g];
            auto* button = new QToolButton(compact_);
            button->setText(QString::fromUtf8(group.glyph));
            button->setIcon(line_icon(nav_group_icon_name(static_cast<int>(g)), 20));
            button->setIconSize(QSize(20, 20));
            button->setToolButtonStyle(Qt::ToolButtonIconOnly);
            button->setAccessibleName(QString::fromUtf8(group.label));
            button->setToolTip(QString::fromUtf8(group.label));
            button->setCheckable(true);
            button->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
            button->setPopupMode(QToolButton::InstantPopup);
            auto* menu = new QMenu(button);
            fill_group(menu, static_cast<int>(g));
            button->setMenu(menu);
            rail->addWidget(button);
            rail_buttons_[g] = button;
        }
        rail->addStretch();
        layout->addWidget(compact_, 1);
        // Footer: the keys worth knowing. Simple / Advanced is in the app bar.
        footer_ = new QWidget(this);
        footer_->setObjectName(QStringLiteral("navFooter"));
        auto* foot = new QVBoxLayout(footer_);
        foot->setContentsMargins(8, 8, 8, 2);
        auto* account = new QHBoxLayout;
        account->setContentsMargins(6, 2, 0, 4);
        account->setSpacing(10);
        avatar_ = new QLabel(footer_);
        avatar_->setObjectName(QStringLiteral("navAvatar"));
        avatar_->setAlignment(Qt::AlignCenter);
        avatar_->setFixedSize(30, 30);
        auto* names = new QVBoxLayout;
        names->setSpacing(0);
        who_ = new QLabel(footer_);
        who_->setObjectName(QStringLiteral("navWho"));
        role_ = new QLabel(footer_);
        role_->setObjectName(QStringLiteral("navRole"));
        names->addWidget(who_);
        names->addWidget(role_);
        account->addWidget(avatar_);
        account->addLayout(names, 1);
        foot->addLayout(account);
        set_account(QString{}, QString{});
        auto* keys = new QLabel(QStringLiteral("Ctrl+B sidebar · F11+F12 halt"), footer_);
        keys->setObjectName(QStringLiteral("navKeys"));
        foot->addWidget(keys);
        layout->addWidget(footer_);
        auto* toggle = new QShortcut(QKeySequence(QStringLiteral("Ctrl+B")), this);
        toggle->setContext(Qt::WindowShortcut);
        connect(toggle, &QShortcut::activated, this, [this] {
            set_mode(state_.mode == NavigationMode::Expanded ? NavigationMode::Compact : NavigationMode::Expanded);
        });
        notice_ = new QLabel(this);
        notice_->setWordWrap(true);
        notice_->setStyleSheet(QStringLiteral("color:#F0B429;padding:4px;"));
        notice_->hide();
        layout->addWidget(notice_);
        resize_handle_ = new NavigationResizeHandle(this);
        resize_handle_->request_width = [this](int width) { set_expanded_width(width); };
        connect(search_button_, &QPushButton::clicked, this, [this] { show_search(); });
        connect(tree_, &QTreeWidget::currentItemChanged, this,
                [this](QTreeWidgetItem* item, QTreeWidgetItem*) {
            if (applying_ || !item || !item->data(0, Qt::UserRole).isValid()) return;
            const QString model = item->data(0, Qt::UserRole + 2).toString();
            request_page(item->data(0, Qt::UserRole).toInt());
            if (!model.isEmpty() && open_atlas_model) open_atlas_model(model);
        });
        connect(tree_, &QTreeWidget::itemActivated, this, [this](QTreeWidgetItem* item, int) {
            if (item && !item->data(0, Qt::UserRole).isValid())
                item->setExpanded(!item->isExpanded());
        });
        connect(tree_, &QTreeWidget::itemExpanded, this, [this] { record_expansion(); });
        connect(tree_, &QTreeWidget::itemCollapsed, this, [this] { record_expansion(); });
        rebuild_tree();
        apply_mode(false);
    }
    /// Who is signed in, for the foot of the sidebar. Empty hides the card.
    void set_account(const QString& who, const QString& role) {
        const QString name = who.trimmed();
        avatar_->setText(name.left(2).toUpper());
        who_->setText(name.left(1).toUpper() + name.mid(1));
        role_->setText(role.left(1).toUpper() + role.mid(1));
        for (QWidget* w : {static_cast<QWidget*>(avatar_), static_cast<QWidget*>(who_), static_cast<QWidget*>(role_)})
            w->setVisible(!name.isEmpty());
    }
    [[nodiscard]] int current_page() const noexcept { return state_.page; }
    [[nodiscard]] NavigationMode mode() const noexcept { return state_.mode; }
    [[nodiscard]] bool is_favourite() const { return state_.favourites.contains(nav_page_id(state_.page)); }
    [[nodiscard]] QString recovery_notice() const { return notice_->text(); }
    /// GUI thread; expanded sidebar width in logical pixels.
    [[nodiscard]] int expanded_width() const noexcept { return state_.expanded_width; }
    /// GUI thread; stable IDs, unique and most-recent-first.
    [[nodiscard]] QStringList recent_pages() const { return state_.recent; }
    /// GUI thread; refuse widths outside220..360 logical pixels without mutation.
    bool set_expanded_width(int width) {
        if (width < 220 || width > 360) return false;
        state_.expanded_width = width;
        apply_mode();
        notify();
        return true;
    }

    // Invalid legacy indices do not change selection or invoke the route callback.
    void select_page(int index) {
        index = nav_destination(index);
        if (nav_page_id(index).isEmpty()) return;
        const bool changed = state_.page != index;
        state_.page = index;
        if (changed) {
            const auto id = nav_page_id(index);
            state_.recent.removeAll(id);
            state_.recent.prepend(id);
            // One entry per registry identity; uniqueness proves the maximum size.
        }
        applying_ = true;
        // A page that is a tab of a main screen highlights that screen.
        const int shown = nav_listed(index) ? index : (nav_screen_of(index) >= 0 ? nav_screen_of(index) : 32);
        const auto group = static_cast<std::size_t>(kNavigationPages[static_cast<std::size_t>(shown)].group);
        if (changed) groups_[group]->setExpanded(true);
        tree_->setCurrentItem(pages_[static_cast<std::size_t>(shown)]);
        if (changed) tree_->scrollToItem(pages_[static_cast<std::size_t>(shown)]);
        for (std::size_t g = 0; g < rail_buttons_.size(); ++g) rail_buttons_[g]->setChecked(g == group);
        for (auto* button : rail_buttons_) {
            if (!button || !button->menu()) continue;
            for (auto* action : button->menu()->actions()) {
                if (action->data().isValid())
                    action->setChecked(action->data().toInt() == state_.page);
            }
        }
        applying_ = false;
        if (changed) { record_expansion(false); notify(); }
    }
    void set_mode(NavigationMode mode) {
        if (mode != NavigationMode::Expanded && mode != NavigationMode::Compact &&
            mode != NavigationMode::Hidden) return;
        state_.mode = mode;
        if (mode != NavigationMode::Hidden) state_.last_visible = mode;
        apply_mode();
        notify();
    }
    void toggle_visibility() {
        set_mode(state_.mode == NavigationMode::Hidden ? state_.last_visible : NavigationMode::Hidden);
    }
    void toggle_favourite() {
        const auto id = nav_page_id(state_.page);
        if (state_.favourites.contains(id)) state_.favourites.removeAll(id);
        else state_.favourites.append(id);
        rebuild_tree();
        notify();
    }
    void show_search() {
        NavigationSearch dialog(state_.favourites, [this](int index) { request_page(index); }, window());
        dialog.exec();
    }
    // Caller owns menu. Rebuild immediately before showing so stars stay current.
    void populate_menu(QMenu* menu) {
        // QMenu::clear removes actions, not parent-owned submenu objects.
        const auto submenus = menu->findChildren<QMenu*>(QString{}, Qt::FindDirectChildrenOnly);
        for (auto* submenu : submenus) delete submenu;
        menu->clear();
        auto* saved = menu->addMenu(QStringLiteral("Favourites"));
        saved->setEnabled(!state_.favourites.isEmpty());
        for (const auto& id : state_.favourites) add_route(saved, nav_page_index(id));
        auto* recent = menu->addMenu(QStringLiteral("Recent pages"));
        for (const auto& id : state_.recent) add_route(recent, nav_page_index(id));
        menu->addSeparator();
        for (const int g : kNavigationGroupOrder)
            fill_group(menu->addMenu(QString::fromUtf8(kNavigationGroups[static_cast<std::size_t>(g)].label)
                .replace(QLatin1Char('&'), QStringLiteral("&&"))), g);
    }
    void restore_state(QSettings& settings) {
        bool recovered = false;
        state_ = read_navigation_state(settings, recovered);
        if (recovered) {
            // Preserve the malformed values before the caller saves recovered defaults.
            const auto backup = QStringLiteral("recovery/%1/").arg(QDateTime::currentMSecsSinceEpoch());
            const QStringList keys{QStringLiteral("schema"), QStringLiteral("page"), QStringLiteral("mode"),
                QStringLiteral("lastVisible"), QStringLiteral("expanded"), QStringLiteral("favourites"),
                QStringLiteral("expandedWidth"), QStringLiteral("recent")};
            for (const auto& key : keys)
                if (settings.contains(key)) settings.setValue(backup + key, settings.value(key));
            notice_->setText(QStringLiteral("Navigation preferences were invalid. Defaults restored; backup saved."));
        } else {
            const auto old_page = settings.value(QStringLiteral("page")).toString();
            const bool migrated = (!old_page.isEmpty() && old_page != nav_page_id(state_.page))
                || settings.value(QStringLiteral("favourites")).toStringList() != state_.favourites
                || (settings.contains(QStringLiteral("recent"))
                    && settings.value(QStringLiteral("recent")).toStringList() != state_.recent);
            notice_->setText(migrated
                ? QStringLiteral("Navigation updated: broker links open Brokers; Grid and Chart links open Terminal.")
                : QString{});
        }
        notice_->setVisible(!notice_->text().isEmpty());
        rebuild_tree();
        apply_mode();
    }
    void save_state(QSettings& settings) const { write_navigation_state(settings, state_); }
protected:
    void resizeEvent(QResizeEvent* event) override {
        QWidget::resizeEvent(event);
        if (resize_handle_) {
            resize_handle_->setGeometry(width() - 6, 0, 6, height());
            resize_handle_->raise();
        }
    }
private:
    void notify() { if (!applying_ && on_state_changed) on_state_changed(); }
    void request_page(int index) {
        index = nav_destination(index);
        if (index < 0) return;
        select_page(index);
        if (activate) activate(index);
    }
    void add_route(QMenu* menu, int index) {
        const auto& page = kNavigationPages[static_cast<std::size_t>(index)];
        auto* action = menu->addAction(QString::fromUtf8(page.label)
            .replace(QLatin1Char('&'), QStringLiteral("&&")));
        action->setData(index);
        action->setCheckable(true);
        action->setChecked(index == state_.page);
        connect(action, &QAction::triggered, this, [this, index] { request_page(index); });
    }
    void fill_group(QMenu* menu, int group) {
        for (const int index : kNavigationOrder)
            if (kNavigationPages[static_cast<std::size_t>(index)].group == group) add_route(menu, index);
    }
    void rebuild_tree() {
        applying_ = true;
        const QSignalBlocker blocker(tree_);
        tree_->clear();
        pages_.fill(nullptr);
        for (const int gi : kNavigationGroupOrder) {
            const auto g = static_cast<std::size_t>(gi);
            const auto& group = kNavigationGroups[g];
            groups_[g] = new QTreeWidgetItem(tree_,
                {QStringLiteral("  ") + QString::fromUtf8(group.label).toUpper()});
            groups_[g]->setToolTip(0, QString::fromUtf8(group.label));
            QFont group_font = groups_[g]->font(0);
            group_font.setWeight(QFont::Bold);
            group_font.setPointSizeF(group_font.pointSizeF() * 0.85);
            group_font.setLetterSpacing(QFont::AbsoluteSpacing, 1.2);
            groups_[g]->setFont(0, group_font);
            groups_[g]->setForeground(0, QColor(QStringLiteral("#565D6B")));
            groups_[g]->setFlags(groups_[g]->flags() & ~Qt::ItemIsSelectable);
            groups_[g]->setData(0, Qt::UserRole + 1, QString::fromUtf8(group.id));
            groups_[g]->setExpanded(state_.expanded.contains(QString::fromUtf8(group.id)));
        }
        for (const int index : kNavigationOrder) {
            const auto& page = kNavigationPages[static_cast<std::size_t>(index)];
            auto* item = new QTreeWidgetItem(groups_[static_cast<std::size_t>(page.group)],
                {QStringLiteral(" ") + (state_.favourites.contains(nav_page_id(index)) ? QStringLiteral("★  ") : QString{}) +
                 QString::fromUtf8(page.label)});
            item->setIcon(0, line_icon(nav_icon_name(index), 18));
            item->setData(0, Qt::UserRole, index);
            item->setToolTip(0, nav_page_id(index));
            pages_[static_cast<std::size_t>(index)] = item;
        }
        // The Archive is collapsed: say how much is inside, and what it is.
        if (auto* lab = groups_[kLabGroup]; lab != nullptr && lab->childCount() > 0) {
            lab->setText(0, QStringLiteral("  ARCHIVE  \u00B7  %1").arg(lab->childCount()));
            lab->setToolTip(0, QStringLiteral("Tested and failed, or retired. Kept for reference; nothing here trades."));
        }
        // Home holds one screen: its header would only repeat it, so it is a thin gap.
        if (auto* home = groups_[0]; home != nullptr) {
            home->setText(0, QString{});
            home->setSizeHint(0, QSize(0, 6));
        }
        applying_ = false;
        select_page(state_.page);
    }
    void record_expansion(bool announce = true) {
        if (applying_) return;
        state_.expanded.clear();
        for (std::size_t g = 0; g < groups_.size(); ++g)
            if (groups_[g]->isExpanded()) state_.expanded.append(QString::fromUtf8(kNavigationGroups[g].id));
        if (announce) notify();
    }
    void apply_mode(bool update_visibility = true) {
        const bool expanded = state_.mode == NavigationMode::Expanded;
        setFixedWidth(expanded ? state_.expanded_width : 76);
        heading_->parentWidget()->setVisible(expanded);
        search_button_->setVisible(false);   // the app bar's Search (Ctrl+K) finds pages
        summary_->setVisible(expanded);
        tree_->setVisible(expanded);
        compact_->setVisible(!expanded);
        if (footer_) footer_->setVisible(expanded);
        resize_handle_->setVisible(expanded);
        if (update_visibility) setVisible(state_.mode != NavigationMode::Hidden);
    }
    NavigationState state_;
    bool applying_ = false;
    QTreeWidget* tree_ = nullptr;
    QWidget* compact_ = nullptr;
    QLabel* heading_ = nullptr;
    QLabel* summary_ = nullptr;
    QPushButton* search_button_ = nullptr;
    QLabel* notice_ = nullptr;
    QWidget* footer_ = nullptr;
    QLabel* avatar_ = nullptr;
    QLabel* who_ = nullptr;
    QLabel* role_ = nullptr;
    NavigationResizeHandle* resize_handle_ = nullptr;
    std::array<QTreeWidgetItem*, kNavigationGroups.size()> groups_{};
    std::array<QTreeWidgetItem*, kNavigationPages.size()> pages_{};
    std::array<QToolButton*, kNavigationGroups.size()> rail_buttons_{};
};
} // namespace altair::ui
