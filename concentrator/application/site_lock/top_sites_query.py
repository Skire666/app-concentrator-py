"""Most visited sites of the last hours in Chrome, read on demand on the writer thread."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from concentrator.application.common.event_bus import EventBus
from concentrator.application.ports.background_worker_port import BackgroundWorkerPort
from concentrator.application.ports.browser_history_port import BrowserHistoryPort
from concentrator.application.ports.clock_port import ClockPort
from concentrator.application.site_lock.site_lock_defaults import SiteLockDefaults
from concentrator.application.site_lock.site_lock_events import TopSitesChangedEvent
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_usage import SiteUsage, SiteUsageRanking, UrlVisits

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class TopSitesView:
    """The last reading.

    Attributes:
        sites: Most visited sites, most visited first (empty before the first reading).
        read_at: When they were read.
        busy: Whether a reading runs.
        outcome: Outcome of the last reading.
    """

    sites: tuple[SiteUsage, ...]
    read_at: datetime | None
    busy: bool
    outcome: ValidationResult


class TopSitesQuery:
    """Reads the browser history and ranks the sites; nothing is stored or logged about them."""

    def __init__(
        self,
        history: BrowserHistoryPort,
        worker: BackgroundWorkerPort,
        clock: ClockPort,
        event_bus: EventBus,
        defaults: SiteLockDefaults,
    ) -> None:
        """Create the query.

        Args:
            history: Browser history.
            worker: The writer thread (the history is copied before reading).
            clock: Start of the period.
            event_bus: Receives ``TopSitesChangedEvent``.
            defaults: Period and number of sites (``[lock]``).
        """
        self._history = history
        self._worker = worker
        self._clock = clock
        self._event_bus = event_bus
        self._defaults = defaults
        self._view = TopSitesView(sites=(), read_at=None, busy=False, outcome=ValidationResult.success())

    @property
    def defaults(self) -> SiteLockDefaults:
        """Values of the ``[lock]`` section."""
        return self._defaults

    def view(self) -> TopSitesView:
        """Describe the last reading.

        Returns:
            The view.
        """
        return self._view

    def read(self) -> ValidationResult:
        """Read the history of the last ``lock.history_hours``.

        Returns:
            Success, or skipped while a reading runs; the reading ends later.
        """
        if self._view.busy:
            return ValidationResult.skipped()
        since = self._clock.now_utc() - timedelta(seconds=self._defaults.history_seconds)
        self._set(busy=True, outcome=self._view.outcome)
        failed: DataResult[tuple[UrlVisits, ...]] = DataResult.fail(
            ValidationResult.failure(ErrorCodeEnum.LOCK_HISTORY_UNREADABLE)
        )
        self._worker.submit(lambda: self._history.visits_since(since), failed, self._finish)
        return ValidationResult.success()

    def _finish(self, result: DataResult[tuple[UrlVisits, ...]]) -> None:
        """Rank the visits (main thread).

        Args:
            result: Visits per address, or the failure.
        """
        if result.data is None:
            _logger.warning("Most visited sites not read: %s", [code.name for code in result.validation.error_codes])
            self._set(busy=False, outcome=result.validation)
            return
        sites = SiteUsageRanking.rank(result.data, self._defaults.top_sites_count)
        self._view = TopSitesView(sites=sites, read_at=self._clock.now_utc(), busy=False, outcome=result.validation)
        self._event_bus.publish(TopSitesChangedEvent())

    def _set(self, *, busy: bool, outcome: ValidationResult) -> None:
        """Change the busy state and the outcome, keeping the sites.

        Args:
            busy: Whether a reading runs.
            outcome: Outcome to show.
        """
        view = self._view
        self._view = TopSitesView(sites=view.sites, read_at=view.read_at, busy=busy, outcome=outcome)
        self._event_bus.publish(TopSitesChangedEvent())
