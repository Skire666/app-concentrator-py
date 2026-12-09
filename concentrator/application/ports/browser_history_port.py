"""History of the web browser (Google Chrome, Default profile)."""

from datetime import datetime
from typing import Protocol

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.site_lock.site_usage import UrlVisits


class BrowserHistoryPort(Protocol):
    """Reads the visits of the browser. Blocking: run on the writer thread."""

    def visits_since(self, since: datetime) -> DataResult[tuple[UrlVisits, ...]]:
        """Count the visits of each address since an instant.

        Args:
            since: Start of the period (timezone-aware UTC).

        Returns:
            The visits, or ``LOCK_HISTORY_NOT_FOUND``, ``LOCK_HISTORY_UNREADABLE`` or
            ``LOCK_HISTORY_FORMAT_UNKNOWN``.
        """
        ...
