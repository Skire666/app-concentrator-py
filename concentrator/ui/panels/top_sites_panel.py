"""Most visited sites block of the Lock page: the sites with a "Copy" button each, then "Read Chrome history"."""

from functools import partial
from typing import Final

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTableView, QVBoxLayout, QWidget

from concentrator.presentation.common.row_tone_enum import RowToneEnum
from concentrator.presentation.site_lock.lock_snapshots import TopSitesSnapshot
from concentrator.ui.support.focus_order import insert_before
from concentrator.ui.support.styles import (
    SECTION_TITLE_STYLE,
    WARNING_PROPERTY,
    WARNING_TEXT_STYLE,
    set_dynamic_property,
)
from concentrator.ui.widgets.snapshot_button import SnapshotButton
from concentrator.ui.widgets.snapshot_table_model import SnapshotTableModel

SITE_COLUMN: Final = 1
COPY_COLUMN: Final = 3


class TopSitesPanel(QWidget):
    """Emits ``action_requested(int)`` for "Read Chrome history" and ``copy_requested(str)`` with the site of a row."""

    action_requested = Signal(int)
    copy_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the panel.

        Args:
            parent: Parent widget.
        """
        super().__init__(parent)
        self._title = QLabel(self)
        self._title.setTextFormat(Qt.TextFormat.PlainText)
        self._title.setStyleSheet(SECTION_TITLE_STYLE)
        self._read = SnapshotButton(self)
        self._read.action_requested.connect(self.action_requested)
        self._caption = QLabel(self)
        self._caption.setTextFormat(Qt.TextFormat.PlainText)
        self._caption.setWordWrap(True)
        self._caption.setStyleSheet(WARNING_TEXT_STYLE)
        self._model = SnapshotTableModel(self)
        self._row_keys: tuple[str, ...] = ()
        self._table = QTableView(self)
        self._configure_table()
        QWidget.setTabOrder(self._table, self._read)
        footer = QHBoxLayout()
        footer.addWidget(self._caption, 1)
        footer.addWidget(self._read)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self._title)
        column.addWidget(self._table, 1)
        column.addLayout(footer)

    @property
    def read_button(self) -> SnapshotButton:
        """Read Chrome history (for tests)."""
        return self._read

    @property
    def caption_label(self) -> QLabel:
        """When the sites were read (for tests)."""
        return self._caption

    @property
    def model(self) -> SnapshotTableModel:
        """Rows of the table (for tests)."""
        return self._model

    @property
    def table(self) -> QTableView:
        """The table (for tests)."""
        return self._table

    def copy_button(self, row: int) -> SnapshotButton | None:
        """Return the "Copy" button of a row (for tests).

        Args:
            row: Row index.

        Returns:
            The button, ``None`` when the row has none.
        """
        widget = self._table.indexWidget(self._model.index(row, COPY_COLUMN))
        return widget if isinstance(widget, SnapshotButton) else None

    def render_snapshot(self, snapshot: TopSitesSnapshot) -> None:
        """Show the most visited sites.

        Args:
            snapshot: Block state.
        """
        self.setUpdatesEnabled(False)
        self._title.setText(snapshot.title)
        self._read.apply(snapshot.read)
        self._caption.setText(snapshot.caption)
        self._caption.setVisible(bool(snapshot.caption))
        set_dynamic_property(self._caption, WARNING_PROPERTY, snapshot.caption_tone is RowToneEnum.ERROR)
        self._model.set_columns(snapshot.table.columns)
        self._model.set_rows(snapshot.table.rows)
        header = self._table.horizontalHeader()
        if header.count() > SITE_COLUMN:
            header.setSectionResizeMode(SITE_COLUMN, QHeaderView.ResizeMode.Stretch)
        self._row_keys = tuple(str(row.key) for row in snapshot.table.rows)
        self._apply_copy_buttons(snapshot)
        self._table.setAccessibleName(snapshot.title)
        self.setUpdatesEnabled(True)

    def _apply_copy_buttons(self, snapshot: TopSitesSnapshot) -> None:
        """Give each row its "Copy" button; buttons created now take their Tab place before "Read Chrome history".

        Args:
            snapshot: Block state (one button snapshot per row).
        """
        created: list[SnapshotButton] = []
        for row, button_snapshot in enumerate(snapshot.copy_buttons):
            button = self.copy_button(row)
            if button is None:
                button = SnapshotButton(self._table)
                button.clicked.connect(partial(self._emit_copy, row))
                self._table.setIndexWidget(self._model.index(row, COPY_COLUMN), button)
                created.append(button)
            button.apply(button_snapshot)
        if created:
            insert_before(self._read, created)
            self._table.horizontalHeader().resizeSection(COPY_COLUMN, created[0].sizeHint().width())

    def _emit_copy(self, row: int) -> None:
        """Send the site of a row.

        Args:
            row: Row whose button was clicked.
        """
        if row < len(self._row_keys):
            self.copy_requested.emit(self._row_keys[row])

    def _configure_table(self) -> None:
        """Read-only rows, no sorting; the site column takes the free width."""
        table = self._table
        table.setModel(self._model)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setTabKeyNavigation(False)
        table.verticalHeader().setVisible(False)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(False)
