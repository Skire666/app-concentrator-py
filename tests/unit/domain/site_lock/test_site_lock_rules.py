from dataclasses import replace
from datetime import UTC, datetime, timedelta

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.severity_enum import SeverityEnum
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.free_time import FreeTimeLedger, FreeTimeQuota
from concentrator.domain.site_lock.site_lock import SiteLock, SiteLockId
from concentrator.domain.site_lock.site_lock_rules import SiteLockLimits, SiteLockRules
from concentrator.domain.site_lock.site_lock_state_enum import SiteLockStateEnum
from concentrator.domain.site_lock.unlock_challenge import UnlockChallenge

NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
LIMITS = SiteLockLimits(
    max_sites=3, free_time=FreeTimeQuota(allowance_seconds=1800, window_seconds=10_800, minimum_seconds=60)
)


def _lock(*lines: str) -> SiteLock:
    return SiteLock.create(SiteLockId("lock"), NOW).with_sites(BlockedSites.from_lines(lines), NOW)


def test_create_starts_empty_and_changes_set_updated_at() -> None:
    later = NOW + timedelta(minutes=1)
    lock = SiteLock.create(SiteLockId("lock"), NOW)
    period = FreePeriod(started_at=NOW, ended_at=later)

    listed = lock.with_sites(BlockedSites.from_lines(["a.com"]), later)
    freed = lock.with_free_time(FreeTimeLedger((period,)), later)

    assert (lock.sites, lock.free_time, lock.created_at, lock.updated_at) == (
        BlockedSites(),
        FreeTimeLedger(),
        NOW,
        NOW,
    )
    assert (listed.sites.lines, listed.updated_at) == (("a.com",), later)
    assert (freed.free_time.periods, freed.updated_at) == ((period,), later)


def test_validate_accepts_a_valid_lock() -> None:
    assert SiteLockRules.validate(_lock("youtube.com", "reddit.com"), LIMITS).issues == ()


def test_validate_reports_identity_sites_and_periods() -> None:
    period = FreePeriod(started_at=NOW, ended_at=NOW - timedelta(minutes=1))
    lock = replace(_lock("bad", "a.com"), id=SiteLockId(" "), free_time=FreeTimeLedger((period,)))

    result = SiteLockRules.validate(lock, LIMITS)

    assert result.error_codes == (
        ErrorCodeEnum.REQUIRED_VALUE_MISSING,
        ErrorCodeEnum.LOCK_SITE_INVALID,
        ErrorCodeEnum.LOCK_FREE_PERIOD_INVALID,
    )
    assert [issue.field for issue in result.issues] == ["id", "sites.0", "free_periods.0.ended_at"]


def test_validate_free_time_needs_utc_instants() -> None:
    naive = NOW.replace(tzinfo=None)
    ledger = FreeTimeLedger((FreePeriod(started_at=naive, ended_at=naive),))

    result = SiteLockRules.validate_free_time(ledger)

    assert result.error_codes == (ErrorCodeEnum.DATETIME_NOT_UTC, ErrorCodeEnum.DATETIME_NOT_UTC)
    assert [issue.field for issue in result.issues] == ["free_periods.0.started_at", "free_periods.0.ended_at"]


def test_duplicates_are_warnings_and_count_once() -> None:
    result = SiteLockRules.validate_sites(BlockedSites.from_lines(["a.com", "b.com", "A.com", "c.com"]), 3)

    assert result.is_success_with_warnings
    assert result.error_codes == (ErrorCodeEnum.LOCK_SITE_DUPLICATE,)
    assert result.issues[0].severity is SeverityEnum.WARNING
    assert result.issues[0].field == "sites.2"


def test_too_many_sites_fail_on_the_list() -> None:
    result = SiteLockRules.validate_sites(BlockedSites.from_lines(["a.com", "b.com", "c.com", "d.com"]), 3)

    assert result.error_codes == (ErrorCodeEnum.LOCK_SITES_TOO_MANY,)
    assert result.issues[0].field == "sites"
    assert dict(result.issues[0].params) == {"max": "3"}


def test_an_empty_list_cannot_be_locked() -> None:
    assert SiteLockRules.validate_lockable(BlockedSites()).error_codes == (ErrorCodeEnum.LOCK_SITES_EMPTY,)
    assert SiteLockRules.validate_lockable(BlockedSites.from_lines(["a.com"])).is_success


def test_answer_must_be_the_sum_of_the_terms() -> None:
    challenge = UnlockChallenge((4, 7, 2))

    assert challenge.total == 13
    assert SiteLockRules.validate_answer(challenge, 13).is_success
    assert SiteLockRules.validate_answer(challenge, 12).error_codes == (ErrorCodeEnum.LOCK_ANSWER_WRONG,)
    assert SiteLockRules.validate_answer(challenge, None).issues[0].field == "answer"


def test_state_enum_values_are_stable() -> None:
    assert [member.value for member in SiteLockStateEnum] == [-1, 0, 1, 2, 3]
