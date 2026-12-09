"""The Lock page use cases wired on fakes: in-memory store, fake hosts file, manual writer thread."""

from typing import Final

from concentrator.application.common.event_bus import EventBus
from concentrator.application.site_lock.site_lock_commands import SiteLockCommands
from concentrator.application.site_lock.site_lock_defaults import SiteLockDefaults
from concentrator.application.site_lock.site_lock_engine import EngineServices, SiteLockEngine
from concentrator.application.site_lock.site_lock_events import (
    SiteLockChangedEvent,
    SiteLockStatusChangedEvent,
    TopSitesChangedEvent,
)
from concentrator.application.site_lock.site_lock_queries import SiteLockQueries
from concentrator.application.site_lock.top_sites_query import TopSitesQuery
from concentrator.domain.site_lock.site_lock import SiteLock
from concentrator.infrastructure.persistence.store_site_lock import StoreSiteLockReader, StoreSiteLockWriter
from concentrator.infrastructure.persistence.user_data_store import UserDataStore
from tests.fakes.app_config_factory import make_lock_section
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_site_lock import FakeBrowserHistory, FakeHostsFile, ManualWorker
from tests.fakes.recording_error_reporter import RecordingErrorReporter
from tests.fakes.user_data_factory import make_user_data

LOCK_DEFAULTS: Final = SiteLockDefaults.from_section(make_lock_section())
EXIT_TIMEOUT_MS: Final = 30_000


class SiteLockStack:
    """Everything the engine and the top sites need, with the events they publish."""

    def __init__(
        self,
        *,
        blocked: tuple[str, ...] | None = None,
        history: FakeBrowserHistory | None = None,
        defaults: SiteLockDefaults = LOCK_DEFAULTS,
    ) -> None:
        self.clock = FakeClock()
        self.bus = EventBus(RecordingErrorReporter())
        self.store = UserDataStore(self.bus)
        self.store.reset(make_user_data())
        self.hosts = FakeHostsFile(blocked=blocked)
        self.worker = ManualWorker()
        self.history = history or FakeBrowserHistory()
        self.status_events: list[SiteLockStatusChangedEvent] = []
        self.lock_events: list[SiteLockChangedEvent] = []
        self.top_events: list[TopSitesChangedEvent] = []
        self.bus.subscribe(SiteLockStatusChangedEvent, self.status_events.append)
        self.bus.subscribe(SiteLockChangedEvent, self.lock_events.append)
        self.bus.subscribe(TopSitesChangedEvent, self.top_events.append)
        self.queries = SiteLockQueries(StoreSiteLockReader(self.store), defaults)
        self.commands = SiteLockCommands(
            StoreSiteLockReader(self.store), StoreSiteLockWriter(self.store), self.clock, self.bus, defaults.limits
        )
        services = EngineServices(
            hosts=self.hosts,
            worker=self.worker,
            commands=self.commands,
            queries=self.queries,
            clock=self.clock,
            event_bus=self.bus,
        )
        self.engine = SiteLockEngine(services, exit_timeout_ms=EXIT_TIMEOUT_MS)
        self.top_sites = TopSitesQuery(self.history, self.worker, self.clock, self.bus, defaults)

    def ready(self) -> SiteLockStack:
        """Read the hosts file once, as the startup does."""
        self.engine.refresh()
        self.worker.run_all()
        return self

    def site_lock(self) -> SiteLock:
        site_lock = self.store.current().site_lock
        assert site_lock is not None
        return site_lock
