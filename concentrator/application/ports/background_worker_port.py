"""Runs blocking jobs away from the main thread: the single writer thread (``AGENTS.md`` section 6.4)."""

from collections.abc import Callable
from typing import Protocol


class BackgroundWorkerPort(Protocol):
    """Queue of jobs run one at a time, in submission order."""

    def submit[T](self, job: Callable[[], T], fallback: T, on_done: Callable[[T], None]) -> None:
        """Queue a job; ``on_done`` receives its result on the main thread.

        Args:
            job: Blocking work.
            fallback: Result used when the job raises (a programming error, reported).
            on_done: Called on the main thread with the result.
        """
        ...

    def run_sync[T](self, job: Callable[[], T], fallback: T, timeout_ms: int, timed_out: T) -> T:
        """Run a job and wait for it (shutdown).

        Args:
            job: Blocking work.
            fallback: Result used when the job raises.
            timeout_ms: Longest wait.
            timed_out: Result returned when the wait times out (the job keeps running).

        Returns:
            The job's result, ``fallback`` or ``timed_out``.
        """
        ...
