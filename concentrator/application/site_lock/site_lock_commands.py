"""Write use cases of the Lock page: the list of sites and the periods of free time."""

import logging
from collections.abc import Iterable
from datetime import datetime

from concentrator.application.common.event_bus import EventBus
from concentrator.application.ports.clock_port import ClockPort
from concentrator.application.ports.site_lock_reader_port import SiteLockReaderPort
from concentrator.application.ports.site_lock_writer_port import SiteLockWriterPort
from concentrator.application.site_lock.site_lock_events import SiteLockChangedEvent
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.site_lock import SiteLock
from concentrator.domain.site_lock.site_lock_rules import SiteLockLimits, SiteLockRules

_logger = logging.getLogger(__name__)


class SiteLockCommands:
    """Store the list when the user locks, and record the free time taken."""

    def __init__(
        self,
        reader: SiteLockReaderPort,
        writer: SiteLockWriterPort,
        clock: ClockPort,
        event_bus: EventBus,
        limits: SiteLockLimits,
    ) -> None:
        """Create the use cases.

        Args:
            reader: Lock reader.
            writer: Lock writer.
            clock: Change instants.
            event_bus: Receives ``SiteLockChangedEvent``.
            limits: Bounds from the ini.
        """
        self._reader = reader
        self._writer = writer
        self._clock = clock
        self._event_bus = event_bus
        self._limits = limits

    def set_sites(self, lines: Iterable[str]) -> DataResult[SiteLock]:
        """Validate and store the list typed by the user (duplicates are kept once).

        Args:
            lines: Lines of the list.

        Returns:
            The stored lock with the duplicate warnings, or the read or rule failure (fields ``sites.<index>``).
        """
        current = self._reader.read()
        if current.data is None:
            return current
        sites = BlockedSites.from_lines(lines)
        validation = SiteLockRules.validate_sites(sites, self._limits.max_sites)
        if validation.is_failure:
            return DataResult.fail(validation)
        unique = sites.deduplicated()
        if unique == current.data.sites:
            return DataResult.ok(current.data, validation)
        _logger.info("Site list stored: %d sites", len(unique))
        stored = self._store(current.data.with_sites(unique, self._clock.now_utc()))
        if stored.data is None:
            return stored
        return DataResult.ok(stored.data, validation)

    def start_free_period(self, started_at: datetime, ends_at: datetime) -> ValidationResult:
        """Record a period of free time that just started, with its planned end; older periods are forgotten.

        Args:
            started_at: When the sites were unblocked.
            ends_at: Planned end (the sites are blocked again then).

        Returns:
            Success, or the read or write failure.
        """
        current = self._reader.read()
        if current.data is None:
            return current.validation
        quota = self._limits.free_time
        period = FreePeriod(started_at=started_at, ended_at=ends_at)
        free_time = current.data.free_time.pruned(started_at, quota).with_period(period)
        return self._store(current.data.with_free_time(free_time, self._clock.now_utc())).validation

    def end_free_period(self, ended_at: datetime) -> ValidationResult:
        """Record when the sites were blocked again, early or late.

        Args:
            ended_at: Instant the block was back in the hosts file.

        Returns:
            Success, or the read or write failure.
        """
        current = self._reader.read()
        if current.data is None:
            return current.validation
        free_time = current.data.free_time.with_last_end(ended_at)
        if free_time == current.data.free_time:
            return ValidationResult.success()
        return self._store(current.data.with_free_time(free_time, self._clock.now_utc())).validation

    def _store(self, site_lock: SiteLock) -> DataResult[SiteLock]:
        """Write the lock and publish the change.

        Args:
            site_lock: Changed lock.

        Returns:
            The writer result.
        """
        written = self._writer.update(site_lock)
        if written.data is not None:
            self._event_bus.publish(SiteLockChangedEvent(site_lock=written.data))
        return written
