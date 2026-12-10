"""Texts of the state, the free time and the outcome shown on the Lock page."""

from datetime import datetime
from typing import Final

from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.site_lock_engine import SiteLockView
from concentrator.application.site_lock.site_lock_operation_enum import SiteLockOperationEnum
from concentrator.application.site_lock.site_lock_queries import SiteLockQueries
from concentrator.domain.common.severity_enum import SeverityEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_lock_state_enum import SiteLockStateEnum
from concentrator.presentation.common.date_time_formatter import DateTimeFormatter
from concentrator.presentation.common.duration_formatter import clock_text
from concentrator.presentation.common.row_tone_enum import RowToneEnum
from concentrator.presentation.common.ui_texts import UiTexts

SECONDS_PER_MINUTE: Final = 60
SECONDS_PER_HOUR: Final = 3600
ELEVATED_OPERATIONS: Final = frozenset(
    {SiteLockOperationEnum.LOCK, SiteLockOperationEnum.UNLOCK, SiteLockOperationEnum.FREE, SiteLockOperationEnum.RELOCK}
)
_STATE_KEYS: Final = {
    SiteLockStateEnum.UNSET: "lock.state.reading",
    SiteLockStateEnum.UNKNOWN: "lock.state.unknown",
    SiteLockStateEnum.UNLOCKED: "lock.state.unlocked",
    SiteLockStateEnum.LOCKED: "lock.state.locked",
}
_DONE_KEYS: Final = {
    SiteLockOperationEnum.LOCK: "lock.message.locked",
    SiteLockOperationEnum.RELOCK: "lock.message.locked",
    SiteLockOperationEnum.UNLOCK: "lock.message.unlocked",
}

type Message = tuple[str, RowToneEnum]
NO_MESSAGE: Final[Message] = ("", RowToneEnum.NORMAL)


class LockTexts:
    """Formats the view of the lock engine."""

    def __init__(self, translator: TranslatorPort, formatter: DateTimeFormatter, queries: SiteLockQueries) -> None:
        """Create the helper.

        Args:
            translator: Current-language translator.
            formatter: Local times.
            queries: Free time taken and its bounds.
        """
        self._translator = translator
        self._texts = UiTexts(translator)
        self._formatter = formatter
        self._queries = queries

    def state(self, view: SiteLockView, now: datetime) -> str:
        """Describe the state.

        Args:
            view: Engine state.
            now: Current instant.

        Returns:
            The state line.
        """
        tr = self._translator.tr
        if view.busy and view.operation in ELEVATED_OPERATIONS:
            return tr("lock.state.waiting")
        if view.busy:
            return tr("lock.state.reading")
        if view.state is not SiteLockStateEnum.FREE:
            return tr(_STATE_KEYS.get(view.state, "lock.state.unknown"))
        left = int((view.free_until - now).total_seconds()) if view.free_until is not None else 0
        if left <= 0:
            return tr("lock.state.free_over")
        return tr("lock.state.free", time=clock_text(left))

    def quota(self, now: datetime) -> str:
        """Describe the free time available.

        Args:
            now: Current instant.

        Returns:
            What is left of the allowance and when it is all back, or when free time comes back.
        """
        quota = self._queries.quota
        available_at = self._queries.next_available_at(now)
        if available_at is not None:
            return self._translator.tr("lock.quota.exhausted", time=self._formatter.time(available_at))
        left = self._queries.remaining_seconds(now) // SECONDS_PER_MINUTE
        allowance = quota.allowance_seconds // SECONDS_PER_MINUTE
        cycle_end = self._queries.cycle_ends_at(now)
        if cycle_end is not None:
            time = self._formatter.time(cycle_end)
            return self._translator.tr("lock.quota.cycle", left=left, allowance=allowance, time=time)
        window = quota.window_seconds // SECONDS_PER_HOUR
        return self._translator.tr("lock.quota.available", left=left, allowance=allowance, window=window)

    def message(self, view: SiteLockView, refusal: ValidationResult) -> Message:
        """Describe the outcome of the last change, or what to do now.

        Args:
            view: Engine state.
            refusal: Outcome of the last refused click (shown until the state changes).

        Returns:
            The text and its tone.
        """
        if refusal.is_failure:
            return self._issue(refusal)
        if view.busy:
            waiting = view.operation in ELEVATED_OPERATIONS
            return (self._translator.tr("lock.message.waiting"), RowToneEnum.NORMAL) if waiting else NO_MESSAGE
        if view.outcome.is_failure or view.outcome.has_warnings:
            return self._issue(view.outcome)
        if view.state is SiteLockStateEnum.FREE and view.retry_at is not None:
            return self._translator.tr(
                "lock.message.retry", time=self._formatter.time(view.retry_at)
            ), RowToneEnum.WARNING
        if view.operation is SiteLockOperationEnum.FREE and view.free_until is not None:
            return self._translator.tr(
                "lock.message.free", time=self._formatter.time(view.free_until)
            ), RowToneEnum.NORMAL
        key = _DONE_KEYS.get(view.operation)
        return (self._translator.tr(key), RowToneEnum.NORMAL) if key is not None else NO_MESSAGE

    def _issue(self, result: ValidationResult) -> Message:
        """Describe the first failure, else the first warning.

        Args:
            result: Outcome with at least one failure or warning.

        Returns:
            The message and its tone.
        """
        issue = result.first_failure or next(issue for issue in result.issues if issue.severity is SeverityEnum.WARNING)
        tone = RowToneEnum.ERROR if issue.is_failure else RowToneEnum.WARNING
        return self._texts.issue_message(issue), tone
