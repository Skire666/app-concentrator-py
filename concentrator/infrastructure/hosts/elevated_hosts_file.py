"""The hosts file as Concentrator sees it: read directly, changed by the elevated helper (ADR-048)."""

import logging
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self, override

from concentrator.application.ports.hosts_file_port import HostsFilePort, HostsFileStatus
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.infrastructure.hosts.hosts_action_enum import HostsActionEnum
from concentrator.infrastructure.hosts.hosts_exchange import (
    REQUEST_SUFFIX,
    HostsExchange,
    HostsRequest,
    result_path_for,
)
from concentrator.infrastructure.hosts.hosts_file_editor import HostsFileEditor, ReplaceRetry
from concentrator.infrastructure.system.windows_elevation import ElevatedLauncher

_logger = logging.getLogger(__name__)

HELPER_DIR_NAME: Final = "hosts-helper"
HELPER_EXE_NAME: Final = "ConcentratorHostsHelper.exe"
HELPER_MODULE: Final = "concentrator.hosts_helper"
WINDOWED_INTERPRETER: Final = "pythonw.exe"


@dataclass(frozen=True, slots=True, kw_only=True)
class HelperCommand:
    """How to start the helper.

    Attributes:
        executable: ``hosts-helper/ConcentratorHostsHelper.exe`` next to the application, or the Python
            interpreter in development.
        arguments: Arguments before the request path (``-m concentrator.hosts_helper`` in development).
    """

    executable: Path
    arguments: tuple[str, ...] = ()

    @classmethod
    def for_runtime(cls, app_dir: Path) -> Self:
        """Return the helper of the running build.

        Args:
            app_dir: Folder of ``Concentrator.exe`` (frozen build).

        Returns:
            ``hosts-helper/ConcentratorHostsHelper.exe`` next to the application, or ``pythonw -m
            concentrator.hosts_helper`` in development.
        """
        if getattr(sys, "frozen", False):
            return cls(executable=app_dir / HELPER_DIR_NAME / HELPER_EXE_NAME)
        interpreter = Path(sys.executable)
        windowed = interpreter.with_name(WINDOWED_INTERPRETER)
        return cls(executable=windowed if windowed.is_file() else interpreter, arguments=("-m", HELPER_MODULE))


@dataclass(frozen=True, slots=True, kw_only=True)
class HelperSettings:
    """Where and how long the application talks with the helper.

    Attributes:
        exchange_dir: Folder of the request and answer files (``paths.lock_exchange_dir``).
        retry: Retries of the replacement of the hosts file (``[storage]`` values).
        timeout_ms: Longest wait once the UAC request is accepted (``lock.helper_timeout_ms``).
    """

    exchange_dir: Path
    retry: ReplaceRetry
    timeout_ms: int


class UnavailableHostsFile(HostsFilePort):
    """Stands for a hosts file whose location Windows does not give: every call reports why."""

    def __init__(self, reason: ValidationResult) -> None:
        """Create the stand-in.

        Args:
            reason: The failure of ``system_hosts_path``.
        """
        self._reason = reason

    @override
    def inspect(self) -> DataResult[HostsFileStatus]:
        return DataResult.fail(self._reason)

    @override
    def lock(self, hosts: tuple[str, ...]) -> DataResult[HostsFileStatus]:
        return DataResult.fail(self._reason)

    @override
    def unlock(self) -> DataResult[HostsFileStatus]:
        return DataResult.fail(self._reason)


class ElevatedHostsFile(HostsFilePort):
    """Reads the hosts file itself; each change starts the helper elevated (one UAC request)."""

    def __init__(
        self, editor: HostsFileEditor, command: HelperCommand, launcher: ElevatedLauncher, settings: HelperSettings
    ) -> None:
        """Create the adapter.

        Args:
            editor: Reader of the hosts file (the application never writes it).
            command: How to start the helper.
            launcher: Starts it with administrator rights.
            settings: Exchange folder, retries and timeout.
        """
        self._editor = editor
        self._command = command
        self._launcher = launcher
        self._settings = settings

    @override
    def inspect(self) -> DataResult[HostsFileStatus]:
        return self._editor.inspect()

    @override
    def lock(self, hosts: tuple[str, ...]) -> DataResult[HostsFileStatus]:
        return self._ask(HostsRequest(action=HostsActionEnum.LOCK, hosts=hosts, retry=self._settings.retry))

    @override
    def unlock(self) -> DataResult[HostsFileStatus]:
        return self._ask(HostsRequest(action=HostsActionEnum.UNLOCK, hosts=(), retry=self._settings.retry))

    def _ask(self, request: HostsRequest) -> DataResult[HostsFileStatus]:
        """Write the request, run the helper, read its answer, then read the file again.

        Args:
            request: What the helper must do.

        Returns:
            The new status with the helper's warnings, or the failure.
        """
        request_path = self._settings.exchange_dir / f"{uuid.uuid4().hex}{REQUEST_SUFFIX}"
        result_path = result_path_for(request_path)
        try:
            answer = self._exchange(request, request_path, result_path)
        finally:
            for path in (request_path, result_path):
                self._discard(path)
        if answer.data is None:
            return DataResult.fail(answer.validation)
        if answer.data.is_failure:
            return DataResult.fail(answer.data)
        status = self._editor.inspect()
        if status.data is None:
            return DataResult.fail(status.validation)
        return DataResult.ok(status.data, answer.data.merge(status.validation))

    def _exchange(self, request: HostsRequest, request_path: Path, result_path: Path) -> DataResult[ValidationResult]:
        """Write the request and run the helper on it.

        Args:
            request: What the helper must do.
            request_path: Request file.
            result_path: Answer file.

        Returns:
            The helper's outcome, or why there is none.
        """
        try:
            request_path.parent.mkdir(parents=True, exist_ok=True)
            request_path.write_bytes(HostsExchange.encode_request(request))
        except OSError as error:
            _logger.warning("Cannot write the hosts helper request %s: %s", request_path, error)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_FAILED))
        arguments = (*self._command.arguments, str(request_path))
        launched = self._launcher.run(self._command.executable, arguments, self._settings.timeout_ms)
        if launched.data is None:
            return DataResult.fail(launched.validation)
        try:
            content = result_path.read_bytes()
        except OSError as error:
            _logger.warning("Hosts helper ended with code %d and no answer: %s", launched.data, error)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_FAILED))
        answer = HostsExchange.decode_result(content)
        if answer.data is not None:
            _logger.info("Hosts helper answered: %s", [code.name for code in answer.data.error_codes] or "success")
        return answer

    @staticmethod
    def _discard(path: Path) -> None:
        """Delete an exchange file.

        Args:
            path: Request or answer file.
        """
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            _logger.warning("Cannot delete %s: %s", path, error)
