"""Visits of the last hours from the history of Google Chrome (Default profile, SQLite).

Chrome keeps its history open: the file is copied to a temporary folder first, with its journal, then read.
Nothing is kept or logged about the visited sites.
"""

import contextlib
import logging
import shutil
import sqlite3
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, override

from concentrator.application.ports.browser_history_port import BrowserHistoryPort
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_usage import UrlVisits

_logger = logging.getLogger(__name__)

CHROME_EPOCH: Final = datetime(1601, 1, 1, tzinfo=UTC)
MICROSECOND: Final = timedelta(microseconds=1)
SIDE_FILE_SUFFIXES: Final = ("-wal", "-journal")
TEMPORARY_PREFIX: Final = "concentrator-history-"
CORE_TRANSITION_MASK: Final = 0xFF
SUBFRAME_TRANSITIONS: Final = (3, 4)
VISITS_QUERY: Final = """
SELECT urls.url, COUNT(*)
FROM visits JOIN urls ON urls.id = visits.url
WHERE visits.visit_time >= ? AND (visits.transition & ?) NOT IN (?, ?)
GROUP BY urls.url
"""


def sqlite_available() -> bool:
    """Tell whether SQLite is bundled and runs a query (self-check of the frozen build).

    Returns:
        Whether an in-memory database answers.
    """
    try:
        with contextlib.closing(sqlite3.connect(":memory:")) as connection:
            row: tuple[object, ...] | None = connection.execute("SELECT 1").fetchone()
    except sqlite3.Error as error:
        _logger.warning("SQLite does not work: %s", error)
        return False
    return row == (1,)


def chrome_time(moment: datetime) -> int:
    """Convert an instant to the Chrome time: microseconds since 1601-01-01 UTC.

    Args:
        moment: Timezone-aware instant.

    Returns:
        The Chrome time.
    """
    return (moment - CHROME_EPOCH) // MICROSECOND


class ChromeHistoryReader(BrowserHistoryPort):
    """Reads the ``visits`` and ``urls`` tables of a copy of the history file."""

    def __init__(self, history_file: Path) -> None:
        """Create the reader.

        Args:
            history_file: ``paths.chrome_history_file``.
        """
        self._history_file = history_file

    @override
    def visits_since(self, since: datetime) -> DataResult[tuple[UrlVisits, ...]]:
        if not self._history_file.is_file():
            _logger.info("No Chrome history at %s", self._history_file)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HISTORY_NOT_FOUND))
        with tempfile.TemporaryDirectory(prefix=TEMPORARY_PREFIX, ignore_cleanup_errors=True) as folder:
            copy = Path(folder) / self._history_file.name
            copied = self._copy(copy)
            if copied.is_failure:
                return DataResult.fail(copied)
            return self._query(copy, since)

    def _copy(self, copy: Path) -> ValidationResult:
        """Copy the history and its side files (Chrome holds them open).

        Args:
            copy: Destination of the history file.

        Returns:
            Success or ``LOCK_HISTORY_UNREADABLE``.
        """
        try:
            shutil.copyfile(self._history_file, copy)
            for suffix in SIDE_FILE_SUFFIXES:
                side = self._history_file.with_name(self._history_file.name + suffix)
                if side.is_file():
                    shutil.copyfile(side, copy.with_name(copy.name + suffix))
        except OSError as error:
            _logger.warning("Cannot copy the Chrome history: %s", error)
            return ValidationResult.failure(ErrorCodeEnum.LOCK_HISTORY_UNREADABLE)
        return ValidationResult.success()

    @staticmethod
    def _query(copy: Path, since: datetime) -> DataResult[tuple[UrlVisits, ...]]:
        """Count the visits of each address in the copy, without the frames inside pages.

        Args:
            copy: Copied history file.
            since: Start of the period.

        Returns:
            The visits, or ``LOCK_HISTORY_FORMAT_UNKNOWN``.
        """
        parameters = (chrome_time(since), CORE_TRANSITION_MASK, *SUBFRAME_TRANSITIONS)
        try:
            with contextlib.closing(sqlite3.connect(copy)) as connection:
                rows: list[tuple[object, object]] = connection.execute(VISITS_QUERY, parameters).fetchall()
        except sqlite3.Error as error:
            _logger.warning("Cannot read the Chrome history: %s", error)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HISTORY_FORMAT_UNKNOWN))
        visits = tuple(
            UrlVisits(url=url, visits=count) for url, count in rows if isinstance(url, str) and isinstance(count, int)
        )
        _logger.info("Chrome history read: %d addresses", len(visits))
        return DataResult.ok(visits)
