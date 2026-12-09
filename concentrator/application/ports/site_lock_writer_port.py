"""Writes the ``SiteLock`` singleton."""

from typing import Protocol

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.site_lock.site_lock import SiteLock


class SiteLockWriterPort(Protocol):
    """Write side of the site lock."""

    def update(self, site_lock: SiteLock) -> DataResult[SiteLock]:
        """Replace the lock (in memory; the save follows through the save coordinator).

        Args:
            site_lock: Validated lock with the id of the current one.

        Returns:
            The stored lock, or ``ENTITY_NOT_FOUND`` when the id differs.
        """
        ...
