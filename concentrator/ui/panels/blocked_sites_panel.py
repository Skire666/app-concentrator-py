"""The list of sites of the Lock page: one site per line, read-only while the sites are blocked."""

from typing import Final

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from concentrator.presentation.site_lock.lock_snapshots import LockSitesSnapshot
from concentrator.ui.support.mnemonics import bind_caption, set_caption
from concentrator.ui.support.styles import INVALID_INPUT_STYLE, INVALID_PROPERTY, set_dynamic_property
from concentrator.ui.widgets.field_error_label import FieldErrorLabel

LINE_BREAK: Final = "\n"


class BlockedSitesPanel(QWidget):
    """Emits ``text_edited(str)`` with the whole list each time the user types."""

    text_edited = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the panel.

        Args:
            parent: Parent widget.
        """
        super().__init__(parent)
        self.setStyleSheet(INVALID_INPUT_STYLE)
        self._caption = QLabel(self)
        self._edit = QPlainTextEdit(self)
        self._edit.setTabChangesFocus(True)
        self._edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._hint = QLabel(self)
        self._hint.setTextFormat(Qt.TextFormat.PlainText)
        self._errors = FieldErrorLabel(self)
        bind_caption(self._caption, self._edit)
        self._edit.textChanged.connect(self._emit_text)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self._caption)
        column.addWidget(self._edit, 1)
        column.addWidget(self._hint)
        column.addWidget(self._errors)

    @property
    def editor(self) -> QPlainTextEdit:
        """The list (for tests)."""
        return self._edit

    @property
    def hint_label(self) -> QLabel:
        """Why the list is read-only (for tests)."""
        return self._hint

    @property
    def errors_label(self) -> FieldErrorLabel:
        """Problems of the list (for tests)."""
        return self._errors

    def render_snapshot(self, snapshot: LockSitesSnapshot) -> None:
        """Show the list without moving the cursor of the user.

        Args:
            snapshot: List state.
        """
        self.setUpdatesEnabled(False)
        set_caption(self._caption, snapshot.caption)
        if self._edit.toPlainText() != snapshot.text:
            blocker = QSignalBlocker(self._edit)
            self._edit.setPlainText(snapshot.text)
            blocker.unblock()
        self._edit.setPlaceholderText(snapshot.placeholder)
        self._edit.setReadOnly(snapshot.read_only)
        self._hint.setText(snapshot.hint)
        self._hint.setVisible(bool(snapshot.hint))
        set_dynamic_property(self._edit, INVALID_PROPERTY, bool(snapshot.errors))
        self._errors.set_error(LINE_BREAK.join(snapshot.errors))
        self.setUpdatesEnabled(True)

    def _emit_text(self) -> None:
        """Send the whole list after a change typed by the user."""
        self.text_edited.emit(self._edit.toPlainText())
