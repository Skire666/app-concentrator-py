"""Starts a program with administrator rights: one UAC request each time (ADR-048).

Concentrator itself never runs elevated; only the small hosts helper does, for one change of the hosts file.
"""

import ctypes
import logging
from ctypes import wintypes
from pathlib import Path
from typing import ClassVar, Final, Protocol, override

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult

_logger = logging.getLogger(__name__)

RUNAS_VERB: Final = "runas"
SEE_MASK_NOCLOSEPROCESS: Final = 0x0000_0040
SEE_MASK_NOASYNC: Final = 0x0000_0100
SEE_MASK_FLAG_NO_UI: Final = 0x0000_0400
SW_HIDE: Final = 0
ERROR_CANCELLED: Final = 1223
WAIT_OBJECT_0: Final = 0
COINIT_APARTMENTTHREADED: Final = 0x2
COINIT_DISABLE_OLE1DDE: Final = 0x4
S_OK: Final = 0
S_FALSE: Final = 1


class ElevatedLauncher(Protocol):
    """Runs a program with administrator rights and waits for it."""

    def run(self, executable: Path, arguments: tuple[str, ...], timeout_ms: int) -> DataResult[int]:
        """Ask Windows to start the program elevated, then wait for its end.

        Args:
            executable: Program to start.
            arguments: Its arguments (quoted here).
            timeout_ms: Longest wait once the request was accepted.

        Returns:
            The exit code, or ``LOCK_ELEVATION_CANCELLED``, ``LOCK_ELEVATION_FAILED`` or ``LOCK_HELPER_TIMEOUT``.
        """
        ...


class _ShellExecuteInfo(ctypes.Structure):
    """``SHELLEXECUTEINFOW``."""

    _fields_: ClassVar = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.ULONG),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIconOrMonitor", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def _quoted(arguments: tuple[str, ...]) -> str:
    """Join arguments for the command line, each in double quotes.

    Args:
        arguments: Arguments without double quotes (paths and module names).

    Returns:
        The parameters text.
    """
    return " ".join(f'"{argument}"' for argument in arguments)


class ShellElevatedLauncher(ElevatedLauncher):
    """``ShellExecuteExW`` with the ``runas`` verb: Windows shows its UAC request, then the program runs."""

    @override
    def run(self, executable: Path, arguments: tuple[str, ...], timeout_ms: int) -> DataResult[int]:
        if not executable.is_file():
            _logger.warning("Elevated program not found: %s", executable)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_ELEVATION_FAILED))
        initialized = ctypes.WinDLL("ole32").CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE)
        try:
            started = self._start(executable, arguments)
            if started.data is None:
                return DataResult.fail(started.validation)
            return self._wait(started.data, timeout_ms)
        finally:
            if initialized in {S_OK, S_FALSE}:
                ctypes.WinDLL("ole32").CoUninitialize()

    @staticmethod
    def _start(executable: Path, arguments: tuple[str, ...]) -> DataResult[int]:
        """Ask for the rights and start the program.

        Args:
            executable: Program to start.
            arguments: Its arguments.

        Returns:
            The process handle, or the coded refusal.
        """
        info = _ShellExecuteInfo(
            cbSize=ctypes.sizeof(_ShellExecuteInfo),
            fMask=SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI,
            lpVerb=RUNAS_VERB,
            lpFile=str(executable),
            lpParameters=_quoted(arguments),
            nShow=SW_HIDE,
        )
        shell = ctypes.WinDLL("shell32", use_last_error=True)
        if not shell.ShellExecuteExW(ctypes.byref(info)):
            error = ctypes.get_last_error()
            if error == ERROR_CANCELLED:
                _logger.info("Administrator request declined by the user")
                return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_ELEVATION_CANCELLED))
            _logger.warning("ShellExecuteExW runas failed with error %d", error)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_ELEVATION_FAILED))
        process: int | None = info.hProcess
        if not process:
            _logger.warning("ShellExecuteExW runas returned no process")
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_ELEVATION_FAILED))
        return DataResult.ok(int(process))

    @staticmethod
    def _wait(process: int, timeout_ms: int) -> DataResult[int]:
        """Wait for the elevated program, then read its exit code.

        Args:
            process: Process handle (closed here).
            timeout_ms: Longest wait.

        Returns:
            The exit code, or ``LOCK_HELPER_TIMEOUT``.
        """
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = wintypes.HANDLE(process)
        try:
            if kernel.WaitForSingleObject(handle, wintypes.DWORD(timeout_ms)) != WAIT_OBJECT_0:
                _logger.warning("The elevated program did not end within %d ms", timeout_ms)
                return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_TIMEOUT))
            exit_code = wintypes.DWORD()
            kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return DataResult.ok(int(exit_code.value))
        finally:
            kernel.CloseHandle(handle)
