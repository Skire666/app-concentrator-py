"""The dialogs run over the main window (ADR-036), given to their presenters once the window exists."""

from concentrator.application.common.app_config import AppConfig
from concentrator.bootstrap.shell_services import ShellServices
from concentrator.bootstrap.site_lock import attach_lock_dialog
from concentrator.bootstrap.timer import TimerServices
from concentrator.bootstrap.timer_extras import TimerExtras
from concentrator.bootstrap.todo import attach_todo_dialogs
from concentrator.presentation.common.render_coordinator import RenderCoordinator
from concentrator.presentation.shell.main_window_presenters import MainWindowPresenters
from concentrator.presentation.timer.timer_layout import TimerLayout
from concentrator.ui.support.modal_host import ModalHost
from concentrator.ui.support.qt_dialog_service import QtDialogService
from concentrator.ui.windows.chime_settings_dialog import ChimeSettingsWindow
from concentrator.ui.windows.main_window import MainWindow
from concentrator.ui.windows.preset_edit_dialog import PresetEditWindow
from concentrator.ui.windows.timer_edit_dialog import TimerEditWindow


def attach_dialogs(
    window: MainWindow,
    config: AppConfig,
    presenters: MainWindowPresenters,
    timer: tuple[TimerServices, TimerExtras],
    services: ShellServices,
) -> QtDialogService:
    """Give the presenters the window and its dialogs, all run over the window (ADR-036).

    The startup dialogs move over the window too: the settings page runs the recovery dialog.

    Args:
        window: Main window.
        config: Loaded configuration.
        presenters: Presenters of the window.
        timer: Timer services and timer extras (edit, favorite and chime dialogs).
        services: Core services and the startup flow.

    Returns:
        The dialog service of the window.
    """
    renderer = services.core.renderer
    host = ModalHost.create(window, config.ui.dialog_overlay_opacity_percent)
    dialogs = QtDialogService(host)
    presenters.shutdown.attach(dialogs)
    presenters.settings.attach(dialogs)
    _attach_timer_dialogs(timer, (host, dialogs), renderer, config)
    attach_lock_dialog(presenters.lock, host, renderer, config.ui.dialog_spacing_px)
    attach_todo_dialogs(presenters.todo, host, (dialogs, presenters.shutdown.is_session_ending), services.core, config)
    if services.startup is not None:
        services.startup.dialogs.move_to_window(host)
        services.startup.presenter.attach_session(services.startup.dialogs, dialogs)
    return dialogs


def _attach_timer_dialogs(
    timer: tuple[TimerServices, TimerExtras],
    over: tuple[ModalHost, QtDialogService],
    renderer: RenderCoordinator,
    config: AppConfig,
) -> None:
    """Give the timer, favorite and chime presenters their dialogs.

    Args:
        timer: Timer services and timer extras.
        over: The main window's modal host and dialog service.
        renderer: Render coordinator.
        config: Loaded configuration (sizes of the dialogs).
    """
    timer_services, extras = timer
    host, dialogs = over
    layout = TimerLayout.from_ui_section(config.ui)
    timer_services.editor.attach(TimerEditWindow(timer_services.editor, renderer, host, layout), dialogs)
    extras.preset_editor.attach(PresetEditWindow(extras.preset_editor, renderer, host, layout))
    extras.presets.attach(dialogs)
    extras.chime_editor.attach(ChimeSettingsWindow(extras.chime_editor, renderer, host, layout), dialogs)
