from pathlib import Path

import pytest
from concentrator.application.storage.storage_events import UserDataReplacedEvent
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.site_lock.site_usage import UrlVisits
from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.presentation.common.row_tone_enum import RowToneEnum
from concentrator.presentation.shell.shell_page_enum import ShellPageEnum
from concentrator.presentation.site_lock.lock_snapshots import LockStatusSnapshot

from tests.fakes.fake_site_lock import FakeBrowserHistory
from tests.fakes.lock_ui_stack import LockUiStack
from tests.fakes.storage_stack import StorageStack


class Setup:
    def __init__(
        self,
        *,
        blocked: tuple[str, ...] | None = None,
        history: FakeBrowserHistory | None = None,
    ) -> None:
        self.stack = StorageStack()
        self.ui = LockUiStack(
            self.stack.translator,
            self.stack.gate,
            self.stack.renderer,
            blocked=blocked,
            history=history,
        )
        self.backend = self.ui.backend
        self.ui.status.on_page_changed(ShellPageEnum.LOCK)
        self.backend.worker.run_all()

    def click(self, action: ActionIdEnum) -> None:
        self.ui.status.on_action_requested(int(action))
        self.stack.scheduler.advance(100)

    def status(self) -> LockStatusSnapshot:
        return self.ui.status.build_snapshot()

    def answer_with(self, answer: str) -> None:
        def answer_now() -> None:
            self.ui.unlock.on_answer_edited(answer)
            self.ui.unlock.on_action_requested(int(ActionIdEnum.LOCK_UNLOCK_CONFIRM))

        self.ui.unlock_window.while_open = answer_now


def test_an_unblocked_page_lets_the_user_lock() -> None:
    setup = Setup()

    status = setup.status()

    assert status.state == "en:lock.state.unlocked"
    assert status.quota == "en:lock.quota.available(left=30,allowance=30,window=3)"
    assert (status.lock.enabled, status.unlock.enabled, status.free.enabled) == (
        True,
        False,
        False,
    )
    assert (
        status.free.tooltip
        == "en:action.lock_free_start.tooltip(allowance=30,window=3)"
    )
    assert not setup.ui.sites.build_snapshot().read_only


def test_lock_stores_the_typed_list_and_shows_it_read_only_once_blocked() -> None:
    setup = Setup()
    setup.ui.sites.on_text_edited("https://www.YouTube.com/watch\nreddit.com")

    setup.click(ActionIdEnum.LOCK_APPLY)

    waiting = setup.status()
    assert waiting.state == "en:lock.state.waiting"
    assert waiting.message == "en:lock.message.waiting"
    assert not waiting.lock.enabled
    setup.backend.worker.run_all()
    status = setup.status()
    sites = setup.ui.sites.build_snapshot()
    assert status.state == "en:lock.state.locked"
    assert status.message == "en:lock.message.locked"
    assert (status.lock.enabled, status.unlock.enabled, status.free.enabled) == (
        False,
        True,
        True,
    )
    assert (sites.text, sites.read_only, sites.hint) == (
        "www.youtube.com\nreddit.com",
        True,
        "en:lock.sites.read_only",
    )


def test_problems_of_the_list_are_shown_with_their_line() -> None:
    setup = Setup()
    setup.ui.sites.on_text_edited("youtube.com\n\n*.reddit.com\nyoutube.com")

    setup.click(ActionIdEnum.LOCK_APPLY)

    errors = setup.ui.sites.build_snapshot().errors
    assert errors == (
        "en:lock.sites.line_error(line=3,message=en:error.lock_site_wildcard(site=*.reddit.com))",
        "en:lock.sites.line_error(line=4,message=en:error.lock_site_duplicate(site=youtube.com))",
    )
    assert not setup.status().message
    assert setup.backend.worker.pending == []


def test_an_empty_list_is_reported_without_line() -> None:
    setup = Setup()

    setup.click(ActionIdEnum.LOCK_APPLY)

    assert setup.ui.sites.build_snapshot().errors == ("en:error.lock_sites_empty",)


def test_a_declined_request_is_shown_as_an_error() -> None:
    setup = Setup()
    setup.backend.hosts.refusals.append(ErrorCodeEnum.LOCK_ELEVATION_CANCELLED)
    setup.ui.sites.on_text_edited("a.com")

    setup.click(ActionIdEnum.LOCK_APPLY)
    setup.backend.worker.run_all()

    status = setup.status()
    assert (status.message, status.message_tone) == (
        "en:error.lock_elevation_cancelled",
        RowToneEnum.ERROR,
    )


