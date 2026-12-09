"""Reads the hosts file and rewrites it safely: temporary file, check, ``os.replace`` (ADR-048).

Only the elevated helper writes; the application itself only reads. Log messages never name the sites.
"""

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from concentrator.application.ports.hosts_file_port import HostsFileStatus
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.infrastructure.hosts.hosts_document import HostsDocument

_logger = logging.getLogger(__name__)

BACKUP_SUFFIX: Final = ".concentrator.bak"
TEMPORARY_SUFFIX: Final = ".concentrator.tmp"
MS_PER_SECOND: Final = 1000


def backup_path_of(hosts_path: Path) -> Path:
    """Return the copy of the file without the block, next to it.

    Args:
        hosts_path: The hosts file.

    Returns:
        ``hosts.concentrator.bak`` in the same folder.
    """
    return hosts_path.with_name(hosts_path.name + BACKUP_SUFFIX)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceRetry:
    """Retries of ``os.replace`` refused by another program (antivirus, indexer).

    Attributes:
        count: ``storage.replace_retry_count``.
        delay_ms: ``storage.replace_retry_delay_ms``.
    """

    count: int
    delay_ms: int


@dataclass(frozen=True, slots=True)
class HostsFileSystem:
    """Operations replaced in tests to simulate refusals."""

    replace: Callable[[Path, Path], None] = os.replace
    sleep: Callable[[float], None] = time.sleep


