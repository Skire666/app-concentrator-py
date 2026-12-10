from datetime import timedelta
from pathlib import Path

import pytest

from concentrator.application.site_lock.site_lock_operation_enum import SiteLockOperationEnum
from concentrator.application.storage.storage_events import UserDataReplacedEvent
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.site_lock_state_enum import SiteLockStateEnum
from tests.fakes.site_lock_stack import SiteLockStack

YOUTUBE = ("youtube.com", "www.youtube.com")


def _locked() -> SiteLockStack:
    stack = SiteLockStack().ready()
    stack.engine.lock(["youtube.com"])
    stack.worker.run_all()
    return stack


def _free() -> SiteLockStack:
    stack = _locked()
    stack.engine.start_free_time()
    stack.worker.run_all()
    return stack


def test_refresh_reads_the_state_from_the_hosts_file() -> None:
    unlocked = SiteLockStack().ready().engine.view()
    locked = SiteLockStack(blocked=YOUTUBE).ready().engine.view()

    assert (unlocked.state, unlocked.busy, unlocked.operation) == (
        SiteLockStateEnum.UNLOCKED,
        False,
        SiteLockOperationEnum.INSPECT,
    )
    assert locked.state is SiteLockStateEnum.LOCKED
    assert locked.status is not None
    assert locked.status.blocked_hosts == YOUTUBE


def test_an_unreadable_hosts_file_leaves_the_state_unknown_but_lockable() -> None:
    stack = SiteLockStack()
    stack.hosts.inspect_failure = ErrorCodeEnum.LOCK_HOSTS_UNREADABLE

    stack.ready()

    view = stack.engine.view()
    assert view.state is SiteLockStateEnum.UNKNOWN
    assert view.outcome.error_codes == (ErrorCodeEnum.LOCK_HOSTS_UNREADABLE,)
    assert stack.engine.lock(["a.com"]).is_success


def test_lock_stores_the_list_then_blocks_both_forms_of_each_site() -> None:
    stack = SiteLockStack().ready()

    result = stack.engine.lock(["https://www.YouTube.com/watch", "reddit.com", "youtube.com", "reddit.com"])

    assert result.error_codes == (ErrorCodeEnum.LOCK_SITE_DUPLICATE,)
    assert stack.engine.view().busy
    assert stack.site_lock().sites.lines == ("www.youtube.com", "reddit.com", "youtube.com")
    stack.worker.run_all()
    view = stack.engine.view()
    assert (view.state, view.busy, view.operation) == (SiteLockStateEnum.LOCKED, False, SiteLockOperationEnum.LOCK)
    assert stack.hosts.blocked == ("www.youtube.com", "youtube.com", "reddit.com", "www.reddit.com")
    assert len(stack.lock_events) == 1


def test_lock_refuses_an_invalid_or_empty_list_without_touching_the_hosts_file() -> None:
    stack = SiteLockStack().ready()

    invalid = stack.engine.lock(["youtube.com", "*.reddit.com"])
    empty = stack.engine.lock(["", "  "])

    assert invalid.error_codes == (ErrorCodeEnum.LOCK_SITE_WILDCARD,)
    assert invalid.issues[0].field == "sites.1"
    assert empty.error_codes == (ErrorCodeEnum.LOCK_SITES_EMPTY,)
    assert stack.worker.pending == []
    assert stack.hosts.calls == ["inspect"]


def test_actions_are_refused_while_busy_or_in_the_wrong_state() -> None:
    stack = SiteLockStack().ready()
    stack.engine.lock(["a.com"])

    assert stack.engine.lock(["a.com"]).error_codes == (ErrorCodeEnum.LOCK_STATE_INVALID,)
    assert stack.engine.refresh().is_skipped
    stack.worker.run_all()
    assert stack.engine.lock(["a.com"]).error_codes == (ErrorCodeEnum.LOCK_STATE_INVALID,)
    assert stack.engine.end_free_time().error_codes == (ErrorCodeEnum.LOCK_STATE_INVALID,)
    assert SiteLockStack().ready().engine.unlock().error_codes == (ErrorCodeEnum.LOCK_STATE_INVALID,)
    assert SiteLockStack().ready().engine.start_free_time().error_codes == (ErrorCodeEnum.LOCK_STATE_INVALID,)


def test_a_declined_administrator_request_changes_nothing() -> None:
    stack = SiteLockStack().ready()
    stack.hosts.refusals.append(ErrorCodeEnum.LOCK_ELEVATION_CANCELLED)

    stack.engine.lock(["a.com"])
    stack.worker.run_all()

    view = stack.engine.view()
    assert view.state is SiteLockStateEnum.UNLOCKED
    assert view.outcome.error_codes == (ErrorCodeEnum.LOCK_ELEVATION_CANCELLED,)


def test_unlock_removes_the_block() -> None:
    stack = _locked()

    assert stack.engine.unlock().is_success
    stack.worker.run_all()

    assert stack.engine.view().state is SiteLockStateEnum.UNLOCKED
    assert stack.hosts.blocked is None


def test_free_time_lasts_what_is_left_and_ends_by_itself() -> None:
    stack = _locked()
    start = stack.clock.now_utc()

    assert stack.engine.start_free_time().is_success
    stack.worker.run_all()

    view = stack.engine.view()
    assert view.state is SiteLockStateEnum.FREE
    assert view.free_until == start + timedelta(minutes=30)
    assert stack.hosts.blocked is None
    assert stack.site_lock().free_time.periods == (
        FreePeriod(started_at=start, ended_at=start + timedelta(minutes=30)),
    )
    stack.clock.advance(seconds=29 * 60)
    stack.engine.tick()
    assert stack.worker.pending == []
    stack.clock.advance(seconds=61)
    stack.engine.tick()
    stack.worker.run_all()
    assert stack.engine.view().state is SiteLockStateEnum.LOCKED
    assert stack.hosts.blocked == YOUTUBE
    assert stack.site_lock().free_time.periods[0].ended_at == start + timedelta(minutes=30, seconds=1)


