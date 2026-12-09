import contextlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

import pytest

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.site_lock.site_usage import UrlVisits
from concentrator.infrastructure.browser.chrome_history_reader import ChromeHistoryReader, chrome_time

NOW: Final = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
SINCE: Final = NOW - timedelta(hours=24)
LINK: Final = 0
TYPED: Final = 1
AUTO_SUBFRAME: Final = 3
MANUAL_SUBFRAME: Final = 4
REDIRECT_QUALIFIER: Final = 0x4000_0000
UNIX_EPOCH_IN_CHROME_SECONDS: Final = 11_644_473_600
REFUSED: Final = "held by Chrome"


def _history(path: Path, visits: list[tuple[str, datetime, int]]) -> Path:
    with contextlib.closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url LONGVARCHAR, title LONGVARCHAR)")
        connection.execute(
            "CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER NOT NULL, visit_time INTEGER NOT NULL,"
            " transition INTEGER DEFAULT 0 NOT NULL)"
        )
        urls = sorted({url for url, _, _ in visits})
        connection.executemany("INSERT INTO urls (id, url) VALUES (?, ?)", list(enumerate(urls, start=1)))
        ids = {url: index for index, url in enumerate(urls, start=1)}
        connection.executemany(
            "INSERT INTO visits (url, visit_time, transition) VALUES (?, ?, ?)",
            [(ids[url], chrome_time(moment), transition) for url, moment, transition in visits],
        )
        connection.commit()
    return path


def test_chrome_time_counts_microseconds_since_1601() -> None:
    assert chrome_time(datetime(1601, 1, 1, 0, 0, 1, tzinfo=UTC)) == 1_000_000
    assert chrome_time(NOW) == (UNIX_EPOCH_IN_CHROME_SECONDS + int(NOW.timestamp())) * 1_000_000


def test_visits_of_the_period_are_counted_per_address_without_frames(tmp_path: Path) -> None:
    history = _history(
        tmp_path / "History",
        [
            ("https://www.youtube.com/", NOW - timedelta(hours=1), TYPED),
            ("https://www.youtube.com/", NOW - timedelta(hours=2), LINK | REDIRECT_QUALIFIER),
            ("https://reddit.com/", NOW - timedelta(hours=3), LINK),
            ("https://ads.example.com/", NOW - timedelta(hours=1), AUTO_SUBFRAME),
            ("https://frame.example.com/", NOW - timedelta(hours=1), MANUAL_SUBFRAME),
            ("https://old.example.com/", NOW - timedelta(hours=30), TYPED),
        ],
    )

    result = ChromeHistoryReader(history).visits_since(SINCE)

    assert result.data is not None
    assert sorted(result.data, key=lambda visit: visit.url) == [
        UrlVisits(url="https://reddit.com/", visits=1),
        UrlVisits(url="https://www.youtube.com/", visits=2),
    ]
    assert history.is_file()


def test_the_write_ahead_log_is_copied_too(tmp_path: Path) -> None:
    history = tmp_path / "History"
    _history(history, [("https://a.com/", NOW, TYPED)])
    (tmp_path / "History-wal").write_bytes(b"")

    assert ChromeHistoryReader(history).visits_since(SINCE).is_success


def test_a_missing_history_is_reported(tmp_path: Path) -> None:
    result = ChromeHistoryReader(tmp_path / "History").visits_since(SINCE)

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HISTORY_NOT_FOUND,)


def test_a_file_of_another_format_is_reported(tmp_path: Path) -> None:
    history = tmp_path / "History"
    history.write_bytes(b"this is not a database" * 100)

    result = ChromeHistoryReader(history).visits_since(SINCE)

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HISTORY_FORMAT_UNKNOWN,)


def test_a_history_that_cannot_be_copied_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    history = _history(tmp_path / "History", [])

    def refuse(source: Path, target: Path) -> None:
        assert source != target
        raise PermissionError(REFUSED)

    monkeypatch.setattr("shutil.copyfile", refuse)

    result = ChromeHistoryReader(history).visits_since(SINCE)

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HISTORY_UNREADABLE,)