def test_a_dns_warning_is_shown_as_a_warning() -> None:
    setup = Setup()
    setup.backend.hosts.warnings.append(ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED)
    setup.ui.sites.on_text_edited("a.com")

    setup.click(ActionIdEnum.LOCK_APPLY)
    setup.backend.worker.run_all()

    assert (setup.status().message, setup.status().message_tone) == (
        "en:error.lock_dns_flush_failed",
        RowToneEnum.WARNING,
    )


def test_unlock_asks_the_question_first() -> None:
    setup = Setup(blocked=("a.com",))
    setup.answer_with("13")

    setup.click(ActionIdEnum.LOCK_UNLOCK)
    setup.backend.worker.run_all()

    assert setup.ui.unlock_window.shows == 1
    assert setup.status().state == "en:lock.state.unlocked"
    assert setup.status().message == "en:lock.message.unlocked"


def test_a_cancelled_question_keeps_the_sites_blocked() -> None:
    setup = Setup(blocked=("a.com",))
    setup.ui.unlock_window.while_open = lambda: setup.ui.unlock.on_action_requested(
        int(ActionIdEnum.LOCK_UNLOCK_CANCEL)
    )

    setup.click(ActionIdEnum.LOCK_UNLOCK)

    assert setup.backend.worker.pending == []
    assert setup.status().state == "en:lock.state.locked"


def test_a_wrong_answer_draws_new_numbers_and_shows_an_error() -> None:
    setup = Setup(blocked=("a.com",))
    setup.answer_with("12")

    setup.click(ActionIdEnum.LOCK_UNLOCK)

    snapshot = setup.ui.unlock.build_snapshot()
    assert snapshot.error == "en:error.lock_answer_wrong"
    assert snapshot.question == "en:lock.unlock.question(terms=4 + 7 + 2)"
    assert setup.ui.random.index == 9
    assert (snapshot.answer, snapshot.confirm.enabled) == ("", False)
    assert setup.backend.worker.pending == []


def test_free_time_shows_its_countdown_and_the_end_button() -> None:
    setup = Setup(blocked=("a.com",))

    setup.click(ActionIdEnum.LOCK_FREE_START)
    setup.backend.worker.run_all()
    setup.backend.clock.advance(seconds=65)

    status = setup.status()
    assert status.state == "en:lock.state.free(time=00:43:55)"
    assert status.free.action is ActionIdEnum.LOCK_FREE_END
    assert status.free.enabled
    assert status.message.startswith("en:lock.message.free(time=")
    assert status.quota == "en:lock.quota.available(left=43,allowance=45,window=3)"


def test_free_time_over_and_a_declined_relock_say_when_it_is_asked_again() -> None:
    setup = Setup(blocked=("a.com",))
    setup.click(ActionIdEnum.LOCK_FREE_START)
    setup.backend.worker.run_all()
    setup.backend.hosts.refusals.append(ErrorCodeEnum.LOCK_ELEVATION_CANCELLED)
    setup.backend.clock.advance(seconds=30 * 60)
    setup.backend.engine.tick()
    setup.backend.worker.run_all()

    status = setup.status()

    assert status.state == "en:lock.state.free_over"
    assert status.message == "en:error.lock_elevation_cancelled"
    assert status.quota.startswith("en:lock.quota.exhausted(time=")


def test_a_refused_click_is_shown_until_the_state_changes() -> None:
    setup = Setup(blocked=("a.com",))
    setup.backend.engine.start_free_time()
    setup.backend.worker.run_all()
    setup.backend.clock.advance(seconds=30 * 60)
    setup.backend.engine.tick()
    setup.backend.worker.run_all()

    setup.click(ActionIdEnum.LOCK_FREE_START)

    assert setup.status().message == "en:error.lock_free_time_exhausted"
    assert not setup.status().free.enabled


def test_hosts_block_shows_unknown_then_the_file() -> None:
    stack = StorageStack()
    ui = LockUiStack(
        stack.translator, stack.gate, stack.renderer, blocked=("a.com", "www.a.com")
    )

    before = ui.hosts.build_snapshot()
    ui.backend.ready()
    after = ui.hosts.build_snapshot()

    assert before.rows[0] == ("en:lock.hosts.path", "en:lock.hosts.unknown")
    assert after.rows[0][1] == "C:/Windows/System32/drivers/etc/hosts"
    assert after.rows[2][1] == "en:lock.hosts.lock.on.other(count=2)"
    assert after.rows[3][1].endswith("hosts.concentrator.bak")


def test_hosts_block_says_no_lock_without_block() -> None:
    assert Setup().ui.hosts.build_snapshot().rows[2][1] == "en:lock.hosts.lock.off"


