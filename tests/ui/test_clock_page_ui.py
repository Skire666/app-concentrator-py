"""The Clock page: timer, favorites and special options in a centered column (ADR-047).

The fake translator shows long catalog keys, so the width tests render only the snapshots they need.
"""

from dataclasses import replace
from typing import Final

import pytest
from pytestqt.qtbot import QtBot

from concentrator.domain.timer.timer_presets_collection import TimerPresetsCollection
from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.presentation.timer.timer_layout import TimerLayout
from concentrator.ui.windows.clock_page import ClockPage
from tests.fakes.app_config_factory import make_ui_section
from tests.fakes.timer_extras_factory import make_preset
from tests.fakes.timer_ui_stack import TimerUiStack
from tests.ui.shell_harness import ShellHarness

pytestmark = pytest.mark.ui
LAYOUT: Final = TimerLayout.from_ui_section(make_ui_section())
PAGE_SIZE: Final = (1300, 800)
WIDE_PAGE_WIDTH: Final = 2500
MAX_PRESETS: Final = 12


def _page(qtbot: QtBot, layout: TimerLayout) -> ClockPage:
    page = ClockPage(layout)
    qtbot.addWidget(page)
    return page


def _show(qtbot: QtBot, page: ClockPage) -> None:
    page.resize(*PAGE_SIZE)
    page.show()
    qtbot.waitExposed(page)


def test_clock_page_stacks_timer_favorites_and_options(qtbot: QtBot) -> None:
    harness = ShellHarness()
    qtbot.addWidget(harness.window)
    harness.window.resize(1400, 860)
    harness.window.show()
    qtbot.waitExposed(harness.window)
    harness.window.module_bar.button(ActionIdEnum.SHELL_SHOW_CLOCK).click()
    harness.turn()

    timer = harness.window.timer_panel.geometry()
    presets = harness.window.presets_panel.geometry()
    options = harness.window.special_options_panel.geometry()

    assert timer.bottom() < presets.top() < options.top()
    assert len(harness.window.presets_panel.preset_buttons) == 3
    assert harness.window.special_options_panel.chime_check_box.text() == "en:action.chime_toggle"


def test_column_is_centered_with_the_ini_width_when_its_content_is_narrower(qtbot: QtBot) -> None:
    page = _page(qtbot, LAYOUT)
    _show(qtbot, page)

    column = page.column.geometry()

    assert page.column.minimumSizeHint().width() < LAYOUT.page_width_px
    assert column.width() == LAYOUT.page_width_px
    assert abs(column.left() - (page.width() - column.right() - 1)) <= 1


def test_column_keeps_the_ini_width_on_a_very_wide_page(qtbot: QtBot) -> None:
    page = _page(qtbot, LAYOUT)
    _show(qtbot, page)

    page.resize(WIDE_PAGE_WIDTH, PAGE_SIZE[1])

    assert page.column.width() == LAYOUT.page_width_px


def test_column_narrows_with_the_page_down_to_its_content(qtbot: QtBot) -> None:
    page = _page(qtbot, LAYOUT)
    _show(qtbot, page)
    needed = page.column.minimumSizeHint().width()

    page.resize(needed + (LAYOUT.page_width_px - needed) // 2, PAGE_SIZE[1])

    assert needed <= page.column.width() < LAYOUT.page_width_px


def test_column_is_never_narrower_than_its_content(qtbot: QtBot) -> None:
    page = _page(qtbot, replace(LAYOUT, font_size_px=120, page_width_px=320))
    page.timer_panel.render_snapshot(TimerUiStack().presenter.build_snapshot())
    _show(qtbot, page)

    needed = page.column.minimumSizeHint().width()

    assert needed > 320
    assert page.column.width() >= needed
    assert page.timer_panel.digits.width() >= page.timer_panel.digits.minimumSizeHint().width()


def test_twelve_favorites_keep_every_row_when_the_timer_is_wider_than_the_ini_width(qtbot: QtBot) -> None:
    stack = TimerUiStack()
    stack.presets.presets = TimerPresetsCollection(
        make_preset(minutes, position, label=f"Deep work session {minutes}")
        for position, minutes in enumerate(range(1, MAX_PRESETS + 1))
    )
    page = _page(qtbot, LAYOUT)
    panel = page.presets_panel
    page.timer_panel.render_snapshot(stack.presenter.build_snapshot())
    panel.render_snapshot(stack.presets_presenter.build_snapshot())
    _show(qtbot, page)

    last = panel.preset_buttons[-1]

    assert page.timer_panel.minimumSizeHint().width() > LAYOUT.page_width_px
    assert len(panel.preset_buttons) == MAX_PRESETS
    assert panel.height() >= panel.heightForWidth(panel.width())
    assert last.mapTo(panel, last.rect().bottomLeft()).y() < panel.height()
