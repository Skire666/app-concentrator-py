"""Persisted site lock (singleton aggregate): the list of sites and the free time taken."""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import NewType, Self

from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_time import FreeTimeLedger

SiteLockId = NewType("SiteLockId", str)


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteLock:
    """The ``[site_lock]`` section of the user data file.

    Whether the sites are blocked now is not stored: the hosts file tells (ADR-048).

    Attributes:
        id: UUIDv7 identifying the lock.
        created_at: Creation instant, timezone-aware UTC.
        updated_at: Last change instant, timezone-aware UTC.
        sites: Sites blocked by the next lock.
        free_time: Free time taken within the last window.
    """

    id: SiteLockId
    created_at: datetime
    updated_at: datetime
    sites: BlockedSites
    free_time: FreeTimeLedger

    @classmethod
    def create(cls, new_id: SiteLockId, now: datetime) -> Self:
        """Create the lock of a new data file: no site, no free time taken.

        Args:
            new_id: Id from ``IdGeneratorPort``.
            now: Creation instant (timezone-aware UTC).

        Returns:
            The lock.
        """
        return cls(id=new_id, created_at=now, updated_at=now, sites=BlockedSites(), free_time=FreeTimeLedger())

    def with_sites(self, sites: BlockedSites, now: datetime) -> Self:
        """Return a copy with another list.

        Args:
            sites: New list.
            now: Change instant (timezone-aware UTC).

        Returns:
            The changed lock.
        """
        return replace(self, sites=sites, updated_at=now)

    def with_free_time(self, free_time: FreeTimeLedger, now: datetime) -> Self:
        """Return a copy with other free time periods.

        Args:
            free_time: New periods.
            now: Change instant (timezone-aware UTC).

        Returns:
            The changed lock.
        """
        return replace(self, free_time=free_time, updated_at=now)
