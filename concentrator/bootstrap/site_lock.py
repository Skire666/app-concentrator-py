"""Wiring of the Lock page: hosts file, elevated helper, Chrome history, engine and presenters (ADR-048)."""

from collections.abc import Callable
from dataclasses import dataclass

from concentrator.application.common.app_config import AppConfig
from concentrator.application.common.event_bus import EventBus
from concentrator.application.ports.hosts_file_port import HostsFilePort
from concentrator.application.ports.translator_port import TranslatorPort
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
from concentrator.application.site_lock.unlock_challenges import UnlockChallenges
from concentrator.application.storage.storage_events import UserDataReplacedEvent
from concentrator.bootstrap.core import Core
from concentrator.bootstrap.storage import Storage
from concentrator.infrastructure.browser.chrome_history_reader import ChromeHistoryReader
from concentrator.infrastructure.hosts.elevated_hosts_file import (
    ElevatedHostsFile,
    HelperCommand,
    HelperSettings,
    UnavailableHostsFile,
)
from concentrator.infrastructure.hosts.hosts_file_editor import HostsFileEditor, ReplaceRetry
from concentrator.infrastructure.hosts.system_hosts_path import system_hosts_path
from concentrator.infrastructure.persistence.store_site_lock import StoreSiteLockReader, StoreSiteLockWriter
from concentrator.infrastructure.system.app_paths import AppPaths
from concentrator.infrastructure.system.secrets_random import SecretsRandomNumbers
from concentrator.infrastructure.system.windows_elevation import ShellElevatedLauncher
from concentrator.presentation.common.date_time_formatter import DateTimeFormatter
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.shell.shell_presenter import ShellPresenter
from concentrator.presentation.site_lock.hosts_info_presenter import HostsInfoPresenter
from concentrator.presentation.site_lock.lock_presenters import LockPresenters
from concentrator.presentation.site_lock.lock_sites_presenter import LockSitesPresenter
from concentrator.presentation.site_lock.lock_status_presenter import LockStatusPresenter
from concentrator.presentation.site_lock.lock_texts import LockTexts
from concentrator.presentation.site_lock.top_sites_presenter import TopSitesPresenter
from concentrator.presentation.site_lock.unlock_presenter import UnlockPresenter
from concentrator.presentation.storage.shutdown_presenter import ShutdownPresenter
from concentrator.ui.support.modal_host import DialogRunner
from concentrator.ui.support.qt_clipboard import QtClipboard
from concentrator.ui.windows.unlock_dialog import UnlockWindow


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteLockServices:
    """The Lock page, kept alive by the shell.

    Attributes:
        engine: Lock engine (registered on the ticker, refreshed at start, asked to relock on quit).
        top_sites: Most visited sites.
        presenters: Presenters of the page and of the unlock dialog.
    """

    engine: SiteLockEngine
    top_sites: TopSitesQuery
    presenters: LockPresenters

    def tick_handlers(self) -> tuple[Callable[[], None], ...]:
        """Handlers of the heartbeat: the end of the free time, then the countdown.

        Returns:
            The handlers, in order.
        """
        return self.engine.tick, self.presenters.status.on_tick

    def connect_shell(self, shell: ShellPresenter, shutdown: ShutdownPresenter) -> None:
        """Read the hosts file when the page is shown, and block the sites again when Concentrator quits.

        Args:
            shell: Module bar presenter.
            shutdown: Quit question and flush.
        """
        shell.add_page_listener(self.presenters.status.on_page_changed)
        shutdown.run_before_close(self.engine.relock_before_exit)


def _hosts_file(config: AppConfig, paths: AppPaths) -> HostsFilePort:
    """Create the hosts file adapter: read directly, changed by the helper started elevated.

    Args:
        config: Loaded configuration (``[storage]`` retries, ``[lock]`` timeout, exchange folder).
        paths: Application paths (folder of the helper).

    Returns:
        The adapter, or a stand-in reporting why the hosts file is unknown.
    """
    location = system_hosts_path()
    if location.data is None:
        return UnavailableHostsFile(location.validation)
    retry = ReplaceRetry(count=config.storage.replace_retry_count, delay_ms=config.storage.replace_retry_delay_ms)
    settings = HelperSettings(
        exchange_dir=config.paths.lock_exchange_dir, retry=retry, timeout_ms=config.lock.helper_timeout_ms
    )
    return ElevatedHostsFile(
        HostsFileEditor(location.data, retry),
        HelperCommand.for_runtime(paths.app_dir),
        ShellElevatedLauncher(),
        settings,
    )


