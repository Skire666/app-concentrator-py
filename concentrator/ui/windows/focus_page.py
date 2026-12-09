"""Menu A page: the TODO manager on the full width (the timer has its own Clock page, ADR-047)."""

from typing import Final

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QSplitter, QTabWidget, QVBoxLayout, QWidget

from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.todo.task_details_snapshot import TaskDetailsSnapshot
from concentrator.presentation.todo.task_history_snapshot import TaskHistorySnapshot
from concentrator.presentation.todo.todo_layout import TodoLayout
from concentrator.presentation.todo.todo_presenters import TodoPresenters
from concentrator.presentation.todo.todo_toolbar_snapshot import TodoToolbarSnapshot
from concentrator.ui.panels.quick_add_panel import QuickAddPanel
from concentrator.ui.panels.task_details_panel import TaskDetailsPanel
from concentrator.ui.panels.task_filter_panel import TaskFilterPanel
from concentrator.ui.panels.task_history_panel import TaskHistoryPanel
from concentrator.ui.panels.task_table_panel import TaskTablePanel
from concentrator.ui.panels.todo_tabs_panel import TodoTabsPanel
from concentrator.ui.panels.todo_toggles_panel import TodoTogglesPanel
from concentrator.ui.panels.todo_toolbar_panel import TodoToolbarPanel
from concentrator.ui.windows.focus_page_parts import info_tabs, table_pane, todo_bars

_PERCENT: Final = 100
_DETAILS_TAB: Final = 0
_HISTORY_TAB: Final = 1


