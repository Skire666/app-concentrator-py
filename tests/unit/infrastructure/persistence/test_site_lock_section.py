"""``[site_lock]``: codec, mapper, store and the defaults of files written before it existed."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Final

from concentrator.application.common.event_bus import EventBus
from concentrator.application.storage.user_data import StoredUserData
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.free_time import FreeTimeLedger
from concentrator.domain.site_lock.site_lock import SiteLockId
from concentrator.infrastructure.persistence.store_site_lock import StoreSiteLockReader, StoreSiteLockWriter
from concentrator.infrastructure.persistence.user_data_codec import UserDataCodec
from concentrator.infrastructure.persistence.user_data_store import UserDataStore
from tests.fakes.recording_error_reporter import RecordingErrorReporter
from tests.fakes.user_data_factory import (
    CREATED_AT,
    SAVED_AT,
    SITE_LOCK_TEXT,
    SPEC_EXAMPLE_TEXT,
    USER_DATA_LIMITS,
    make_site_lock,
    make_user_data,
)

CODEC: Final = UserDataCodec(app_version="0.1.0", limits=USER_DATA_LIMITS)
FREED_AT: Final = datetime(2026, 11, 6, 17, 0, tzinfo=UTC)
LOCKED_AT: Final = datetime(2026, 11, 6, 17, 30, tzinfo=UTC)
FILLED_TEXT: Final = """
[site_lock]
id = '019a5c23-3333-7eee-8fff-5e6f7a8b9c0d'
created_at = '2026-11-06T16:40:00Z'
updated_at = '2026-11-06T16:40:00Z'
sites = [
  'www.youtube.com',
  'reddit.com',
]
free_periods = [
  { started_at = '2026-11-06T17:00:00Z', ended_at = '2026-11-06T17:30:00Z' },
]
"""


def _filled_lock_data() -> StoredUserData:
    site_lock = (
        make_site_lock()
        .with_sites(BlockedSites.from_lines(["www.youtube.com", "reddit.com"]), CREATED_AT)
        .with_free_time(FreeTimeLedger((FreePeriod(started_at=FREED_AT, ended_at=LOCKED_AT),)), CREATED_AT)
    )
    return StoredUserData(data=make_user_data().with_site_lock(site_lock), saved_at=SAVED_AT)


def test_sites_and_free_periods_are_written_inline() -> None:
    assert CODEC.encode(_filled_lock_data()) == SPEC_EXAMPLE_TEXT.replace(SITE_LOCK_TEXT, FILLED_TEXT)


def test_sites_and_free_periods_round_trip() -> None:
    decoded = CODEC.decode(SPEC_EXAMPLE_TEXT.replace(SITE_LOCK_TEXT, FILLED_TEXT))

    assert decoded.data == _filled_lock_data()


def test_a_file_without_the_section_reads_none() -> None:
    decoded = CODEC.decode(SPEC_EXAMPLE_TEXT.replace(SITE_LOCK_TEXT, ""))

    assert decoded.data is not None
    assert decoded.data.data.site_lock is None


def test_an_invalid_site_makes_the_file_invalid_with_its_path() -> None:
    text = SPEC_EXAMPLE_TEXT.replace(SITE_LOCK_TEXT, FILLED_TEXT.replace("'reddit.com'", "'*.reddit.com'"))

    result = CODEC.decode(text)

    assert [(issue.code, issue.field) for issue in result.validation.issues] == [
        (ErrorCodeEnum.LOCK_SITE_WILDCARD, "site_lock.sites.1")
    ]


def test_a_period_ending_before_its_start_makes_the_file_invalid() -> None:
    text = SPEC_EXAMPLE_TEXT.replace(
        SITE_LOCK_TEXT, FILLED_TEXT.replace("ended_at = '2026-11-06T17:30:00Z'", "ended_at = '2026-11-06T16:30:00Z'")
    )

    result = CODEC.decode(text)

    assert [(issue.code, issue.field) for issue in result.validation.issues] == [
        (ErrorCodeEnum.LOCK_FREE_PERIOD_INVALID, "site_lock.free_periods.0.ended_at")
    ]


def test_a_duplicate_site_is_read_with_a_warning() -> None:
    text = SPEC_EXAMPLE_TEXT.replace(SITE_LOCK_TEXT, FILLED_TEXT.replace("'reddit.com'", "'www.youtube.com'"))

    result = CODEC.decode(text)

    assert result.is_success
    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_SITE_DUPLICATE,)


def test_reader_and_writer_of_the_store() -> None:
    store = UserDataStore(EventBus(RecordingErrorReporter()))
    store.reset(make_user_data())
    changed = make_site_lock().with_sites(BlockedSites.from_lines(["a.com"]), LOCKED_AT)

    written = StoreSiteLockWriter(store).update(changed)

    assert written.data == changed
    assert StoreSiteLockReader(store).read().data == changed


def test_writer_refuses_another_lock_and_reader_reports_a_missing_one() -> None:
    store = UserDataStore(EventBus(RecordingErrorReporter()))
    store.reset(replace(make_user_data(), site_lock=None))

    missing = StoreSiteLockReader(store).read()
    refused = StoreSiteLockWriter(store).update(replace(make_site_lock(), id=SiteLockId("other")))

    assert missing.validation.error_codes == (ErrorCodeEnum.ENTITY_NOT_FOUND,)
    assert refused.validation.error_codes == (ErrorCodeEnum.ENTITY_NOT_FOUND,)
    assert refused.validation.issues[0].field == "site_lock.id"