def build_site_lock(
    config: AppConfig, paths: AppPaths, translator: TranslatorPort, *, core: Core, storage: Storage
) -> SiteLockServices:
    """Create the Lock page once the data file is open.

    Args:
        config: Loaded configuration.
        paths: Application paths.
        translator: Current-language translator.
        core: Main-thread services.
        storage: Store and writer thread.

    Returns:
        The services, subscribed to their events.
    """
    defaults = SiteLockDefaults.from_section(config.lock)
    reader = StoreSiteLockReader(storage.store)
    queries = SiteLockQueries(reader, defaults)
    commands = SiteLockCommands(reader, StoreSiteLockWriter(storage.store), core.clock, core.event_bus, defaults.limits)
    services = EngineServices(
        hosts=_hosts_file(config, paths),
        worker=storage.writer,
        commands=commands,
        queries=queries,
        clock=core.clock,
        event_bus=core.event_bus,
    )
    engine = SiteLockEngine(services, exit_timeout_ms=config.lock.helper_timeout_ms)
    history = ChromeHistoryReader(config.paths.chrome_history_file)
    top_sites = TopSitesQuery(history, storage.writer, core.clock, core.event_bus, defaults)
    presenters = _presenters(translator, core, (engine, queries, top_sites), defaults)
    _subscribe(core.event_bus, engine, presenters)
    return SiteLockServices(engine=engine, top_sites=top_sites, presenters=presenters)


def _presenters(
    translator: TranslatorPort,
    core: Core,
    sources: tuple[SiteLockEngine, SiteLockQueries, TopSitesQuery],
    defaults: SiteLockDefaults,
) -> LockPresenters:
    """Create the presenters of the page and of the unlock dialog.

    Args:
        translator: Current-language translator.
        core: Main-thread services.
        sources: Engine, stored values and most visited sites.
        defaults: Shape of the unlock question.

    Returns:
        The presenters.
    """
    engine, queries, top_sites = sources
    formatter = DateTimeFormatter(translator, core.clock)
    challenges = UnlockChallenges(SecretsRandomNumbers(), defaults.challenge)
    unlock = UnlockPresenter(translator, core.gate, core.renderer, challenges)
    sites = LockSitesPresenter(translator, core.renderer, engine, queries)
    status = LockStatusPresenter(
        translator,
        core.gate,
        core.renderer,
        engine=engine,
        queries=queries,
        texts=LockTexts(translator, formatter, queries),
        parts=(sites, unlock),
        clock=core.clock,
    )
    return LockPresenters(
        status=status,
        sites=sites,
        hosts=HostsInfoPresenter(translator, engine, formatter),
        top_sites=TopSitesPresenter(translator, core.gate, core.renderer, top_sites, formatter, QtClipboard()),
        unlock=unlock,
    )


def attach_lock_dialog(
    presenters: LockPresenters, runner: DialogRunner, renderer: RenderCoordinator, spacing_px: int
) -> None:
    """Give the unlock presenter its dialog, run over the main window (ADR-036).

    Args:
        presenters: Presenters of the Lock page.
        runner: The main window's modal host.
        renderer: Render coordinator.
        spacing_px: ``ui.dialog_spacing_px``.
    """
    unlock = presenters.unlock
    unlock.attach(UnlockWindow(unlock, renderer, runner, spacing_px))


def _subscribe(event_bus: EventBus, engine: SiteLockEngine, presenters: LockPresenters) -> None:
    """Let the page follow the engine, the stored list, the top sites and the data file.

    Args:
        event_bus: Cross-feature event bus.
        engine: Ends the free time when another data file opens.
        presenters: Presenters of the page.
    """
    event_bus.subscribe(SiteLockStatusChangedEvent, presenters.status.on_status_changed)
    event_bus.subscribe(SiteLockChangedEvent, presenters.sites.on_site_lock_changed)
    event_bus.subscribe(TopSitesChangedEvent, presenters.top_sites.on_top_sites_changed)
    event_bus.subscribe(UserDataReplacedEvent, engine.on_data_replaced)
    event_bus.subscribe(UserDataReplacedEvent, presenters.sites.on_data_replaced)
