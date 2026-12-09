"""Presenters of the Lock page, built together by bootstrap."""

from dataclasses import dataclass

from concentrator.presentation.site_lock.hosts_info_presenter import HostsInfoPresenter
from concentrator.presentation.site_lock.lock_sites_presenter import LockSitesPresenter
from concentrator.presentation.site_lock.lock_status_presenter import LockStatusPresenter
from concentrator.presentation.site_lock.top_sites_presenter import TopSitesPresenter
from concentrator.presentation.site_lock.unlock_presenter import UnlockPresenter


@dataclass(frozen=True, slots=True, kw_only=True)
class LockPresenters:
    """Everything ``LockPage`` and the unlock dialog are wired to.

    Attributes:
        status: State, free time and the three buttons.
        sites: The list of sites.
        hosts: The hosts file.
        top_sites: Most visited sites of Chrome.
        unlock: The unlock question (its dialog is attached with the main window).
    """

    status: LockStatusPresenter
    sites: LockSitesPresenter
    hosts: HostsInfoPresenter
    top_sites: TopSitesPresenter
    unlock: UnlockPresenter
