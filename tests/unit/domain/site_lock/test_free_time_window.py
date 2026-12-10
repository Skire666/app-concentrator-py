"""A real day of use (2026-12-10, UTC) with cycles of 3 hours: the allowance comes back at once when one ends."""

from datetime import UTC, datetime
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


def test_within_the_first_cycle_the_free_time_adds_up() -> None:
    assert FreeTimeLedger((A,)).remaining_seconds(B.started_at, QUOTA) == 1800 - 725
    assert FreeTimeLedger((A,)).cycle_ends_at(B.started_at, QUOTA) == _at(19, 16, 54)


def test_three_hours_after_the_first_free_time_the_whole_allowance_is_back() -> None:
    assert FreeTimeLedger((A, B)).remaining_seconds(_at(19, 16, 53), QUOTA) == 1800 - 725 - 31
    assert FreeTimeLedger((A, B)).remaining_seconds(C.started_at, QUOTA) == 1800


def test_the_next_free_time_starts_a_new_cycle() -> None:
    ledger = FreeTimeLedger((A, B, C))

    assert ledger.remaining_seconds(D.started_at, QUOTA) == 1800 - 408
    assert ledger.cycle_ends_at(D.started_at, QUOTA) == _at(22, 18, 12)
    assert ledger.pruned(D.started_at, QUOTA).periods == (C,)


def test_the_second_cycle_ends_three_hours_after_its_first_free_time() -> None:
    ledger = FreeTimeLedger((C, D))

    assert ledger.remaining_seconds(_at(21, 43, 19), QUOTA) == 1800 - 408 - 700
    assert ledger.remaining_seconds(_at(22, 18, 12), QUOTA) == 1800
