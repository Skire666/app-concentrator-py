"""Events of the Lock page."""

from dataclasses import dataclass

from concentrator.domain.site_lock.site_lock import SiteLock


@dataclass(frozen=True, slots=True)
class SiteLockChangedEvent:
    """The stored list of sites or the free time taken changed.

    Attributes:
        site_lock: The stored lock.
    """

    site_lock: SiteLock


@dataclass(frozen=True, slots=True)
class SiteLockStatusChangedEvent:
    """The lock engine changed state: busy, locked, unlocked, free time, or a new outcome to show."""


@dataclass(frozen=True, slots=True)
class TopSitesChangedEvent:
    """The most visited sites were read again, or their reading started or failed."""
