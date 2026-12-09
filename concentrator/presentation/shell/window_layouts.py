"""Every static size the main window needs, from ``concentrator.ini``."""

from dataclasses import dataclass

from concentrator.presentation.journal.journal_layout import JournalLayout
from concentrator.presentation.shell.shell_layout import ShellLayout
from concentrator.presentation.timer.timer_layout import TimerLayout
from concentrator.presentation.todo.todo_layout import TodoLayout


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowLayouts:
    """Sizes of the shell and of its pages.

    Attributes:
        shell: Window and module bar.
        timer: Timer digits, favorites and width of the Clock page.
        journal: Journal splitter and columns.
        todo: Focus page splitter, task columns and spacing of the TODO dialogs.
    """

    shell: ShellLayout
    timer: TimerLayout
    journal: JournalLayout
    todo: TodoLayout
