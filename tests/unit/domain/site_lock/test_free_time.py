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
    assert ledger.cycle_ends_at(NOW, QUOTA) is None
    assert len(ledger) == 0


def test_every_period_of_the_running_cycle_counts_whole() -> None:
    ledger = FreeTimeLedger((_period(170, 20), _period(60, 5)))

    assert ledger.used_seconds(NOW, QUOTA) == 25 * 60
    assert ledger.remaining_seconds(NOW, QUOTA) == 5 * 60
    assert ledger.cycle_ends_at(NOW, QUOTA) == NOW + timedelta(minutes=10)


def test_the_whole_allowance_is_back_at_once_when_the_cycle_is_over() -> None:
    ledger = FreeTimeLedger((_period(179, 30),))
    cycle_end = NOW + timedelta(minutes=1)

    assert ledger.remaining_seconds(NOW, QUOTA) == 0
    assert ledger.remaining_seconds(cycle_end - timedelta(seconds=1), QUOTA) == 0
    assert ledger.remaining_seconds(cycle_end, QUOTA) == 1800
    assert ledger.cycle_ends_at(cycle_end, QUOTA) is None


def test_a_period_started_after_the_cycle_starts_a_new_one() -> None:
    ledger = FreeTimeLedger((_period(300, 30), _period(100, 10)))

    assert ledger.used_seconds(NOW, QUOTA) == 10 * 60
    assert ledger.cycle_ends_at(NOW, QUOTA) == NOW + timedelta(minutes=80)


def test_a_running_period_counts_up_to_now() -> None:
    ledger = FreeTimeLedger((FreePeriod(started_at=NOW - timedelta(minutes=10), ended_at=NOW + timedelta(minutes=20)),))

    assert ledger.used_seconds(NOW, QUOTA) == 10 * 60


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


def test_next_available_at_is_the_end_of_the_cycle() -> None:
    ledger = FreeTimeLedger((_period(100, 30),))

    available = ledger.next_available_at(NOW, QUOTA)

    assert available == NOW + timedelta(minutes=80)
    assert available is not None
    assert ledger.can_start(available, QUOTA)
    assert not ledger.can_start(available - timedelta(seconds=1), QUOTA)


def test_next_available_at_is_none_while_enough_is_left() -> None:
    assert FreeTimeLedger((_period(100, 10),)).next_available_at(NOW, QUOTA) is None


def test_with_last_end_moves_the_end_of_the_last_period_only() -> None:
    first, last = _period(120, 10), _period(20, 30)
    ledger = FreeTimeLedger((first, last))

    ended = ledger.with_last_end(NOW)

    assert ended.periods == (first, FreePeriod(started_at=last.started_at, ended_at=NOW))
    assert FreeTimeLedger().with_last_end(NOW) == FreeTimeLedger()


def test_with_end_never_ends_before_the_start() -> None:
    period = _period(10, 5)

    assert period.with_end(NOW - timedelta(hours=1)).ended_at == period.started_at


def test_pruned_keeps_the_running_cycle_only() -> None:
    old, first, second = _period(400, 10), _period(150, 10), _period(30, 5)

    ledger = FreeTimeLedger((old, first)).with_period(second)

    assert ledger.periods == (old, first, second)
    assert ledger.pruned(NOW, QUOTA).periods == (first, second)
    assert ledger.pruned(NOW + timedelta(minutes=30), QUOTA).periods == ()
    assert list(ledger) == [old, first, second]


def test_quota_window_is_a_timedelta() -> None:
    assert QUOTA.window == timedelta(hours=3)
