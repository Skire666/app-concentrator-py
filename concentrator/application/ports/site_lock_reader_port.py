"""Reads the ``SiteLock`` singleton."""

from typing import Protocol

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.site_lock.site_lock import SiteLock


class SiteLockReaderPort(Protocol):
    """Read side of the site lock."""

    def read(self) -> DataResult[SiteLock]:
        """Return the site lock of the open data file.

        Returns:
            The lock, or ``ENTITY_NOT_FOUND`` before the file was completed (never after startup).
        """
        ...
