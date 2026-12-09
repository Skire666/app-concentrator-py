"""Fakes of the Lock page ports: hosts file, writer thread, browser history, random numbers."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, override

from concentrator.application.ports.background_worker_port import BackgroundWorkerPort
from concentrator.application.ports.browser_history_port import BrowserHistoryPort
from concentrator.application.ports.hosts_file_port import HostsFilePort, HostsFileStatus
from concentrator.application.ports.random_number_port import RandomNumberPort
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_usage import UrlVisits

HOSTS_PATH: Final = Path("C:/Windows/System32/drivers/etc/hosts")
BACKUP_PATH: Final = Path("C:/Windows/System32/drivers/etc/hosts.concentrator.bak")
MODIFIED_AT: Final = datetime(2026, 11, 6, 8, 30, tzinfo=UTC)


class FakeHostsFile(HostsFilePort):
    """A hosts file in memory; ``refusals`` makes the next changes fail with a code."""

    def __init__(self, *, blocked: tuple[str, ...] | None = None) -> None:
        self.blocked = blocked
        self.refusals: list[ErrorCodeEnum] = []
        self.warnings: list[ErrorCodeEnum] = []
        self.calls: list[str] = []
        self.inspect_failure: ErrorCodeEnum | None = None

    def status(self) -> HostsFileStatus:
        return HostsFileStatus(
            path=HOSTS_PATH,
            backup_path=BACKUP_PATH,
            modified_at=MODIFIED_AT,
            has_block=self.blocked is not None,
            blocked_hosts=self.blocked or (),
        )

    @override
    def inspect(self) -> DataResult[HostsFileStatus]:
        self.calls.append("inspect")
        if self.inspect_failure is not None:
            return DataResult.fail(ValidationResult.failure(self.inspect_failure))
        return DataResult.ok(self.status())

    @override
    def lock(self, hosts: tuple[str, ...]) -> DataResult[HostsFileStatus]:
        self.calls.append("lock")
        return self._change(hosts)

    @override
    def unlock(self) -> DataResult[HostsFileStatus]:
        self.calls.append("unlock")
        return self._change(None)

    def _change(self, blocked: tuple[str, ...] | None) -> DataResult[HostsFileStatus]:
        if self.refusals:
            return DataResult.fail(ValidationResult.failure(self.refusals.pop(0)))
        self.blocked = blocked
        warnings = [ValidationResult.warning(code) for code in self.warnings]
        return DataResult.ok(self.status(), ValidationResult.success().merge(*warnings))


class ManualWorker(BackgroundWorkerPort):
    """Keeps the submitted jobs until ``run_all``; ``run_sync`` runs at once."""

    def __init__(self) -> None:
        self.pending: list[Callable[[], None]] = []
        self.sync_runs = 0
        self.sync_timeout: bool = False

    @override
    def submit[T](self, job: Callable[[], T], fallback: T, on_done: Callable[[T], None]) -> None:
        self.pending.append(lambda: on_done(job()))

    @override
    def run_sync[T](self, job: Callable[[], T], fallback: T, timeout_ms: int, timed_out: T) -> T:
        self.sync_runs += 1
        return timed_out if self.sync_timeout else job()

    def run_all(self) -> None:
        while self.pending:
            self.pending.pop(0)()


class FakeBrowserHistory(BrowserHistoryPort):
    """Visits given by the test, or a failure."""

    def __init__(self, visits: tuple[UrlVisits, ...] = (), failure: ErrorCodeEnum | None = None) -> None:
        self.visits = visits
        self.failure = failure
        self.since: list[datetime] = []

    @override
    def visits_since(self, since: datetime) -> DataResult[tuple[UrlVisits, ...]]:
        self.since.append(since)
        if self.failure is not None:
            return DataResult.fail(ValidationResult.failure(self.failure))
        return DataResult.ok(self.visits)


class SequenceRandom(RandomNumberPort):
    """Returns the given numbers in turn (clamped to the asked range)."""

    def __init__(self, *numbers: int) -> None:
        self.numbers = list(numbers)
        self.index = 0

    @override
    def integer(self, low: int, high: int) -> int:
        value = self.numbers[self.index % len(self.numbers)]
        self.index += 1
        return min(max(value, low), high)
