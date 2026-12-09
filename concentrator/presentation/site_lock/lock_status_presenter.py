"""State block of the Lock page: what is blocked, the free time, and the Lock, Unlock and Free time buttons."""

import logging
from collections.abc import Callable
from typing import Final

from concentrator.application.ports.clock_port import ClockPort
from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.site_lock_engine import SiteLockEngine, SiteLockView
from concentrator.application.site_lock.site_lock_events import SiteLockStatusChangedEvent
from concentrator.application.site_lock.site_lock_queries import SiteLockQueries
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_lock_rules import SITES_FIELD
from concentrator.domain.site_lock.site_lock_state_enum import SiteLockStateEnum
from concentrator.presentation.common.action_button import action_button
from concentrator.presentation.common.action_gate import ActionGate
from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.presentation.common.button_snapshot import ButtonSnapshot
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.common.ui_texts import UiTexts
from concentrator.presentation.shell.shell_page_enum import ShellPageEnum
from concentrator.presentation.site_lock.lock_sites_presenter import LockSitesPresenter
from concentrator.presentation.site_lock.lock_snapshots import LockStatusSnapshot
from concentrator.presentation.site_lock.lock_texts import SECONDS_PER_HOUR, SECONDS_PER_MINUTE, LockTexts
from concentrator.presentation.site_lock.unlock_presenter import UnlockPresenter

_logger = logging.getLogger(__name__)

LOCKABLE: Final = frozenset({SiteLockStateEnum.UNLOCKED, SiteLockStateEnum.UNKNOWN})
UNLOCKABLE: Final = frozenset({SiteLockStateEnum.LOCKED, SiteLockStateEnum.FREE})
PAGE_SECTIONS: Final = (RenderSectionEnum.LOCK_STATUS, RenderSectionEnum.LOCK_SITES, RenderSectionEnum.LOCK_HOSTS)


class LockStatusPresenter:
    """Builds ``LOCK_STATUS`` and handles its buttons; re-renders every tick while the page is shown."""

    def __init__(
        self,
        translator: TranslatorPort,
        gate: ActionGate,
        renderer: RenderCoordinator,
        *,
        engine: SiteLockEngine,
        queries: SiteLockQueries,
        texts: LockTexts,
        parts: tuple[LockSitesPresenter, UnlockPresenter],
        clock: ClockPort,
    ) -> None:
        """Create the presenter.

        Args:
            translator: Current-language translator.
            gate: Runs every user action.
            renderer: Receives the render requests.
            engine: The lock engine.
            queries: Free time taken and its bounds.
            texts: Texts of the state, the free time and the outcome.
            parts: The list of sites (its draft is locked) and the unlock question.
            clock: Current instants.
        """
        self._translator = translator
        self._ui_texts = UiTexts(translator)
        self._gate = gate
        self._renderer = renderer
        self._engine = engine
        self._queries = queries
        self._texts = texts
        self._sites, self._unlock = parts
        self._clock = clock
        self._visible = False
        self._refusal = ValidationResult.success()
        self._operations: dict[ActionIdEnum, Callable[[], ValidationResult]] = {
            ActionIdEnum.LOCK_APPLY: self._lock,
            ActionIdEnum.LOCK_UNLOCK: self._ask_and_unlock,
            ActionIdEnum.LOCK_FREE_START: engine.start_free_time,
            ActionIdEnum.LOCK_FREE_END: engine.end_free_time,
        }

    def build_snapshot(self) -> LockStatusSnapshot:
        """Describe the state block now.

        Returns:
            The snapshot.
        """
        view = self._engine.view()
        now = self._clock.now_utc()
        message, tone = self._texts.message(view, self._refusal)
        idle = not view.busy
        return LockStatusSnapshot(
            title=self._translator.tr("lock.state.title"),
            state=self._texts.state(view, now),
            quota=self._texts.quota(now),
            message=message,
            message_tone=tone,
            lock=action_button(
                self._ui_texts, self._gate, ActionIdEnum.LOCK_APPLY, enabled=idle and view.state in LOCKABLE
            ),
            unlock=action_button(
                self._ui_texts, self._gate, ActionIdEnum.LOCK_UNLOCK, enabled=idle and view.state in UNLOCKABLE
            ),
            free=self._free_button(view),
        )

    def on_action_requested(self, action_value: int) -> None:
        """Handle the Lock, Unlock and Free time buttons.

        Args:
            action_value: ``ActionIdEnum`` value emitted by the panel.
        """
        action = ActionIdEnum.parse(action_value)
        operation = self._operations.get(action)
        if operation is None:
            _logger.warning("Lock action %s (%d) is not handled", action.name, action_value)
            return
        result = self._gate.run(action, operation, interactive=action is ActionIdEnum.LOCK_UNLOCK)
        failure = result.first_failure
        self._refusal = result if failure is not None and not failure.field.startswith(SITES_FIELD) else self._refusal
        if result.is_failure:
            _logger.info("Lock action %s refused: %s", action.name, [code.name for code in result.error_codes])
        self._renderer.request(RenderSectionEnum.LOCK_STATUS)

    def on_status_changed(self, _event: SiteLockStatusChangedEvent) -> None:
        """Re-render the page after the engine changed state.

        Args:
            _event: Published by the lock engine.
        """
        self._refusal = ValidationResult.success()
        self._renderer.request(*PAGE_SECTIONS)

    def on_tick(self) -> None:
        """Re-render the countdown and the free time while the page is shown (heartbeat)."""
        if self._visible:
            self._renderer.request(RenderSectionEnum.LOCK_STATUS)

    def on_page_changed(self, page: ShellPageEnum) -> None:
        """Read the hosts file again each time the Lock page is shown.

        Args:
            page: Page now shown.
        """
        self._visible = page is ShellPageEnum.LOCK
        if self._visible:
            self._engine.refresh()

    def _lock(self) -> ValidationResult:
        """Store the list typed and block its sites.

        Returns:
            The outcome of the request; the problems of the list are shown under it.
        """
        result = self._engine.lock(self._sites.draft_text().splitlines())
        self._sites.show_result(result)
        return result

    def _ask_and_unlock(self) -> ValidationResult:
        """Ask the unlock question, then remove the block.

        Returns:
            The outcome, or skipped when the question was cancelled.
        """
        if not self._unlock.ask():
            return ValidationResult.skipped()
        return self._engine.unlock()

    def _free_button(self, view: SiteLockView) -> ButtonSnapshot:
        """Describe the free time button: "Free time", or "End free time" during the free time.

        Args:
            view: Engine state.

        Returns:
            The button.
        """
        idle = not view.busy
        if view.state is SiteLockStateEnum.FREE:
            return action_button(self._ui_texts, self._gate, ActionIdEnum.LOCK_FREE_END, enabled=idle)
        quota = self._queries.quota
        can_start = self._queries.free_time().can_start(self._clock.now_utc(), quota)
        action = ActionIdEnum.LOCK_FREE_START
        return ButtonSnapshot(
            text=self._ui_texts.action_label(action),
            tooltip=self._ui_texts.action_tooltip(
                action,
                allowance=quota.allowance_seconds // SECONDS_PER_MINUTE,
                window=quota.window_seconds // SECONDS_PER_HOUR,
            ),
            enabled=idle and view.state is SiteLockStateEnum.LOCKED and can_start and not self._gate.is_busy(action),
            visible=True,
            action=action,
        )