def test_top_sites_are_read_on_click() -> None:
    history = FakeBrowserHistory((UrlVisits(url="https://www.youtube.com/", visits=4),))
    setup = Setup(history=history)
    top = setup.ui.top_sites

    first = top.build_snapshot()
    top.on_action_requested(int(ActionIdEnum.LOCK_READ_HISTORY))
    reading = top.build_snapshot()
    setup.backend.worker.run_all()
    read = top.build_snapshot()

    assert (first.caption, first.table.rows, first.title) == (
        "en:lock.top.empty",
        (),
        "en:lock.top.title(hours=24)",
    )
    assert (reading.caption, reading.read.enabled) == ("en:lock.top.reading", False)
    assert [row.cells for row in read.table.rows] == [("1", "youtube.com", "4", "")]
    assert [button.tooltip for button in read.copy_buttons] == [
        "en:action.lock_copy_site.tooltip(site=youtube.com)"
    ]
    assert read.caption.startswith("en:lock.top.read_at(time=")


def test_a_failed_reading_is_shown_as_an_error() -> None:
    setup = Setup(
        history=FakeBrowserHistory(failure=ErrorCodeEnum.LOCK_HISTORY_FORMAT_UNKNOWN)
    )

    setup.ui.top_sites.on_action_requested(int(ActionIdEnum.LOCK_READ_HISTORY))
    setup.backend.worker.run_all()

    snapshot = setup.ui.top_sites.build_snapshot()
    assert (snapshot.caption, snapshot.caption_tone) == (
        "en:error.lock_history_format_unknown",
        RowToneEnum.ERROR,
    )


def test_the_page_refreshes_when_shown_and_ticks_only_while_visible() -> None:
    setup = Setup()
    calls = len(setup.backend.hosts.calls)

    setup.ui.status.on_page_changed(ShellPageEnum.FOCUS)
    setup.ui.status.on_tick()
    hidden = setup.stack.scheduler.pending_count
    setup.ui.status.on_page_changed(ShellPageEnum.LOCK)
    setup.backend.worker.run_all()
    setup.ui.status.on_tick()

    assert len(setup.backend.hosts.calls) == calls + 1
    assert setup.stack.scheduler.pending_count >= hidden


@pytest.mark.parametrize(
    "action", [ActionIdEnum.LOCK_READ_HISTORY, ActionIdEnum.TIMER_START]
)
def test_unhandled_actions_are_ignored(action: ActionIdEnum) -> None:
    setup = Setup()

    setup.ui.status.on_action_requested(int(ActionIdEnum.TIMER_START))
    setup.ui.top_sites.on_action_requested(int(ActionIdEnum.TIMER_START))
    setup.ui.unlock.on_action_requested(int(action))

    assert setup.backend.worker.pending == []


def test_another_data_file_shows_its_own_list() -> None:
    setup = Setup()
    setup.ui.sites.on_text_edited("draft.com")

    setup.ui.sites.on_data_replaced(UserDataReplacedEvent(path=Path("D:/other.toml")))

    assert not setup.ui.sites.build_snapshot().text


def test_copy_puts_the_site_of_the_row_in_the_clipboard() -> None:
    history = FakeBrowserHistory(
        (
            UrlVisits(url="https://www.youtube.com/", visits=4),
            UrlVisits(url="https://reddit.com/", visits=2),
        )
    )
    setup = Setup(history=history)
    top = setup.ui.top_sites
    top.on_action_requested(int(ActionIdEnum.LOCK_READ_HISTORY))
    setup.backend.worker.run_all()

    top.on_copy_requested("reddit.com")

    snapshot = top.build_snapshot()
    assert setup.ui.clipboard.texts == ["reddit.com"]
    assert snapshot.caption == "en:lock.top.copied(site=reddit.com)"
    assert not any(button.enabled for button in snapshot.copy_buttons)
    setup.stack.scheduler.advance(100)
    assert all(button.enabled for button in top.build_snapshot().copy_buttons)


def test_copy_of_a_site_not_listed_is_ignored_and_a_new_reading_clears_the_copy() -> (
    None
):
    setup = Setup(
        history=FakeBrowserHistory((UrlVisits(url="https://a.com/", visits=1),))
    )
    top = setup.ui.top_sites
    top.on_action_requested(int(ActionIdEnum.LOCK_READ_HISTORY))
    setup.backend.worker.run_all()

    top.on_copy_requested("evil.com")
    top.on_copy_requested("a.com")
    setup.stack.scheduler.advance(100)
    top.on_action_requested(int(ActionIdEnum.LOCK_READ_HISTORY))
    setup.backend.worker.run_all()

    assert setup.ui.clipboard.texts == ["a.com"]
    assert top.build_snapshot().caption.startswith("en:lock.top.read_at(")
