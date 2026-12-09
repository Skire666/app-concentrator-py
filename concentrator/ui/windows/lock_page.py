"""Lock page: blocks the sites of a list through the Windows hosts file (ADR-048).

A grid of two rows: the state and its buttons beside the hosts file, then the list of sites beside the sites
most visited in Chrome. Tab follows the reading order: the buttons, the list, the table, "Read Chrome history".
"""

from typing import Final

from PySide6.QtWidgets import QGridLayout, QWidget

from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.site_lock.lock_presenters import LockPresenters
from concentrator.ui.panels.blocked_sites_panel import BlockedSitesPanel
from concentrator.ui.panels.hosts_info_panel import HostsInfoPanel
from concentrator.ui.panels.lock_status_panel import LockStatusPanel
from concentrator.ui.panels.top_sites_panel import TopSitesPanel

LEFT: Final = 0
RIGHT: Final = 1
TOP: Final = 0
BOTTOM: Final = 1


class LockPage(QWidget):
    """Two columns of equal width; the list and the table take the free height."""

    def __init__(self, spacing_px: int, parent: QWidget | None = None) -> None:
        """Build the page.

        Args:
            spacing_px: Space between the parts.
            parent: Parent widget.
        """
        super().__init__(parent)
        self._status = LockStatusPanel(spacing_px, self)
        self._sites = BlockedSitesPanel(self)
        self._hosts = HostsInfoPanel(self)
        self._top_sites = TopSitesPanel(self)
        grid = QGridLayout(self)
        grid.setVerticalSpacing(spacing_px)
        grid.setHorizontalSpacing(spacing_px * 2)
        grid.addWidget(self._status, TOP, LEFT)
        grid.addWidget(self._hosts, TOP, RIGHT)
        grid.addWidget(self._sites, BOTTOM, LEFT)
        grid.addWidget(self._top_sites, BOTTOM, RIGHT)
        grid.setRowStretch(BOTTOM, 1)
        grid.setColumnStretch(LEFT, 1)
        grid.setColumnStretch(RIGHT, 1)

    @property
    def status_panel(self) -> LockStatusPanel:
        """State, free time and buttons."""
        return self._status

    @property
    def sites_panel(self) -> BlockedSitesPanel:
        """The list of sites."""
        return self._sites

    @property
    def hosts_panel(self) -> HostsInfoPanel:
        """The hosts file."""
        return self._hosts

    @property
    def top_sites_panel(self) -> TopSitesPanel:
        """Most visited sites of Chrome."""
        return self._top_sites

    def connect_presenters(self, presenters: LockPresenters, renderer: RenderCoordinator) -> None:
        """Connect the panels to their presenters and register their render sections.

        Args:
            presenters: Presenters of the page.
            renderer: Render coordinator.
        """
        self._status.action_requested.connect(presenters.status.on_action_requested)
        self._sites.text_edited.connect(presenters.sites.on_text_edited)
        self._top_sites.action_requested.connect(presenters.top_sites.on_action_requested)
        self._top_sites.copy_requested.connect(presenters.top_sites.on_copy_requested)
        renderer.register(RenderSectionEnum.LOCK_STATUS, presenters.status.build_snapshot, self._status.render_snapshot)
        renderer.register(RenderSectionEnum.LOCK_SITES, presenters.sites.build_snapshot, self._sites.render_snapshot)
        renderer.register(RenderSectionEnum.LOCK_HOSTS, presenters.hosts.build_snapshot, self._hosts.render_snapshot)
        renderer.register(
            RenderSectionEnum.LOCK_TOP_SITES, presenters.top_sites.build_snapshot, self._top_sites.render_snapshot
        )
