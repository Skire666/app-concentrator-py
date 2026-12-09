"""The Lock page and the unlock dialog with real widgets (offscreen)."""

import pytest
from PySide6.QtCore import QTimer
from pytestqt.qtbot import QtBot

from concentrator.domain.site_lock.site_usage import UrlVisits
from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.ui.support.modal_host import ScreenDialogRunner
from concentrator.ui.windows.unlock_dialog import UnlockWindow
from tests.fakes.lock_ui_stack import LockUiStack
from tests.fakes.storage_stack import StorageStack
from tests.ui.shell_harness import ShellHarness

pytestmark = pytest.mark.ui


@pytest.fixture
def harness(qtbot: QtBot) -> ShellHarness:
    harness = ShellHarness()
    qtbot.addWidget(harness.window)
    harness.window.module_bar.button(ActionIdEnum.SHELL_SHOW_LOCK).click()
    harness.turn()
    harness.lock.backend.worker.run_all()
    harness.turn()
    return harness


def _settle(harness: ShellHarness) -> None:
    harness.lock.backend.worker.run_all()
    harness.scheduler.advance(100)
    harness.turn()


def test_lock_page_is_second_and_shows_the_state(harness: ShellHarness) -> None:
    page = harness.window.lock_page

    assert harness.window.current_page_index == 1
    assert page.status_panel.state_label.text() == "en:lock.state.unlocked"
    assert page.status_panel.lock_button.isEnabled()
    assert not page.status_panel.unlock_button.isEnabled()
    assert not page.sites_panel.editor.isReadOnly()
    assert page.hosts_panel.values[0] == "C:/Windows/System32/drivers/etc/hosts"
    assert page.top_sites_panel.caption_label.text() == "en:lock.top.empty"


def test_typing_then_lock_blocks_the_sites_and_freezes_the_list(harness: ShellHarness) -> None:
    status = harness.window.lock_page.status_panel
    sites = harness.window.lock_page.sites_panel

    sites.editor.setPlainText("www.youtube.com")
    status.lock_button.click()
    harness.turn()
    assert status.state_label.text() == "en:lock.state.waiting"
    _settle(harness)

    assert harness.lock.backend.hosts.blocked == ("www.youtube.com", "youtube.com")
    assert status.state_label.text() == "en:lock.state.locked"
    assert sites.editor.isReadOnly()
    assert sites.hint_label.text() == "en:lock.sites.read_only"
    assert status.unlock_button.isEnabled()
    assert status.free_button.text() == "en:action.lock_free_start"


def test_an_invalid_line_is_shown_under_the_list(harness: ShellHarness) -> None:
    sites = harness.window.lock_page.sites_panel

    sites.editor.setPlainText("192.168.1.1")
    harness.window.lock_page.status_panel.lock_button.click()
    harness.turn()

    assert not sites.errors_label.isHidden()
    assert "lock_site_ip_address" in sites.errors_label.text()
    assert sites.editor.property("invalid") is True


def test_free_time_turns_the_button_into_end_free_time(qtbot: QtBot) -> None:
    harness = ShellHarness()
    qtbot.addWidget(harness.window)
    harness.lock.backend.hosts.blocked = ("a.com",)
    harness.window.module_bar.button(ActionIdEnum.SHELL_SHOW_LOCK).click()
    harness.turn()
    _settle(harness)
    status = harness.window.lock_page.status_panel

    status.free_button.click()
    harness.turn()
    _settle(harness)

    assert status.free_button.text() == "en:action.lock_free_end"
    assert status.state_label.text().startswith("en:lock.state.free(time=")


def test_read_chrome_history_fills_the_table(qtbot: QtBot) -> None:
    harness = ShellHarness()
    qtbot.addWidget(harness.window)
    harness.lock.backend.history.visits = (
        UrlVisits(url="https://www.youtube.com/", visits=3),
        UrlVisits(url="https://reddit.com/", visits=2),
    )
    top = harness.window.lock_page.top_sites_panel

    top.read_button.click()
    harness.turn()
    _settle(harness)

    assert top.model.rowCount() == 2
    assert top.caption_label.text().startswith("en:lock.top.read_at(")


def test_unlock_dialog_asks_again_after_a_wrong_answer(qtbot: QtBot) -> None:
    stack = StorageStack()
    lock = LockUiStack(stack.translator, stack.gate, stack.renderer)
    window = UnlockWindow(lock.unlock, stack.renderer, ScreenDialogRunner(), 10)
    qtbot.addWidget(window.dialog)
    lock.unlock.attach(window)
    panel = window.dialog.panel
    seen: list[tuple[str, str]] = []

    def answer() -> None:
        panel.answer_input.textEdited.emit("12")
        stack.scheduler.run_pending()
        panel.confirm_button.click()
        stack.scheduler.advance(100)
        seen.append((panel.question_label.text(), panel.error_label.text()))
        panel.answer_input.textEdited.emit("13")
        stack.scheduler.run_pending()
        panel.confirm_button.click()

    QTimer.singleShot(0, answer)
    solved = lock.unlock.ask()

    assert solved
    assert seen == [("en:lock.unlock.question(terms=4 + 7 + 2)", "en:error.lock_answer_wrong")]
    assert window.dialog.windowTitle() == "en:lock.unlock.title"


def test_copy_button_of_a_row_copies_its_site(qtbot: QtBot) -> None:
    harness = ShellHarness()
    qtbot.addWidget(harness.window)
    harness.lock.backend.history.visits = (
        UrlVisits(url="https://www.youtube.com/", visits=3),
        UrlVisits(url="https://reddit.com/", visits=2),
    )
    top = harness.window.lock_page.top_sites_panel
    top.read_button.click()
    harness.turn()
    _settle(harness)

    second = top.copy_button(1)
    assert second is not None
    assert second.text() == "en:action.lock_copy_site"
    second.click()
    harness.turn()

    assert harness.lock.clipboard.texts == ["reddit.com"]
    assert top.caption_label.text() == "en:lock.top.copied(site=reddit.com)"
    assert top.copy_button(2) is None
