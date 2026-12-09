"""State block of the Lock page: state, free time, outcome and the Lock, Unlock and Free time buttons."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from concentrator.presentation.common.row_tone_enum import RowToneEnum
from concentrator.presentation.site_lock.lock_snapshots import LockStatusSnapshot
from concentrator.ui.support.styles import (
    SECTION_TITLE_STYLE,
    WARNING_PROPERTY,
    WARNING_TEXT_STYLE,
    set_dynamic_property,
)
from concentrator.ui.widgets.snapshot_button import SnapshotButton


def _text_label(parent: QWidget) -> QLabel:
    """A label of plain text that wraps.

    Args:
        parent: Parent widget.

    Returns:
        The label.
    """
    label = QLabel(parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class LockStatusPanel(QWidget):
    """Emits ``action_requested(int)`` for its three buttons."""

    action_requested = Signal(int)

    def __init__(self, spacing_px: int, parent: QWidget | None = None) -> None:
        """Build the panel.

        Args:
            spacing_px: Space between its parts.
            parent: Parent widget.
        """
        super().__init__(parent)
        self._title = _text_label(self)
        self._title.setStyleSheet(SECTION_TITLE_STYLE)
        self._state = _text_label(self)
        self._state.setStyleSheet(SECTION_TITLE_STYLE)
        self._quota = _text_label(self)
        self._message = _text_label(self)
        self._message.setStyleSheet(WARNING_TEXT_STYLE)
        self._lock = SnapshotButton(self)
        self._unlock = SnapshotButton(self)
        self._free = SnapshotButton(self)
        for button in (self._lock, self._unlock, self._free):
            button.action_requested.connect(self.action_requested)
        self._build_layout(spacing_px)

    @property
    def state_label(self) -> QLabel:
        """State line (for tests)."""
        return self._state

    @property
    def quota_label(self) -> QLabel:
        """Free time line (for tests)."""
        return self._quota

    @property
    def message_label(self) -> QLabel:
        """Outcome line (for tests)."""
        return self._message

    @property
    def lock_button(self) -> SnapshotButton:
        """Lock (for tests)."""
        return self._lock

    @property
    def unlock_button(self) -> SnapshotButton:
        """Unlock (for tests)."""
        return self._unlock

    @property
    def free_button(self) -> SnapshotButton:
        """Free time or End free time (for tests)."""
        return self._free

    def render_snapshot(self, snapshot: LockStatusSnapshot) -> None:
        """Show the state block.

        Args:
            snapshot: State block state.
        """
        self.setUpdatesEnabled(False)
        self._title.setText(snapshot.title)
        self._state.setText(snapshot.state)
        self._quota.setText(snapshot.quota)
        self._message.setText(snapshot.message)
        self._message.setVisible(bool(snapshot.message))
        set_dynamic_property(self._message, WARNING_PROPERTY, snapshot.message_tone is not RowToneEnum.NORMAL)
        self._lock.apply(snapshot.lock)
        self._unlock.apply(snapshot.unlock)
        self._free.apply(snapshot.free)
        self.setUpdatesEnabled(True)

    def _build_layout(self, spacing_px: int) -> None:
        """Title, state, free time and outcome, then the buttons.

        Args:
            spacing_px: Space between the parts.
        """
        buttons = QHBoxLayout()
        buttons.addWidget(self._lock)
        buttons.addWidget(self._unlock)
        buttons.addWidget(self._free)
        buttons.addStretch(1)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(spacing_px)
        for label in (self._title, self._state, self._quota, self._message):
            column.addWidget(label)
        column.addLayout(buttons)
