from datetime import UTC, datetime, timedelta

from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.free_time import FreeTimeLedger, FreeTimeQuota

QUOTA = FreeTimeQuota(allowance_seconds=30 * 60, window_seconds=3 * 3600, minimum_seconds=60)
NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)


def _period(start_minutes_ago: int, minutes: int) -> FreePeriod:
    start = NOW - timedelta(minutes=start_minutes_ago)
    return FreePeriod(started_at=start, ended_at=start + timedelta(minutes=minutes))


def test_empty_ledger_leaves_the_whole_allowance() -> None:
    ledger = FreeTimeLedger()

    assert ledger.used_seconds(NOW, QUOTA) == 0
    assert ledger.remaining_seconds(NOW, QUOTA) == 1800
    assert ledger.can_start(NOW, QUOTA)
    assert ledger.next_available_at(NOW, QUOTA) is None
    assert len(ledger) == 0


def test_only_the_part_inside_the_sliding_window_counts() -> None:
    ledger = FreeTimeLedger((_period(190, 20), _period(60, 5)))

    assert ledger.used_seconds(NOW, QUOTA) == (10 + 5) * 60
    assert ledger.remaining_seconds(NOW, QUOTA) == 15 * 60


def test_remaining_never_goes_below_zero() -> None:
    ledger = FreeTimeLedger((_period(100, 45),))

    assert ledger.remaining_seconds(NOW, QUOTA) == 0
    assert not ledger.can_start(NOW, QUOTA)


def test_less_than_the_minimum_left_cannot_start() -> None:
    ledger = FreeTimeLedger(
        (_period(100, 29), FreePeriod(started_at=NOW - timedelta(seconds=40), ended_at=NOW - timedelta(seconds=10)))
    )

    assert ledger.remaining_seconds(NOW, QUOTA) == 30
    assert not ledger.can_start(NOW, QUOTA)


def test_next_available_at_is_when_the_oldest_minutes_leave_the_window() -> None:
    ledger = FreeTimeLedger((_period(170, 30),))

    available = ledger.next_available_at(NOW, QUOTA)

    assert available == NOW + timedelta(minutes=11)
    assert available is not None
    assert ledger.can_start(available, QUOTA)
    assert not ledger.can_start(available - timedelta(seconds=1), QUOTA)


def test_next_available_at_waits_for_a_running_period_to_end() -> None:
    ledger = FreeTimeLedger((FreePeriod(started_at=NOW - timedelta(minutes=30), ended_at=NOW + timedelta(minutes=5)),))

    available = ledger.next_available_at(NOW, QUOTA)

    assert available is not None
    assert available > NOW + timedelta(minutes=5)
    assert ledger.can_start(available, QUOTA)


def test_next_available_at_starts_at_the_end_of_a_period_when_it_is_enough() -> None:
    quota = FreeTimeQuota(allowance_seconds=1800, window_seconds=10_800, minimum_seconds=60)
    ledger = FreeTimeLedger((FreePeriod(started_at=NOW - timedelta(minutes=1), ended_at=NOW + timedelta(minutes=5)),))

    assert ledger.next_available_at(NOW, quota) is None


def test_with_last_end_moves_the_end_of_the_last_period_only() -> None:
    first, last = _period(120, 10), _period(20, 30)
    ledger = FreeTimeLedger((first, last))

    ended = ledger.with_last_end(NOW)

    assert ended.periods == (first, FreePeriod(started_at=last.started_at, ended_at=NOW))
    assert FreeTimeLedger().with_last_end(NOW) == FreeTimeLedger()


def test_with_end_never_ends_before_the_start() -> None:
    period = _period(10, 5)

    assert period.with_end(NOW - timedelta(hours=1)).ended_at == period.started_at


def test_with_period_appends_and_pruned_forgets_old_periods() -> None:
    old, recent = _period(300, 10), _period(100, 10)

    ledger = FreeTimeLedger((old,)).with_period(recent)

    assert ledger.periods == (old, recent)
    assert ledger.pruned(NOW, QUOTA).periods == (recent,)
    assert list(ledger) == [old, recent]


def test_quota_window_is_a_timedelta() -> None:
    assert QUOTA.window == timedelta(hours=3)
