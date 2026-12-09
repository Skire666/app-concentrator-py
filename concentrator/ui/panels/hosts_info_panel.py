"""The hosts file block of the Lock page: path, last change, lock and copy."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout, QWidget

from concentrator.presentation.site_lock.lock_snapshots import HostsInfoSnapshot
from concentrator.ui.support.styles import SECTION_TITLE_STYLE


def _plain_label(parent: QWidget, *, selectable: bool) -> QLabel:
    """A label of plain text.

    Args:
        parent: Parent widget.
        selectable: Whether the mouse can select its text (paths).

    Returns:
        The label.
    """
    label = QLabel(parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    if selectable:
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class HostsInfoPanel(QWidget):
    """One line per snapshot row; shows only, emits nothing."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the panel.

        Args:
            parent: Parent widget.
        """
        super().__init__(parent)
        self._title = _plain_label(self, selectable=False)
        self._title.setStyleSheet(SECTION_TITLE_STYLE)
        self._form = QFormLayout()
        self._rows: list[tuple[QLabel, QLabel]] = []
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self._title)
        column.addLayout(self._form)

    @property
    def values(self) -> tuple[str, ...]:
        """Values shown, in order (for tests)."""
        return tuple(value.text() for _, value in self._rows)

    def render_snapshot(self, snapshot: HostsInfoSnapshot) -> None:
        """Show the hosts file.

        Args:
            snapshot: Hosts file state.
        """
        self.setUpdatesEnabled(False)
        self._title.setText(snapshot.title)
        while len(self._rows) < len(snapshot.rows):
            row = (_plain_label(self, selectable=False), _plain_label(self, selectable=True))
            self._form.addRow(*row)
            self._rows.append(row)
        for (label, value), (label_text, value_text) in zip(self._rows, snapshot.rows, strict=False):
            label.setText(label_text)
            value.setText(value_text)
        self.setUpdatesEnabled(True)
