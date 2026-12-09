"""Clock page: the timer, the favorites and the special options in a centered column (ADR-047)."""

from typing import override

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.timer.chime_presenter import ChimePresenter
from concentrator.presentation.timer.presets_presenter import PresetsPresenter
from concentrator.presentation.timer.timer_layout import TimerLayout
from concentrator.presentation.timer.timer_presenter import TimerPresenter
from concentrator.ui.panels.presets_panel import PresetsPanel
from concentrator.ui.panels.special_options_panel import SpecialOptionsPanel
from concentrator.ui.panels.timer_panel import TimerPanel


class _Column(QWidget):
    """Never wider than its preferred width, never narrower than its content; as tall as its content needs."""

    def __init__(self, width_px: int, parent: QWidget) -> None:
        super().__init__(parent)
        self._width_px = width_px
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)

    @override
    def sizeHint(self) -> QSize:
        """Return the ini width, or the minimum width of the content when it is wider, at the natural height.

        Returns:
            The preferred size.
        """
        return QSize(max(self._width_px, self.minimumSizeHint().width()), super().sizeHint().height())


class ClockPage(QWidget):
    """Timer, favorites and special options at the top, in a column centered on the page.

    The column is ``ui.clock_page_width_px`` wide, or wider when its content needs it, and narrows with the
    page down to what its content needs; the free height stays below it.
    """

    def __init__(self, layout: TimerLayout, parent: QWidget | None = None) -> None:
        """Build the page.

        Args:
            layout: Font of the timer digits, spacing of the favorites and width of the column.
            parent: Parent widget.
        """
        super().__init__(parent)
        self._column = _Column(layout.page_width_px, self)
        self._timer = TimerPanel(layout, self._column)
        self._presets = PresetsPanel(layout, self._column)
        self._options = SpecialOptionsPanel(self._column)
        self._build_column(layout.spacing_px)
        self._build_page()

    @property
    def timer_panel(self) -> TimerPanel:
        """Timer at the top of the column."""
        return self._timer

    @property
    def presets_panel(self) -> PresetsPanel:
        """Favorites, below the timer."""
        return self._presets

    @property
    def special_options_panel(self) -> SpecialOptionsPanel:
        """Special options at the bottom of the column."""
        return self._options

    @property
    def column(self) -> QWidget:
        """Centered column holding the three panels (for tests)."""
        return self._column

    def connect_presenters(
        self, timer: TimerPresenter, presets: PresetsPresenter, chime: ChimePresenter, renderer: RenderCoordinator
    ) -> None:
        """Connect the panels to their presenters and register their render sections.

        Args:
            timer: Presenter of the timer.
            presets: Presenter of the favorites.
            chime: Presenter of the special options.
            renderer: Render coordinator.
        """
        self._timer.action_requested.connect(timer.on_action_requested)
        self._presets.action_requested.connect(presets.on_action_requested)
        self._presets.preset_action_requested.connect(presets.on_preset_action_requested)
        self._options.action_requested.connect(chime.on_action_requested)
        renderer.register(RenderSectionEnum.TIMER, timer.build_snapshot, self._timer.render_snapshot)
        renderer.register(RenderSectionEnum.PRESETS, presets.build_snapshot, self._presets.render_snapshot)
        renderer.register(RenderSectionEnum.SPECIAL_OPTIONS, chime.build_snapshot, self._options.render_snapshot)

    def _build_column(self, spacing_px: int) -> None:
        """Timer, favorites and special options, top to bottom.

        Args:
            spacing_px: Space between its parts.
        """
        stack = QVBoxLayout(self._column)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(spacing_px)
        stack.addWidget(self._timer)
        stack.addWidget(self._presets)
        stack.addWidget(self._options)

    def _build_page(self) -> None:
        """The column centered horizontally at the top; the free height stays below it."""
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self._column)
        row.addStretch()
        page = QVBoxLayout(self)
        page.addLayout(row)
        page.addStretch(1)
