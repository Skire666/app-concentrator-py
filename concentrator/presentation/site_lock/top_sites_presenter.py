"""Most visited sites block of the Lock page (Chrome history of the last hours), with a "Copy" button per site."""

import logging
from typing import Final

from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.site_lock_events import TopSitesChangedEvent
from concentrator.application.site_lock.top_sites_query import TopSitesQuery
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.presentation.common.action_button import action_button
from concentrator.presentation.common.action_gate import ActionGate
from concentrator.presentation.common.action_id_enum import ActionIdEnum
from concentrator.presentation.common.button_snapshot import ButtonSnapshot
from concentrator.presentation.common.date_time_formatter import DateTimeFormatter
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.common.row_tone_enum import RowToneEnum
from concentrator.presentation.common.table_snapshot import TableRowSnapshot, TableSnapshot
from concentrator.presentation.common.ui_texts import UiTexts
from concentrator.presentation.ports.clipboard_port import ClipboardPort
from concentrator.presentation.site_lock.lock_snapshots import TopSitesSnapshot
from concentrator.presentation.site_lock.lock_texts import SECONDS_PER_HOUR

_logger = logging.getLogger(__name__)

COPY_COLUMN_TITLE: Final = ""


class TopSitesPresenter:
    """Builds ``LOCK_TOP_SITES``; "Read Chrome history" reads on the writer thread, "Copy" copies a site."""

    def __init__(
        self,
        translator: TranslatorPort,
        gate: ActionGate,
        renderer: RenderCoordinator,
        query: TopSitesQuery,
        formatter: DateTimeFormatter,
        clipboard: ClipboardPort,
    ) -> None:
        """Create the presenter.

        Args:
            translator: Current-language translator.
            gate: Runs every user action.
            renderer: Receives the render requests.
            query: Reads and ranks the visits.
            formatter: Local times.
            clipboard: Receives the copied site.
        """
        self._translator = translator
        self._texts = UiTexts(translator)
        self._gate = gate
        self._renderer = renderer
        self._query = query
        self._formatter = formatter
        self._clipboard = clipboard
        self._copied = ""

    def build_snapshot(self) -> TopSitesSnapshot:
        """Describe the block.

        Returns:
            The snapshot.
        """
        tr = self._translator.tr
        view = self._query.view()
        hours = self._query.defaults.history_seconds // SECONDS_PER_HOUR
        rows = tuple(
            TableRowSnapshot(key=site.host, cells=(str(rank), site.host, str(site.visits), ""))
            for rank, site in enumerate(view.sites, start=1)
        )
        table = TableSnapshot(
            columns=(
                tr("lock.top.column.rank"),
                tr("lock.top.column.site"),
                tr("lock.top.column.visits"),
                COPY_COLUMN_TITLE,
            ),
            rows=rows,
        )
        caption, tone = self._caption()
        return TopSitesSnapshot(
            title=tr("lock.top.title", hours=hours),
            read=action_button(self._texts, self._gate, ActionIdEnum.LOCK_READ_HISTORY, enabled=not view.busy),
            caption=caption,
            caption_tone=tone,
            table=table,
            copy_buttons=tuple(self._copy_button(site.host) for site in view.sites),
        )

    def on_action_requested(self, action_value: int) -> None:
        """Handle "Read Chrome history".

        Args:
            action_value: ``ActionIdEnum`` value emitted by the panel.
        """
        action = ActionIdEnum.parse(action_value)
        if action is not ActionIdEnum.LOCK_READ_HISTORY:
            _logger.warning("Top sites action %s (%d) is not handled", action.name, action_value)
            return
        self._gate.run(action, self._query.read)
        self._renderer.request(RenderSectionEnum.LOCK_TOP_SITES)

    def on_copy_requested(self, host: str) -> None:
        """Handle the "Copy" button of a row.

        Args:
            host: Site of the row (its key).
        """
        if host not in {site.host for site in self._query.view().sites}:
            _logger.warning("Copy of a site that is not listed ignored")
            return
        self._gate.run(ActionIdEnum.LOCK_COPY_SITE, lambda: self._copy(host))
        self._renderer.request(RenderSectionEnum.LOCK_TOP_SITES)

    def on_top_sites_changed(self, _event: TopSitesChangedEvent) -> None:
        """Re-render after a reading started, ended or failed.

        Args:
            _event: Published by the query.
        """
        self._copied = ""
        self._renderer.request(RenderSectionEnum.LOCK_TOP_SITES)

    def _copy(self, host: str) -> ValidationResult:
        """Put a site in the clipboard (the site is not logged).

        Args:
            host: Site to copy.

        Returns:
            Success.
        """
        self._clipboard.set_text(host)
        self._copied = host
        _logger.info("Most visited site copied to the clipboard")
        return ValidationResult.success()

    def _copy_button(self, host: str) -> ButtonSnapshot:
        """Describe the "Copy" button of a row.

        Args:
            host: Site of the row.

        Returns:
            The button.
        """
        action = ActionIdEnum.LOCK_COPY_SITE
        return ButtonSnapshot(
            text=self._texts.action_label(action),
            tooltip=self._texts.action_tooltip(action, site=host),
            enabled=not self._gate.is_busy(action),
            visible=True,
            action=action,
        )

    def _caption(self) -> tuple[str, RowToneEnum]:
        """Describe the last reading.

        Returns:
            The text and its tone.
        """
        view = self._query.view()
        failure = view.outcome.first_failure
        if view.busy:
            return self._translator.tr("lock.top.reading"), RowToneEnum.NORMAL
        if failure is not None:
            return self._texts.issue_message(failure), RowToneEnum.ERROR
        if self._copied:
            return self._translator.tr("lock.top.copied", site=self._copied), RowToneEnum.NORMAL
        if view.read_at is None:
            return self._translator.tr("lock.top.empty"), RowToneEnum.NORMAL
        return self._translator.tr("lock.top.read_at", time=self._formatter.time(view.read_at)), RowToneEnum.NORMAL
