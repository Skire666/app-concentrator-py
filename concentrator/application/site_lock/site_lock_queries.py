"""Read use cases of the Lock page."""

from datetime import datetime

from concentrator.application.ports.site_lock_reader_port import SiteLockReaderPort
from concentrator.application.site_lock.site_lock_defaults import SiteLockDefaults
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_time import FreeTimeLedger, FreeTimeQuota


class SiteLockQueries:
    """The stored list, the free time taken and the bounds of the ini."""

    def __init__(self, reader: SiteLockReaderPort, defaults: SiteLockDefaults) -> None:
        """Create the queries.

        Args:
            reader: Lock reader.
            defaults: Values of the ``[lock]`` section.
        """
        self._reader = reader
        self._defaults = defaults

    @property
    def defaults(self) -> SiteLockDefaults:
        """Values of the ``[lock]`` section."""
        return self._defaults

    @property
    def quota(self) -> FreeTimeQuota:
        """Allowance, window and minimum of the free time."""
        return self._defaults.limits.free_time

    def sites(self) -> BlockedSites:
        """Return the stored list.

        Returns:
            The sites, empty before the data file is complete.
        """
        site_lock = self._reader.read().data
        return BlockedSites() if site_lock is None else site_lock.sites

    def free_time(self) -> FreeTimeLedger:
        """Return the free time taken recently.

        Returns:
            The periods, none before the data file is complete.
        """
        site_lock = self._reader.read().data
        return FreeTimeLedger() if site_lock is None else site_lock.free_time

    def remaining_seconds(self, now: datetime) -> int:
        """Return the free time that can still be taken now.

        Args:
            now: Current instant.

        Returns:
            Whole seconds.
        """
        return self.free_time().remaining_seconds(now, self.quota)

    def cycle_ends_at(self, now: datetime) -> datetime | None:
        """Return when the cycle of free time running now ends, and the whole allowance is back.

        Args:
            now: Current instant.

        Returns:
            ``None`` when no cycle runs.
        """
        return self.free_time().cycle_ends_at(now, self.quota)

    def next_available_at(self, now: datetime) -> datetime | None:
        """Return when a free period can start again.

        Args:
            now: Current instant.

        Returns:
            ``None`` when one can start now.
        """
        return self.free_time().next_available_at(now, self.quota)
