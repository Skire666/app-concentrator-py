"""The list of sites of the Lock page: a draft while unblocked, the stored list otherwise."""

from typing import Final

from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.site_lock_engine import SiteLockEngine
from concentrator.application.site_lock.site_lock_events import SiteLockChangedEvent
from concentrator.application.site_lock.site_lock_queries import SiteLockQueries
from concentrator.application.storage.storage_events import UserDataReplacedEvent
from concentrator.domain.common.validation_issue import ValidationIssue
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_lock_rules import SITES_FIELD
from concentrator.domain.site_lock.site_lock_state_enum import SiteLockStateEnum
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.common.ui_texts import UiTexts
from concentrator.presentation.site_lock.lock_snapshots import LockSitesSnapshot

LINE_BREAK: Final = "\n"
FIELD_SEPARATOR: Final = "."
_EDITABLE: Final = frozenset({SiteLockStateEnum.UNLOCKED, SiteLockStateEnum.UNKNOWN, SiteLockStateEnum.UNSET})


class LockSitesPresenter:
    """Builds ``LOCK_SITES``; the list can be changed only while the sites are not blocked."""

    def __init__(
        self, translator: TranslatorPort, renderer: RenderCoordinator, engine: SiteLockEngine, queries: SiteLockQueries
    ) -> None:
        """Create the presenter.

        Args:
            translator: Current-language translator.
            renderer: Receives the render requests.
            engine: State of the lock (the list is read-only while blocked).
            queries: Stored list.
        """
        self._translator = translator
        self._texts = UiTexts(translator)
        self._renderer = renderer
        self._engine = engine
        self._queries = queries
        self._draft: str | None = None
        self._result = ValidationResult.success()

    def build_snapshot(self) -> LockSitesSnapshot:
        """Describe the list.

        Returns:
            The snapshot.
        """
        tr = self._translator.tr
        view = self._engine.view()
        read_only = view.busy or view.state not in _EDITABLE
        return LockSitesSnapshot(
            caption=tr("lock.sites.caption"),
            text=self.draft_text(),
            placeholder=tr("lock.sites.placeholder"),
            read_only=read_only,
            hint=tr("lock.sites.read_only") if read_only and not view.busy else "",
            errors=tuple(self._line(issue) for issue in self._result.issues),
        )

    def draft_text(self) -> str:
        """Return the list as shown: the draft being typed, or the stored list.

        Returns:
            One site per line.
        """
        if self._draft is not None:
            return self._draft
        return LINE_BREAK.join(self._queries.sites().lines)

    def on_text_edited(self, text: str) -> None:
        """Keep what the user types (stored only when locking).

        Args:
            text: Whole list as typed.
        """
        self._draft = text
        self._renderer.request(RenderSectionEnum.LOCK_SITES)

    def show_result(self, result: ValidationResult) -> None:
        """Show the problems of the list after a lock request; once stored, the list is shown as stored.

        Args:
            result: Outcome of the lock request (rule failures, duplicate warnings).
        """
        self._result = ValidationResult.of(*(issue for issue in result.issues if issue.field.startswith(SITES_FIELD)))
        if result.is_success:
            self._draft = None
        self._renderer.request(RenderSectionEnum.LOCK_SITES)

    def on_site_lock_changed(self, _event: SiteLockChangedEvent) -> None:
        """Re-render after the stored list changed.

        Args:
            _event: Published by the lock use cases.
        """
        self._renderer.request(RenderSectionEnum.LOCK_SITES)

    def on_data_replaced(self, _event: UserDataReplacedEvent) -> None:
        """Show the list of the data file now open.

        Args:
            _event: Published when another data file was opened.
        """
        self._draft = None
        self._result = ValidationResult.success()
        self._renderer.request(RenderSectionEnum.LOCK_SITES)

    def _line(self, issue: ValidationIssue) -> str:
        """Describe one issue, with the number of its line in the text.

        Args:
            issue: Issue on ``sites`` or ``sites.<index>`` (index among the non-blank lines).

        Returns:
            ``Line 3: ...``, or the message alone for the whole list.
        """
        message = self._texts.issue_message(issue)
        index_text = issue.field.removeprefix(SITES_FIELD + FIELD_SEPARATOR)
        if not index_text.isdecimal():
            return message
        filled = [number for number, line in enumerate(self.draft_text().splitlines(), start=1) if line.strip()]
        index = int(index_text)
        if index >= len(filled):
            return message
        return self._translator.tr("lock.sites.line_error", line=filled[index], message=message)