def test_ending_the_free_time_early_keeps_the_rest_of_the_allowance() -> None:
    stack = _free()
    start = stack.site_lock().free_time.periods[0].started_at
    stack.clock.advance(seconds=600)

    assert stack.engine.end_free_time().is_success
    stack.worker.run_all()

    assert stack.engine.view().state is SiteLockStateEnum.LOCKED
    assert stack.site_lock().free_time.periods == (
        FreePeriod(started_at=start, ended_at=start + timedelta(minutes=10)),
    )
    assert stack.queries.remaining_seconds(stack.clock.now_utc()) == 20 * 60


def test_no_free_time_is_left_after_the_allowance() -> None:
    stack = _free()
    stack.clock.advance(seconds=30 * 60)
    stack.engine.tick()
    stack.worker.run_all()

    result = stack.engine.start_free_time()

    assert result.error_codes == (ErrorCodeEnum.LOCK_FREE_TIME_EXHAUSTED,)
    assert stack.queries.next_available_at(stack.clock.now_utc()) is not None


def test_a_declined_relock_is_asked_again_later() -> None:
    stack = _free()
    stack.hosts.refusals.append(ErrorCodeEnum.LOCK_ELEVATION_CANCELLED)
    stack.clock.advance(seconds=30 * 60)
    stack.engine.tick()
    stack.worker.run_all()

    view = stack.engine.view()
    assert view.state is SiteLockStateEnum.FREE
    assert view.retry_at == stack.clock.now_utc() + timedelta(seconds=30)
    stack.clock.advance(seconds=15)
    stack.engine.tick()
    assert stack.worker.pending == []
    stack.clock.advance(seconds=15)
    stack.engine.tick()
    stack.worker.run_all()
    assert stack.engine.view().state is SiteLockStateEnum.LOCKED
    assert stack.engine.view().retry_at is None


def test_unlock_during_the_free_time_ends_it() -> None:
    stack = _free()
    stack.clock.advance(seconds=120)

    stack.engine.unlock()
    stack.worker.run_all()

    view = stack.engine.view()
    assert (view.state, view.free_until) == (SiteLockStateEnum.UNLOCKED, None)
    period = stack.site_lock().free_time.periods[0]
    assert period.ended_at - period.started_at == timedelta(seconds=120)


def test_reading_the_file_during_the_free_time_keeps_it_unless_the_block_is_back() -> None:
    stack = _free()

    stack.engine.refresh()
    stack.worker.run_all()
    assert stack.engine.view().state is SiteLockStateEnum.FREE

    stack.hosts.blocked = YOUTUBE
    stack.engine.refresh()
    stack.worker.run_all()
    assert stack.engine.view().state is SiteLockStateEnum.LOCKED
    assert stack.engine.view().free_until is None


def test_quitting_during_the_free_time_blocks_the_sites_again() -> None:
    stack = _free()

    result = stack.engine.relock_before_exit()

    assert result.is_success
    assert stack.worker.sync_runs == 1
    assert stack.engine.view().state is SiteLockStateEnum.LOCKED
    assert stack.engine.relock_before_exit().is_skipped


def test_a_relock_at_exit_that_times_out_is_reported() -> None:
    stack = _free()
    stack.worker.sync_timeout = True

    result = stack.engine.relock_before_exit()

    assert result.error_codes == (ErrorCodeEnum.LOCK_HELPER_TIMEOUT,)
    assert stack.engine.view().state is SiteLockStateEnum.FREE


def test_another_data_file_ends_the_free_time() -> None:
    stack = _free()
    events = len(stack.status_events)

    stack.engine.on_data_replaced(UserDataReplacedEvent(path=Path("D:/other.toml")))
    stack.worker.run_all()

    assert stack.engine.view().state is SiteLockStateEnum.LOCKED
    assert len(stack.status_events) > events


@pytest.mark.parametrize("warning", [ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED])
def test_warnings_of_a_change_are_kept_as_its_outcome(warning: ErrorCodeEnum) -> None:
    stack = SiteLockStack().ready()
    stack.hosts.warnings.append(warning)

    stack.engine.lock(["a.com"])
    stack.worker.run_all()

    view = stack.engine.view()
    assert view.state is SiteLockStateEnum.LOCKED
    assert view.outcome.error_codes == (warning,)


def test_free_time_comes_back_three_hours_after_it_was_used() -> None:
    stack = _free()
    start = stack.clock.now_utc()
    stack.clock.advance(seconds=12 * 60)
    stack.engine.end_free_time()
    stack.worker.run_all()

    stack.clock.advance(seconds=3 * 3600 - 12 * 60)
    three_hours_after_start = stack.queries.remaining_seconds(stack.clock.now_utc())
    stack.clock.advance(seconds=12 * 60)
    stack.engine.start_free_time()
    stack.worker.run_all()

    assert three_hours_after_start == 18 * 60
    assert stack.engine.view().free_until == start + timedelta(hours=3, minutes=12, seconds=30 * 60)
    assert [period.started_at for period in stack.site_lock().free_time] == [stack.clock.now_utc()]