def _write_and_sync(path: Path, content: bytes) -> None:
    """Write a whole file and push it to the disk; an ``OSError`` reaches the caller.

    Args:
        path: File to create or overwrite.
        content: Its bytes.
    """
    with path.open("wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def _write_code(error: OSError) -> ErrorCodeEnum:
    """Choose the code of a refused or failed write.

    Args:
        error: The error.

    Returns:
        ``LOCK_HOSTS_ACCESS_DENIED`` for a permission error, else ``LOCK_HOSTS_WRITE_FAILED``.
    """
    if isinstance(error, PermissionError):
        return ErrorCodeEnum.LOCK_HOSTS_ACCESS_DENIED
    return ErrorCodeEnum.LOCK_HOSTS_WRITE_FAILED


class HostsFileEditor:
    """The hosts file at one path; ``lock`` and ``unlock`` change only the Concentrator block."""

    def __init__(self, path: Path, retry: ReplaceRetry, file_system: HostsFileSystem | None = None) -> None:
        """Create the editor.

        Args:
            path: The hosts file.
            retry: Retries of the final replacement.
            file_system: Operations (real ones by default).
        """
        self._path = path
        self._retry = retry
        self._fs = file_system or HostsFileSystem()

    @property
    def path(self) -> Path:
        """The hosts file."""
        return self._path

    @property
    def backup_path(self) -> Path:
        """Copy of the file without the block, written before each lock."""
        return backup_path_of(self._path)

    def inspect(self) -> DataResult[HostsFileStatus]:
        """Read the file.

        Returns:
            Its status, or the read or parse failure.
        """
        read = self._read()
        if read.data is None:
            return DataResult.fail(read.validation)
        return DataResult.ok(self._status(*read.data))

    def lock(self, hosts: tuple[str, ...]) -> DataResult[HostsFileStatus]:
        """Copy the file without the block to the backup, then write it with a new block.

        Args:
            hosts: Validated names.

        Returns:
            The new status, or the failure (the file is then unchanged).
        """
        read = self._read()
        if read.data is None:
            return DataResult.fail(read.validation)
        document = read.data[0]
        backup = self._write_backup(document.without_block())
        if backup.is_failure:
            return DataResult.fail(backup)
        written = self._write(document.with_block(hosts))
        if written.is_failure:
            return DataResult.fail(written)
        _logger.info("Hosts block written with %d host names", len(hosts))
        return self.inspect()

    def unlock(self) -> DataResult[HostsFileStatus]:
        """Remove the block; a file without block is left untouched.

        Returns:
            The new status, or the failure (the file is then unchanged).
        """
        read = self._read()
        if read.data is None:
            return DataResult.fail(read.validation)
        document = read.data[0]
        if not document.has_block:
            return DataResult.ok(self._status(*read.data))
        written = self._write(document.without_block())
        if written.is_failure:
            return DataResult.fail(written)
        _logger.info("Hosts block removed")
        return self.inspect()

    def _read(self) -> DataResult[tuple[HostsDocument, datetime]]:
        """Read and parse the file.

        Returns:
            The document and the last change of the file, or ``LOCK_HOSTS_NOT_FOUND``,
            ``LOCK_HOSTS_UNREADABLE`` or a parse failure.
        """
        try:
            content = self._path.read_bytes()
            modified = datetime.fromtimestamp(self._path.stat().st_mtime, UTC).replace(microsecond=0)
        except FileNotFoundError as error:
            _logger.warning("Hosts file not found at %s: %s", self._path, error)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND))
        except OSError as error:
            _logger.warning("Cannot read the hosts file %s: %s", self._path, error)
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_UNREADABLE))
        document = HostsDocument.parse(content)
        if document.data is None:
            _logger.warning("Hosts file %s refused: %s", self._path, [c.name for c in document.validation.error_codes])
            return DataResult.fail(document.validation)
        return DataResult.ok((document.data, modified))

    def _status(self, document: HostsDocument, modified_at: datetime) -> HostsFileStatus:
        """Describe the file just read.

        Args:
            document: Parsed content.
            modified_at: Last change of the file.

        Returns:
            The status.
        """
        return HostsFileStatus(
            path=self._path,
            backup_path=self.backup_path,
            modified_at=modified_at,
            has_block=document.has_block,
            blocked_hosts=document.blocked_hosts,
        )

    def _write_backup(self, content: bytes) -> ValidationResult:
        """Write the copy of the file without the block.

        Args:
            content: Bytes of the file without the block.

        Returns:
            Success or ``LOCK_HOSTS_BACKUP_FAILED`` (nothing else is written then).
        """
        try:
            _write_and_sync(self.backup_path, content)
        except OSError as error:
            _logger.warning("Cannot write %s: %s", self.backup_path, error)
            return ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_BACKUP_FAILED)
        return ValidationResult.success()

    def _write(self, content: bytes) -> ValidationResult:
        """Write a temporary file next to the hosts file, check it, then replace the hosts file with it.

        Args:
            content: New bytes of the file.

        Returns:
            Success, ``LOCK_HOSTS_ACCESS_DENIED`` or ``LOCK_HOSTS_WRITE_FAILED``.
        """
        temporary = self._path.with_name(self._path.name + TEMPORARY_SUFFIX)
        try:
            _write_and_sync(temporary, content)
            verified = temporary.read_bytes() == content
        except OSError as error:
            _logger.warning("Cannot write %s: %s", temporary, error)
            self._discard(temporary)
            return ValidationResult.failure(_write_code(error))
        if not verified:
            _logger.warning("Content of %s differs from the bytes written", temporary)
            self._discard(temporary)
            return ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_WRITE_FAILED)
        replaced = self._replace(temporary)
        if replaced.is_failure:
            self._discard(temporary)
        return replaced

    def _replace(self, temporary: Path) -> ValidationResult:
        """Replace the hosts file, retried while another program refuses it.

        Args:
            temporary: Checked temporary file.

        Returns:
            Success, ``LOCK_HOSTS_ACCESS_DENIED`` (still refused) or ``LOCK_HOSTS_WRITE_FAILED``.
        """
        for attempt in range(self._retry.count + 1):
            try:
                self._fs.replace(temporary, self._path)
            except PermissionError as error:
                _logger.info("Replace of %s refused (attempt %d): %s", self._path, attempt + 1, error)
                if attempt < self._retry.count:
                    self._fs.sleep(self._retry.delay_ms / MS_PER_SECOND)
            except OSError as error:
                _logger.warning("Cannot replace %s: %s", self._path, error)
                return ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_WRITE_FAILED)
            else:
                return ValidationResult.success()
        return ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_ACCESS_DENIED)

    @staticmethod
    def _discard(temporary: Path) -> None:
        """Delete a temporary file that must not be used.

        Args:
            temporary: The file.
        """
        try:
            temporary.unlink(missing_ok=True)
        except OSError as error:
            _logger.warning("Cannot delete %s: %s", temporary, error)
