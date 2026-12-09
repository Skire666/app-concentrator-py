"""The Lock page presenters on the site lock fakes, as bootstrap wires them."""

from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.site_lock_events import (
    SiteLockChangedEvent,
    SiteLockStatusChangedEvent,
    TopSitesChangedEvent,
)
from concentrator.application.site_lock.unlock_challenges import UnlockChallenges
from concentrator.application.storage.storage_events import UserDataReplacedEvent
from concentrator.presentation.common.action_gate import ActionGate
from concentrator.presentation.common.date_time_formatter import DateTimeFormatter
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.site_lock.hosts_info_presenter import HostsInfoPresenter
from concentrator.presentation.site_lock.lock_presenters import LockPresenters
from concentrator.presentation.site_lock.lock_sites_presenter import LockSitesPresenter
from concentrator.presentation.site_lock.lock_status_presenter import LockStatusPresenter
from concentrator.presentation.site_lock.lock_texts import LockTexts
from concentrator.presentation.site_lock.top_sites_presenter import TopSitesPresenter
from concentrator.presentation.site_lock.unlock_presenter import UnlockPresenter
from tests.fakes.fake_desktop import FakeClipboard
from tests.fakes.fake_site_lock import FakeBrowserHistory, SequenceRandom
from tests.fakes.site_lock_stack import LOCK_DEFAULTS, SiteLockStack
from tests.fakes.timer_ui_stack import FakeEditorDialog


class LockUiStack:
    """Presenters of the Lock page; the unlock dialog is a ``FakeEditorDialog``."""

    def __init__(
        self,
        translator: TranslatorPort,
        gate: ActionGate,
        renderer: RenderCoordinator,
        *,
        blocked: tuple[str, ...] | None = None,
        history: FakeBrowserHistory | None = None,
    ) -> None:
        self.backend = SiteLockStack(blocked=blocked, history=history)
        backend = self.backend
        formatter = DateTimeFormatter(translator, backend.clock)
        self.random = SequenceRandom(4, 7, 2)
        self.unlock_window = FakeEditorDialog()
        self.unlock = UnlockPresenter(
            translator, gate, renderer, UnlockChallenges(self.random, LOCK_DEFAULTS.challenge)
        )
        self.unlock.attach(self.unlock_window)
        self.sites = LockSitesPresenter(translator, renderer, backend.engine, backend.queries)
        self.status = LockStatusPresenter(
            translator,
            gate,
            renderer,
            engine=backend.engine,
            queries=backend.queries,
            texts=LockTexts(translator, formatter, backend.queries),
            parts=(self.sites, self.unlock),
            clock=backend.clock,
        )
        self.hosts = HostsInfoPresenter(translator, backend.engine, formatter)
        self.clipboard = FakeClipboard()
        self.top_sites = TopSitesPresenter(translator, gate, renderer, backend.top_sites, formatter, self.clipboard)
        backend.bus.subscribe(SiteLockStatusChangedEvent, self.status.on_status_changed)
        backend.bus.subscribe(SiteLockChangedEvent, self.sites.on_site_lock_changed)
        backend.bus.subscribe(TopSitesChangedEvent, self.top_sites.on_top_sites_changed)
        backend.bus.subscribe(UserDataReplacedEvent, backend.engine.on_data_replaced)
        backend.bus.subscribe(UserDataReplacedEvent, self.sites.on_data_replaced)

    def presenters(self) -> LockPresenters:
        return LockPresenters(
            status=self.status, sites=self.sites, hosts=self.hosts, top_sites=self.top_sites, unlock=self.unlock
        )
