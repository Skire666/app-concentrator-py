"""Snapshots of the Lock page panels and of the unlock dialog."""

from dataclasses import dataclass

from concentrator.presentation.common.button_snapshot import ButtonSnapshot
from concentrator.presentation.common.row_tone_enum import RowToneEnum
from concentrator.presentation.common.table_snapshot import TableSnapshot


@dataclass(frozen=True, slots=True, kw_only=True)
class LockStatusSnapshot:
    """State of the lock, free time left and the three buttons.

    Attributes:
        title: Section title.
        state: Blocked, unblocked, free time left, or waiting.
        quota: Free time available, or when it comes back.
        message: Outcome of the last change, or what to do now; ``""`` for none.
        message_tone: ``ERROR``, ``WARNING`` or ``NORMAL``.
        lock: "Lock".
        unlock: "Unlock...".
        free: "Free time", or "End free time" during the free time.
    """

    title: str
    state: str
    quota: str
    message: str
    message_tone: RowToneEnum
    lock: ButtonSnapshot
    unlock: ButtonSnapshot
    free: ButtonSnapshot


@dataclass(frozen=True, slots=True, kw_only=True)
class LockSitesSnapshot:
    """The editable list of sites.

    Attributes:
        caption: Field caption (with its mnemonic).
        text: The list, one site per line (the draft, or the stored list).
        placeholder: Hint of an empty list.
        read_only: Whether the list cannot be changed (blocked, free time, change running).
        hint: Why it is read-only, ``""`` otherwise.
        errors: Lines describing the problems of the list, ``Line 2: ...``.
    """

    caption: str
    text: str
    placeholder: str
    read_only: bool
    hint: str
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class HostsInfoSnapshot:
    """What the hosts file holds.

    Attributes:
        title: Section title.
        rows: Label and value of each line: file, last change, lock, copy.
    """

    title: str
    rows: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TopSitesSnapshot:
    """Most visited sites of the Chrome history.

    Attributes:
        title: Section title, with the period.
        read: "Read Chrome history".
        caption: When they were read, the reading in progress or why it failed.
        caption_tone: ``ERROR`` for a failure, ``NORMAL`` otherwise.
        table: Rank, site, visits, and an empty column holding the "Copy" button of each row.
        copy_buttons: "Copy" button of each row, in the order of the rows (the row key is the site).
    """

    title: str
    read: ButtonSnapshot
    caption: str
    caption_tone: RowToneEnum
    table: TableSnapshot
    copy_buttons: tuple[ButtonSnapshot, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class UnlockSnapshot:
    """The unlock question.

    Attributes:
        title: Dialog title.
        explanation: What to do.
        question: ``4 + 7 + 2 = ?``.
        answer_label: Caption of the answer field (with its mnemonic).
        answer: Answer as typed.
        error: Inline message after a wrong answer.
        confirm: "Unlock".
        cancel: "Cancel".
    """

    title: str
    explanation: str
    question: str
    answer_label: str
    answer: str
    error: str
    confirm: ButtonSnapshot
    cancel: ButtonSnapshot