class FocusPage(QWidget):
    """The TODO manager on the whole width of the page.

    Top to bottom: list tabs, toolbar, quick add, filter bar, then the task table, with the Show done / Show
    archived bar attached to its bottom, above the details pane in a vertical splitter (the details pane can be
    collapsed).
    """

    def __init__(self, todo_layout: TodoLayout, parent: QWidget | None = None) -> None:
        """Build the page.

        Args:
            todo_layout: Table and details split, default column widths and spacing of the page.
            parent: Parent widget.
        """
        super().__init__(parent)
        self._todo_layout = todo_layout
        self._new_task = QShortcut(self)
        self._tabs, self._toolbar, self._quick_add, self._filters = todo_bars(self)
        self._todo_splitter = QSplitter(Qt.Orientation.Vertical, self)
        pane, self._table, self._toggles = table_pane(self._todo_splitter, todo_layout)
        self._info, self._details, self._history = info_tabs(self._todo_splitter)
        self._build_page(pane, todo_layout.spacing_px)
        self.reset_todo_splitter()

    @property
    def new_task_shortcut(self) -> QShortcut:
        """Ctrl+N anywhere on the page (for tests)."""
        return self._new_task

    @property
    def tabs_panel(self) -> TodoTabsPanel:
        """List tabs at the top of the page."""
        return self._tabs

    @property
    def toolbar_panel(self) -> TodoToolbarPanel:
        """Task toolbar under the list tabs."""
        return self._toolbar

    @property
    def toggles_panel(self) -> TodoTogglesPanel:
        """Show done / Show archived bar under the task table."""
        return self._toggles

    @property
    def quick_add_panel(self) -> QuickAddPanel:
        """Quick add field under the toolbar."""
        return self._quick_add

    @property
    def filter_panel(self) -> TaskFilterPanel:
        """Filter bar above the task table."""
        return self._filters

    @property
    def table_panel(self) -> TaskTablePanel:
        """Task table."""
        return self._table

    @property
    def details_panel(self) -> TaskDetailsPanel:
        """Details tab under the task table."""
        return self._details

    @property
    def history_panel(self) -> TaskHistoryPanel:
        """History tab under the task table."""
        return self._history

    @property
    def info_tabs(self) -> QTabWidget:
        """Details and History tabs under the table."""
        return self._info

    def connect_todo(self, todo: TodoPresenters, renderer: RenderCoordinator) -> None:
        """Connect the panels to their presenters and register their sections.

        Args:
            todo: Presenters of the TODO manager.
            renderer: Render coordinator.
        """
        self._tabs.action_requested.connect(todo.tabs.on_action_requested)
        self._tabs.list_action_requested.connect(todo.tabs.on_list_action_requested)
        self._toolbar.action_requested.connect(todo.toolbar.on_action_requested)
        self._toolbar.move_requested.connect(todo.toolbar.on_move_requested)
        self._toggles.action_requested.connect(todo.toolbar.on_action_requested)
        self._quick_add.text_changed.connect(todo.quick_add.on_text_changed)
        self._quick_add.submitted.connect(todo.quick_add.on_submitted)
        self._connect_filters(todo)
        self._connect_table(todo)
        self._register_todo(todo, renderer)

    def _connect_filters(self, todo: TodoPresenters) -> None:
        """Connect the filter bar to its presenter.

        Args:
            todo: Presenters of the TODO manager.
        """
        filters = todo.filters
        self._filters.due_selected.connect(filters.on_due_selected)
        self._filters.scope_selected.connect(filters.on_scope_selected)
        self._filters.action_requested.connect(filters.on_action_requested)
        self._filters.search_changed.connect(filters.on_search_changed)

    def _register_todo(self, todo: TodoPresenters, renderer: RenderCoordinator) -> None:
        """Register the sections of the page.

        Args:
            todo: Presenters of the TODO manager.
            renderer: Render coordinator.
        """
        renderer.register(RenderSectionEnum.TODO_TABS, todo.tabs.build_snapshot, self._tabs.render_snapshot)
        renderer.register(RenderSectionEnum.TODO_TOOLBAR, todo.toolbar.build_snapshot, self._render_toolbar)
        renderer.register(RenderSectionEnum.QUICK_ADD, todo.quick_add.build_snapshot, self._quick_add.render_snapshot)
        renderer.register(RenderSectionEnum.TODO_FILTERS, todo.filters.build_snapshot, self._filters.render_snapshot)
        renderer.register(RenderSectionEnum.TODO_TABLE, todo.table.build_snapshot, self._table.render_snapshot)
        renderer.register(RenderSectionEnum.TODO_DETAILS, todo.details.build_snapshot, self._render_details)
        renderer.register(RenderSectionEnum.TODO_HISTORY, todo.history.build_snapshot, self._render_history)

    def _render_toolbar(self, snapshot: TodoToolbarSnapshot) -> None:
        """Show the task actions above the table and the toggles under it.

        Args:
            snapshot: Toolbar state.
        """
        self._toolbar.render_snapshot(snapshot)
        self._toggles.render_snapshot(snapshot)

    def _render_details(self, snapshot: TaskDetailsSnapshot) -> None:
        """Show the Details tab and its caption.

        Args:
            snapshot: Details state.
        """
        self._details.render_snapshot(snapshot)
        self._info.setTabText(_DETAILS_TAB, snapshot.title)

    def _render_history(self, snapshot: TaskHistorySnapshot) -> None:
        """Show the History tab and its caption.

        Args:
            snapshot: History state.
        """
        self._history.render_snapshot(snapshot)
        self._info.setTabText(_HISTORY_TAB, snapshot.title)

    def todo_splitter_state(self) -> QByteArray:
        """Return the table / details splitter blob to persist."""
        return self._todo_splitter.saveState()

    def restore_todo_splitter_state(self, state: QByteArray) -> bool:
        """Restore a persisted table / details splitter blob.

        Args:
            state: Blob from ``todo_splitter_state``.

        Returns:
            Whether Qt accepted it.
        """
        return self._todo_splitter.restoreState(state)

    def reset_todo_splitter(self) -> None:
        """Apply the ini share of the task table (``todo.default_table_ratio_percent``)."""
        ratio = self._todo_layout.table_ratio_percent
        self._todo_splitter.setSizes([ratio, _PERCENT - ratio])

    def _connect_table(self, todo: TodoPresenters) -> None:
        """Connect the task table, and Ctrl+N of the page, to their presenters.

        Args:
            todo: Presenters of the TODO manager.
        """
        table = self._table
        table.selection_changed.connect(todo.table.on_selection_changed)
        table.sort_requested.connect(todo.table.on_sort_requested)
        table.check_toggled.connect(todo.table.on_check_toggled)
        table.activated.connect(todo.table.on_activated)
        table.toggle_requested.connect(todo.table.on_selection_toggled)
        table.action_requested.connect(todo.toolbar.on_action_requested)
        table.move_requested.connect(todo.toolbar.on_move_requested)
        table.link_activated.connect(todo.links.on_table_link)
        table.link_requested.connect(todo.links.on_selected_link)
        self._details.link_activated.connect(todo.links.on_selected_link)
        self._new_task.activated.connect(lambda: todo.toolbar.on_action_requested(int(ActionIdEnum.TASK_NEW)))

    def _build_page(self, table_pane: QWidget, spacing_px: int) -> None:
        """Tabs, toolbar, quick add, filters, then table (with its toggles) and details.

        Args:
            table_pane: Table and its toggles, the upper pane of the splitter.
            spacing_px: Space between its parts.
        """
        self._new_task.setKey(QKeySequence(QKeySequence.StandardKey.New))
        self._new_task.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._todo_splitter.addWidget(table_pane)
        self._info.addTab(self._details, "")
        self._info.addTab(self._history, "")
        self._todo_splitter.addWidget(self._info)
        self._todo_splitter.setCollapsible(0, False)
        stack = QVBoxLayout(self)
        stack.setSpacing(spacing_px)
        stack.addWidget(self._tabs)
        stack.addWidget(self._toolbar)
        stack.addWidget(self._quick_add)
        stack.addWidget(self._filters)
        stack.addWidget(self._todo_splitter, 1)
