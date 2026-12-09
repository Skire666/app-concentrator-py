"""Runtime engine of the Lock page: the block of the hosts file and the free time (ADR-048).

The hosts file tells whether the sites are blocked; only the free time lives in memory. Each change of the
file runs on the writer thread, where the hosts port asks Windows for administrator rights (one UAC
request). The heartbeat ends the free time: the sites are blocked again, and a declined request is asked
again ``lock.relock_retry_seconds`` later. A crash during the free time leaves the hosts file as it is.
"""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from concentrator.application.common.event_bus import EventBus
from concentrator.application.ports.background_worker_port import BackgroundWorkerPort
from concentrator.application.ports.clock_port import ClockPort
from concentrator.application.ports.hosts_file_port import HostsFilePort, HostsFileStatus
from concentrator.application.site_lock.site_lock_commands import SiteLockCommands
from concentrator.application.site_lock.site_lock_events import SiteLockStatusChangedEvent
from concentrator.application.site_lock.site_lock_operation_enum import SiteLockOperationEnum
from concentrator.application.site_lock.site_lock_queries import SiteLockQueries
from concentrator.application.storage.storage_events import UserDataReplacedEvent
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_lock_rules import SiteLockRules
from concentrator.domain.site_lock.site_lock_state_enum import SiteLockStateEnum

_logger = logging.getLogger(__name__)

type HostsJob = Callable[[], DataResult[HostsFileStatus]]


def _failed(code: ErrorCodeEnum) -> DataResult[HostsFileStatus]:
    """A change that produced no status.

    Args:
        code: Why.

    Returns:
        The failed result.
    """
    return DataResult.fail(ValidationResult.failure(code))


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteLockView:
    """State of the engine, as the Lock page shows it.

    Attributes:
        state: Blocked, unblocked, free time; ``UNSET`` before the first reading, ``UNKNOWN`` when the file
            could not be read.
        busy: Whether a change of the hosts file runs (its buttons are disabled).
        status: Last known state of the hosts file.
        operation: Last operation.
        outcome: Outcome of the last operation (warnings and failures are shown).
        free_until: End of the running free time.
        retry_at: Next request to block the sites again, after a declined one.
    """

    state: SiteLockStateEnum
    busy: bool
    status: HostsFileStatus | None
    operation: SiteLockOperationEnum
    outcome: ValidationResult
    free_until: datetime | None
    retry_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class EngineServices:
    """What the engine works with.

    Attributes:
        hosts: The hosts file (blocking; changes ask for administrator rights).
        worker: The writer thread.
        commands: Stores the list and the free time taken.
        queries: Stored values and bounds.
        clock: Current instants.
        event_bus: Receives ``SiteLockStatusChangedEvent``.
    """

    hosts: HostsFilePort
    worker: BackgroundWorkerPort
    commands: SiteLockCommands
    queries: SiteLockQueries
    clock: ClockPort
    event_bus: EventBus


