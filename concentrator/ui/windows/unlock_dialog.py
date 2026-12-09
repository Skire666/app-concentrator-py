"""Unlock dialog, run over the main window by ``ModalHost`` (ADR-036)."""

from typing import override

from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget

from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.common.render_section_enum import RenderSectionEnum
from concentrator.presentation.ports.editor_dialog_port import EditorDialogPort
from concentrator.presentation.site_lock.lock_snapshots import UnlockSnapshot
from concentrator.presentation.site_lock.unlock_presenter import UnlockPresenter
from concentrator.ui.panels.unlock_form_panel import UnlockFormPanel
from concentrator.ui.support.modal_host import DialogRunner


class UnlockDialog(QDialog):
    """Hosts the form panel; Cancel, Escape and the title bar button close it (the sites stay blocked)."""

    def __init__(self, spacing_px: int, parent: QWidget | None) -> None:
        """Build the dialog (not shown).

        Args:
            spacing_px: ``ui.dialog_spacing_px``.
            parent: Main window (Qt centers the dialog on it).
        """
        super().__init__(parent)
        self._panel = UnlockFormPanel(spacing_px, self)
        QVBoxLayout(self).addWidget(self._panel)

    @property
    def panel(self) -> UnlockFormPanel:
        """The form panel."""
        return self._panel

    def render_snapshot(self, snapshot: UnlockSnapshot) -> None:
        """Show the title and the question.

        Args:
            snapshot: Dialog state.
        """
        self.setWindowTitle(snapshot.title)
        self._panel.render_snapshot(snapshot)


class UnlockWindow(EditorDialogPort):
    """``EditorDialogPort`` on one ``UnlockDialog``, wired to its presenter."""

    def __init__(
        self, presenter: UnlockPresenter, renderer: RenderCoordinator, runner: DialogRunner, spacing_px: int
    ) -> None:
        """Build the dialog, connect its panel and register ``LOCK_UNLOCK``.

        Args:
            presenter: Unlock dialog presenter.
            renderer: Render coordinator.
            runner: The main window's modal host.
            spacing_px: ``ui.dialog_spacing_px``.
        """
        self._renderer = renderer
        self._runner = runner
        self._dialog = UnlockDialog(spacing_px, runner.parent)
        panel = self._dialog.panel
        panel.answer_edited.connect(presenter.on_answer_edited)
        panel.action_requested.connect(presenter.on_action_requested)
        renderer.register(RenderSectionEnum.LOCK_UNLOCK, presenter.build_snapshot, self._dialog.render_snapshot)

    @property
    def dialog(self) -> UnlockDialog:
        """The dialog (for tests)."""
        return self._dialog

    @override
    def show_editor(self) -> None:
        self._renderer.request(RenderSectionEnum.LOCK_UNLOCK)
        self._renderer.flush()
        self._dialog.panel.answer_input.setFocus()
        self._runner.run(self._dialog)

    @override
    def close_editor(self) -> None:
        self._dialog.done(QDialog.DialogCode.Accepted)
