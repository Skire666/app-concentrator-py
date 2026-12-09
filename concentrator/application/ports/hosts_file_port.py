"""The Windows hosts file and the block of sites Concentrator adds to it (ADR-048)."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from concentrator.domain.common.data_result import DataResult


@dataclass(frozen=True, slots=True, kw_only=True)
class HostsFileStatus:
    """What the hosts file holds now.

    Attributes:
        path: The hosts file.
        backup_path: Copy of the file without the block, written before each lock.
        modified_at: Last change of the file (timezone-aware UTC).
        has_block: Whether the Concentrator block is in the file (the sites are blocked).
        blocked_hosts: Names listed in the block, in order (both forms of each site).
    """

    path: Path
    backup_path: Path
    modified_at: datetime
    has_block: bool
    blocked_hosts: tuple[str, ...] = ()


class HostsFilePort(Protocol):
    """Reads the hosts file and changes its Concentrator block. Blocking: run on the writer thread."""

    def inspect(self) -> DataResult[HostsFileStatus]:
        """Read the file (no administrator rights needed).

        Returns:
            Its status, or ``LOCK_HOSTS_NOT_FOUND``, ``LOCK_HOSTS_UNREADABLE``, ``LOCK_HOSTS_BLOCK_DAMAGED`` or
            ``LOCK_HOSTS_ENCODING_UNSUPPORTED``.
        """
        ...

    def lock(self, hosts: tuple[str, ...]) -> DataResult[HostsFileStatus]:
        """Write the block with these names (replacing a previous block); asks for administrator rights.

        Args:
            hosts: Validated names; those already mapped outside the block are not repeated.

        Returns:
            The new status, or the failure (``LOCK_ELEVATION_CANCELLED`` when the request was declined).
        """
        ...

    def unlock(self) -> DataResult[HostsFileStatus]:
        """Remove the block, leaving the rest of the file as it is; asks for administrator rights.

        Returns:
            The new status, or the failure.
        """
        ...