class SiteLockEngine:
    """Locks, unlocks, starts and ends the free time; one change of the hosts file at a time."""

    def __init__(self, services: EngineServices, *, exit_timeout_ms: int) -> None:
        """Create the engine; ``refresh`` reads the hosts file.

        Args:
            services: Ports and use cases.
            exit_timeout_ms: Longest wait to block the sites again when Concentrator quits.
        """
        self._services = services
        self._exit_timeout_ms = exit_timeout_ms
        self._state = SiteLockStateEnum.UNSET
        self._busy = False
        self._status: HostsFileStatus | None = None
        self._operation = SiteLockOperationEnum.UNSET
        self._outcome = ValidationResult.success()
        self._free_until: datetime | None = None
        self._retry_at: datetime | None = None
        self._held: tuple[str, ...] = ()

    def view(self) -> SiteLockView:
        """Describe the engine now.

        Returns:
            The view.
        """
        return SiteLockView(
            state=self._state,
            busy=self._busy,
            status=self._status,
            operation=self._operation,
            outcome=self._outcome,
            free_until=self._free_until,
            retry_at=self._retry_at,
        )

    def refresh(self) -> ValidationResult:
        """Read the hosts file again (startup, Lock page shown).

        Returns:
            Success, or skipped while a change runs.
        """
        if self._busy:
            return ValidationResult.skipped()
        self._start(SiteLockOperationEnum.INSPECT, self._services.hosts.inspect)
        return ValidationResult.success()

    def lock(self, lines: Iterable[str]) -> ValidationResult:
        """Store the list, then block its sites (one administrator request).

        Args:
            lines: Lines of the list as typed.

        Returns:
            The duplicate warnings, or ``LOCK_STATE_INVALID``, the rule failures of the list (fields
            ``sites.<index>``) or ``LOCK_SITES_EMPTY``; the change itself ends later.
        """
        refused = self._refuse_unless(SiteLockStateEnum.UNLOCKED, SiteLockStateEnum.UNKNOWN)
        if refused.is_failure:
            return refused
        stored = self._services.commands.set_sites(lines)
        if stored.data is None:
            return stored.validation
        lockable = SiteLockRules.validate_lockable(stored.data.sites)
        if lockable.is_failure:
            return lockable
        hosts = stored.data.sites.hosts_to_block()
        self._start(SiteLockOperationEnum.LOCK, lambda: self._services.hosts.lock(hosts))
        return stored.validation

    def unlock(self) -> ValidationResult:
        """Remove the block (after the unlock question); ends the free time.

        Returns:
            Success or ``LOCK_STATE_INVALID``; the change itself ends later.
        """
        refused = self._refuse_unless(SiteLockStateEnum.LOCKED, SiteLockStateEnum.FREE)
        if refused.is_failure:
            return refused
        self._start(SiteLockOperationEnum.UNLOCK, self._services.hosts.unlock)
        return ValidationResult.success()

    def start_free_time(self) -> ValidationResult:
        """Remove the block for the free time left (at most the allowance of the window).

        Returns:
            Success, ``LOCK_STATE_INVALID`` or ``LOCK_FREE_TIME_EXHAUSTED``; the change itself ends later.
        """
        refused = self._refuse_unless(SiteLockStateEnum.LOCKED)
        if refused.is_failure:
            return refused
        queries = self._services.queries
        if not queries.free_time().can_start(self._services.clock.now_utc(), queries.quota):
            return ValidationResult.failure(ErrorCodeEnum.LOCK_FREE_TIME_EXHAUSTED)
        self._held = self._status.blocked_hosts if self._status is not None else ()
        self._start(SiteLockOperationEnum.FREE, self._services.hosts.unlock)
        return ValidationResult.success()

    def end_free_time(self) -> ValidationResult:
        """Block the sites again before the end of the free time; the time left stays available.

        Returns:
            Success or ``LOCK_STATE_INVALID``; the change itself ends later.
        """
        refused = self._refuse_unless(SiteLockStateEnum.FREE)
        if refused.is_failure:
            return refused
        self._relock()
        return ValidationResult.success()

    def tick(self) -> None:
        """Block the sites again when the free time is over (heartbeat)."""
        if self._state is not SiteLockStateEnum.FREE or self._busy or self._free_until is None:
            return
        now = self._services.clock.now_utc()
        if now < self._free_until or (self._retry_at is not None and now < self._retry_at):
            return
        _logger.info("Free time over: blocking the sites again")
        self._relock()

    def relock_before_exit(self) -> ValidationResult:
        """Block the sites again, synchronously, when Concentrator quits during the free time.

        Returns:
            The outcome, or skipped when there is no free time (or a change still runs).
        """
        if self._state is not SiteLockStateEnum.FREE or self._busy:
            return ValidationResult.skipped()
        held = self._held
        result = self._services.worker.run_sync(
            lambda: self._services.hosts.lock(held),
            _failed(ErrorCodeEnum.LOCK_HELPER_FAILED),
            self._exit_timeout_ms,
            _failed(ErrorCodeEnum.LOCK_HELPER_TIMEOUT),
        )
        self._finish(SiteLockOperationEnum.RELOCK, result)
        return result.validation

    def on_data_replaced(self, _event: UserDataReplacedEvent) -> None:
        """Another data file was opened: its quota is another one, so the free time ends now.

        Args:
            _event: Published by the storage use cases.
        """
        if self._state is SiteLockStateEnum.FREE and not self._busy:
            _logger.info("Data file replaced during the free time: blocking the sites again")
            self._relock()
        self._services.event_bus.publish(SiteLockStatusChangedEvent())

    def _relock(self) -> None:
        """Write the block held before the free time again."""
        held = self._held
        self._start(SiteLockOperationEnum.RELOCK, lambda: self._services.hosts.lock(held))

    def _refuse_unless(self, *states: SiteLockStateEnum) -> ValidationResult:
        """Refuse an action while a change runs or in another state.

        Args:
            *states: States that allow the action.

        Returns:
            Success or ``LOCK_STATE_INVALID``.
        """
        if self._busy or self._state not in states:
            return ValidationResult.failure(ErrorCodeEnum.LOCK_STATE_INVALID)
        return ValidationResult.success()

    def _start(self, operation: SiteLockOperationEnum, job: HostsJob) -> None:
        """Run a change of the hosts file on the writer thread.

        Args:
            operation: What the change does.
            job: Blocking call of the hosts port.
        """
        self._busy = True
        self._operation = operation
        self._services.event_bus.publish(SiteLockStatusChangedEvent())
        self._services.worker.submit(
            job, _failed(ErrorCodeEnum.LOCK_HELPER_FAILED), lambda result: self._finish(operation, result)
        )

    def _finish(self, operation: SiteLockOperationEnum, result: DataResult[HostsFileStatus]) -> None:
        """Apply the outcome of a change (main thread).

        Args:
            operation: What the change did.
            result: New status of the hosts file, or the failure.
        """
        self._busy = False
        self._operation = operation
        self._outcome = result.validation
        if result.data is not None:
            self._status = result.data
            self._apply(operation, result.data)
        elif operation is SiteLockOperationEnum.RELOCK:
            seconds = self._services.queries.defaults.relock_retry_seconds
            self._retry_at = self._services.clock.now_utc() + timedelta(seconds=seconds)
        elif self._state is SiteLockStateEnum.UNSET:
            self._state = SiteLockStateEnum.UNKNOWN
        if result.validation.is_failure:
            _logger.warning("Lock %s failed: %s", operation.name, [code.name for code in result.validation.error_codes])
        self._services.event_bus.publish(SiteLockStatusChangedEvent())

    def _apply(self, operation: SiteLockOperationEnum, status: HostsFileStatus) -> None:
        """Move to the state the hosts file now shows.

        Args:
            operation: What the change did.
            status: New status of the hosts file.
        """
        now = self._services.clock.now_utc()
        if operation is SiteLockOperationEnum.FREE:
            self._begin_free_time(now)
            return
        free = self._state is SiteLockStateEnum.FREE
        if free and operation is SiteLockOperationEnum.INSPECT and not status.has_block:
            return
        if free:
            self._close_free_time(now)
        self._state = SiteLockStateEnum.LOCKED if status.has_block else SiteLockStateEnum.UNLOCKED

    def _begin_free_time(self, now: datetime) -> None:
        """Start the free time with what is left of the allowance, and record it.

        Args:
            now: Instant the block was removed.
        """
        seconds = self._services.queries.remaining_seconds(now)
        self._free_until = now + timedelta(seconds=seconds)
        self._retry_at = None
        self._state = SiteLockStateEnum.FREE
        _logger.info("Free time started for %d s", seconds)
        recorded = self._services.commands.start_free_period(now, self._free_until)
        if recorded.is_failure:
            _logger.warning("Free time not recorded: %s", [code.name for code in recorded.error_codes])

    def _close_free_time(self, now: datetime) -> None:
        """Record the real end of the free time (blocked again early or late, or unlocked).

        Args:
            now: Instant the free time ended.
        """
        self._free_until = None
        self._retry_at = None
        recorded = self._services.commands.end_free_period(now)
        if recorded.is_failure:
            _logger.warning("End of free time not recorded: %s", [code.name for code in recorded.error_codes])
