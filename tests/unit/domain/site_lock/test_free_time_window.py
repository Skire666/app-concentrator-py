"""The sliding window on a real day of use (2026-12-10, UTC): free time comes back 3 hours after it was used."""

from datetime import UTC, datetime, timedelta
from typing import Final

from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.free_time import FreeTimeLedger, FreeTimeQuota

QUOTA: Final = FreeTimeQuota(allowance_seconds=30 * 60, window_seconds=3 * 3600, minimum_seconds=60)


def _at(hour: int, minute: int, second: int) -> datetime:
    return datetime(2026, 12, 10, hour, minute, second, tzinfo=UTC)


A: Final = FreePeriod(started_at=_at(16, 16, 54), ended_at=_at(16, 28, 59))
B: Final = FreePeriod(started_at=_at(17, 37, 46), ended_at=_at(17, 38, 17))
C: Final = FreePeriod(started_at=_at(19, 18, 12), ended_at=_at(19, 25, 0))
D: Final = FreePeriod(started_at=_at(19, 56, 55), ended_at=_at(20, 8, 35))


def test_each_start_gets_what_the_last_three_hours_left() -> None:
    assert FreeTimeLedger((A,)).remaining_seconds(B.started_at, QUOTA) == 1075
    assert FreeTimeLedger((A, B)).remaining_seconds(C.started_at, QUOTA) == 1122
    assert FreeTimeLedger((A, B, C)).remaining_seconds(D.started_at, QUOTA) == 1361


def test_a_period_still_counts_until_three_hours_after_its_end() -> None:
    ledger = FreeTimeLedger((A,))

    three_hours_after_start = A.started_at + timedelta(hours=3)
    halfway = A.started_at + timedelta(hours=3, minutes=6)

    assert ledger.used_seconds(three_hours_after_start, QUOTA) == 725
    assert ledger.used_seconds(halfway, QUOTA) == 725 - 360
    assert ledger.used_seconds(A.ended_at + timedelta(hours=3), QUOTA) == 0
    assert ledger.remaining_seconds(A.ended_at + timedelta(hours=3), QUOTA) == QUOTA.allowance_seconds


def test_the_whole_allowance_is_back_three_hours_after_the_last_free_time() -> None:
    ledger = FreeTimeLedger((B, C, D))

    assert ledger.remaining_seconds(_at(21, 43, 19), QUOTA) == 692
    assert ledger.remaining_seconds(C.ended_at + timedelta(hours=3), QUOTA) == 1800 - 700
    assert ledger.remaining_seconds(D.ended_at + timedelta(hours=3), QUOTA) == 1800
