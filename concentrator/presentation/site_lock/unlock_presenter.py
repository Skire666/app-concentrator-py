"""Unlock dialog: the sum of a few numbers must be typed before the sites are unblocked."""

import logging
from collections.abc import Callable
from typing import Final

from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.unlock_challenges import UnlockChallenges
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_lock_rules import ANSWER_FIELD, SiteLockRules
from concentrator.presentation.common.action_button import action_button
from concentrator.presentation.common.action_gate import ActionGate
from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.common.ui_texts import UiTexts
from concentrator.presentation.ports.editor_dialog_port import EditorDialogPort
from concentrator.presentation.site_lock.lock_snapshots import UnlockSnapshot

_logger = logging.getLogger(__name__)

_NOT_ATTACHED: Final = "UnlockPresenter.attach() was not called"
TERM_SEPARATOR: Final = " + "


class UnlockPresenter:
    """Owns the question while the dialog is open; a wrong answer draws new numbers.

    Cancel, Escape and the close button close the dialog: the sites stay blocked.
    """

    def __init__(
        self, translator: TranslatorPort, gate: ActionGate, renderer: RenderCoordinator, challenges: UnlockChallenges
    ) -> None:
        """Create the presenter; the dialog comes with ``attach``.

        Args:
            translator: Current-language translator.
            gate: Runs every user action.
            renderer: Receives the render requests.
            challenges: Draws the numbers.
        """
        self._translator = translator
        self._texts = UiTexts(translator)
        self._gate = gate
        self._renderer = renderer
        self._challenges = challenges
        self._challenge = challenges.draw()
        self._answer = ""
        self._error = ""
        self._solved = False
        self._window: EditorDialogPort | None = None
        self._actions: dict[ActionIdEnum, Callable[[], ValidationResult]] = {
            ActionIdEnum.LOCK_UNLOCK_CONFIRM: self._confirm,
            ActionIdEnum.LOCK_UNLOCK_CANCEL: self._cancel,
        }

    def attach(self, window: EditorDialogPort) -> None:
        """Set the dialog (built with the main window).

        Args:
            window: The unlock dialog.
        """
        self._window = window

    def ask(self) -> bool:
        """Show the dialog with new numbers and wait for it to close.

        Returns:
            Whether the right answer was given.
        """
        self._challenge = self._challenges.draw()
        self._answer = ""
        self._error = ""
        self._solved = False
        self._attached_window().show_editor()
        _logger.info("Unlock question %s", "answered" if self._solved else "cancelled")
        return self._solved

    def build_snapshot(self) -> UnlockSnapshot:
        """Describe the dialog.

        Returns:
            The snapshot.
        """
        tr = self._translator.tr
        terms = TERM_SEPARATOR.join(str(term) for term in self._challenge.terms)
        return UnlockSnapshot(
            title=tr("lock.unlock.title"),
            explanation=tr("lock.unlock.explanation"),
            question=tr("lock.unlock.question", terms=terms),
            answer_label=tr("lock.unlock.answer"),
            answer=self._answer,
            error=self._error,
            confirm=action_button(
                self._texts, self._gate, ActionIdEnum.LOCK_UNLOCK_CONFIRM, enabled=bool(self._answer)
            ),
            cancel=action_button(self._texts, self._gate, ActionIdEnum.LOCK_UNLOCK_CANCEL),
        )

    def on_answer_edited(self, text: str) -> None:
        """Handle a change of the answer field (digits only).

        Args:
            text: Answer as typed.
        """
        self._answer = text.strip()
        self._renderer.request(RenderSectionEnum.LOCK_UNLOCK)

    def on_action_requested(self, action_value: int) -> None:
        """Handle a button of the dialog.

        Args:
            action_value: ``ActionIdEnum`` value emitted by the panel.
        """
        action = ActionIdEnum.parse(action_value)
        operation = self._actions.get(action)
        if operation is None:
            _logger.warning("Unlock dialog action %s (%d) is not handled", action.name, action_value)
            return
        self._gate.run(action, operation)
        self._renderer.request(RenderSectionEnum.LOCK_UNLOCK)

    def _confirm(self) -> ValidationResult:
        """Check the answer: close on the right one, ask new numbers otherwise.

        Returns:
            Success, or ``LOCK_ANSWER_WRONG``.
        """
        answer = int(self._answer) if self._answer.isdecimal() else None
        result = SiteLockRules.validate_answer(self._challenge, answer)
        if result.is_failure:
            self._error = self._texts.field_message(result, ANSWER_FIELD)
            self._challenge = self._challenges.draw()
            self._answer = ""
            return result
        self._solved = True
        self._attached_window().close_editor()
        return result

    def _cancel(self) -> ValidationResult:
        """Close the dialog; the sites stay blocked.

        Returns:
            Success.
        """
        self._attached_window().close_editor()
        return ValidationResult.success()

    def _attached_window(self) -> EditorDialogPort:
        """The dialog.

        Returns:
            The dialog given to ``attach``.

        Raises:
            RuntimeError: If ``attach`` was not called (a wiring error).
        """
        if self._window is None:
            raise RuntimeError(_NOT_ATTACHED)
        return self._window
