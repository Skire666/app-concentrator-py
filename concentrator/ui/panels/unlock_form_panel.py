"""Fields of the unlock dialog: the numbers to add and the answer."""

from typing import Final

from PySide6.QtCore import QRegularExpression, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QFont, QRegularExpressionValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from concentrator.presentation.site_lock.lock_snapshots import UnlockSnapshot
from concentrator.ui.support.mnemonics import bind_caption, set_caption
from concentrator.ui.support.styles import INVALID_INPUT_STYLE, INVALID_PROPERTY, set_dynamic_property
from concentrator.ui.widgets.field_error_label import FieldErrorLabel
from concentrator.ui.widgets.snapshot_button import SnapshotButton

ANSWER_PATTERN: Final = r"\d{0,4}"
QUESTION_FONT_SCALE: Final = 2.0


class UnlockFormPanel(QWidget):
    """Exposes ``answer_edited`` and ``action_requested(int)``; Enter confirms the answer."""

    answer_edited = Signal(str)
    action_requested = Signal(int)

    def __init__(self, spacing_px: int, parent: QWidget | None = None) -> None:
        """Build the fields.

        Args:
            spacing_px: ``ui.dialog_spacing_px``.
            parent: Parent widget.
        """
        super().__init__(parent)
        self.setStyleSheet(INVALID_INPUT_STYLE)
        self._explanation = QLabel(self)
        self._explanation.setTextFormat(Qt.TextFormat.PlainText)
        self._question = self._question_label()
        self._caption = QLabel(self)
        self._answer = QLineEdit(self)
        self._answer.setValidator(QRegularExpressionValidator(QRegularExpression(ANSWER_PATTERN), self._answer))
        self._error = FieldErrorLabel(self)
        self._confirm = SnapshotButton(self)
        self._confirm.setDefault(True)
        self._cancel = SnapshotButton(self)
        bind_caption(self._caption, self._answer)
        self._answer.textEdited.connect(self.answer_edited)
        self._confirm.action_requested.connect(self.action_requested)
        self._cancel.action_requested.connect(self.action_requested)
        self._build_layout(spacing_px)

    @property
    def question_label(self) -> QLabel:
        """The numbers to add (for tests)."""
        return self._question

    @property
    def answer_input(self) -> QLineEdit:
        """Answer field (for tests)."""
        return self._answer

    @property
    def error_label(self) -> FieldErrorLabel:
        """Inline error (for tests)."""
        return self._error

    @property
    def confirm_button(self) -> SnapshotButton:
        """Unlock (for tests)."""
        return self._confirm

    @property
    def cancel_button(self) -> SnapshotButton:
        """Cancel (for tests)."""
        return self._cancel

    def render_snapshot(self, snapshot: UnlockSnapshot) -> None:
        """Show the question; the answer field keeps the cursor of the user.

        Args:
            snapshot: Dialog state.
        """
        self.setUpdatesEnabled(False)
        self._explanation.setText(snapshot.explanation)
        self._question.setText(snapshot.question)
        set_caption(self._caption, snapshot.answer_label)
        if self._answer.text() != snapshot.answer:
            blocker = QSignalBlocker(self._answer)
            self._answer.setText(snapshot.answer)
            blocker.unblock()
        set_dynamic_property(self._answer, INVALID_PROPERTY, bool(snapshot.error))
        self._error.set_error(snapshot.error)
        self._confirm.apply(snapshot.confirm)
        self._cancel.apply(snapshot.cancel)
        self.setUpdatesEnabled(True)

    def _question_label(self) -> QLabel:
        """The numbers to add, large and bold.

        Returns:
            The label.
        """
        label = QLabel(self)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont(label.font())
        font.setPointSizeF(font.pointSizeF() * QUESTION_FONT_SCALE)
        font.setBold(True)
        label.setFont(font)
        return label

    def _build_layout(self, spacing_px: int) -> None:
        """Explanation, question, answer row, error, then the buttons.

        Args:
            spacing_px: Space between the parts.
        """
        answer = QHBoxLayout()
        answer.addWidget(self._caption)
        answer.addWidget(self._answer, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._cancel)
        buttons.addWidget(self._confirm)
        column = QVBoxLayout(self)
        column.setSpacing(spacing_px)
        column.addWidget(self._explanation)
        column.addWidget(self._question)
        column.addLayout(answer)
        column.addWidget(self._error)
        column.addLayout(buttons)
