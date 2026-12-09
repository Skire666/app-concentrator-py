"""Bytes of the hosts file split around the Concentrator block; the rest of the file is never rewritten."""

from dataclasses import dataclass
from typing import Final, Self

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult

BEGIN_MARKER: Final = b"# >>> Concentrator: blocked sites (do not edit this block) >>>"
END_MARKER: Final = b"# <<< Concentrator: end of blocked sites <<<"
BLOCK_ADDRESSES: Final = (b"0.0.0.0", b"::")
CRLF: Final = b"\r\n"
LF: Final = b"\n"
COMMENT: Final = b"#"
NUL: Final = b"\x00"
UTF16_BOMS: Final = (b"\xff\xfe", b"\xfe\xff")
HOST_ENCODING: Final = "ascii"
MAX_BLOCKS: Final = 1


def _names(line: bytes) -> list[str]:
    """Host names of one hosts line (address first, comment after ``#``).

    Args:
        line: One line, with or without its line break.

    Returns:
        The names, lower case; none for a comment or a blank line.
    """
    tokens = line.split(COMMENT, 1)[0].split()
    return [token.decode(HOST_ENCODING, errors="replace").lower() for token in tokens[1:]]


def _marker_lines(lines: list[bytes], marker: bytes) -> list[int]:
    """Indexes of the lines holding a marker.

    Args:
        lines: Lines of the file.
        marker: Begin or end marker.

    Returns:
        The indexes, in order.
    """
    return [index for index, line in enumerate(lines) if line.strip() == marker]


def _newline(content: bytes) -> bytes:
    """Line break of a file.

    Args:
        content: Bytes of the file.

    Returns:
        LF for a file using LF only, else CRLF (the Windows default).
    """
    return LF if LF in content and CRLF not in content else CRLF


@dataclass(frozen=True, slots=True, kw_only=True)
class HostsDocument:
    """The file as three parts: the lines before the block, the block and the lines after it.

    Attributes:
        before: Lines before the block (the whole file when there is no block).
        block: Lines of the block, markers included; empty when there is no block.
        after: Lines after the block.
        newline: Line break of the file (CRLF unless the file uses LF only).
    """

    before: bytes
    block: tuple[bytes, ...]
    after: bytes
    newline: bytes

    @classmethod
    def parse(cls, content: bytes) -> DataResult[Self]:
        """Find the block.

        Args:
            content: Bytes of the file.

        Returns:
            The document, ``LOCK_HOSTS_ENCODING_UNSUPPORTED`` for a UTF-16 file, or ``LOCK_HOSTS_BLOCK_DAMAGED``
            when a marker is missing, repeated or out of order.
        """
        if content.startswith(UTF16_BOMS) or NUL in content:
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_ENCODING_UNSUPPORTED))
        lines = content.splitlines(keepends=True)
        begins, ends = _marker_lines(lines, BEGIN_MARKER), _marker_lines(lines, END_MARKER)
        newline = _newline(content)
        if not begins and not ends:
            return DataResult.ok(cls(before=content, block=(), after=b"", newline=newline))
        if len(begins) != MAX_BLOCKS or len(ends) != MAX_BLOCKS or ends[0] < begins[0]:
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_BLOCK_DAMAGED))
        begin, end = begins[0], ends[0]
        return DataResult.ok(
            cls(
                before=b"".join(lines[:begin]),
                block=tuple(lines[begin : end + 1]),
                after=b"".join(lines[end + 1 :]),
                newline=newline,
            )
        )

    @property
    def has_block(self) -> bool:
        """Whether the file holds the Concentrator block."""
        return bool(self.block)

    @property
    def blocked_hosts(self) -> tuple[str, ...]:
        """Names listed in the block, each once, in order."""
        return tuple(dict.fromkeys(name for line in self.block for name in _names(line)))

    def user_hosts(self) -> frozenset[str]:
        """Names mapped by the lines outside the block (written by the user or other programs).

        Returns:
            The names, lower case.
        """
        outside = (self.before + self.after).splitlines()
        return frozenset(name for line in outside for name in _names(line))

    def without_block(self) -> bytes:
        """Return the file without the block: the original file when the block was added at its end.

        Returns:
            The bytes.
        """
        return self.before + self.after

    def with_block(self, hosts: tuple[str, ...]) -> bytes:
        """Return the file with a new block at its end, every name blocked for IPv4 and IPv6.

        Args:
            hosts: Names to block; those already mapped outside the block are left to their own line.

        Returns:
            The bytes; a line break is added first when the file does not end with one.
        """
        base = self.without_block()
        known = self.user_hosts()
        lines = [BEGIN_MARKER]
        for host in hosts:
            if host in known:
                continue
            lines.extend(address + b" " + host.encode(HOST_ENCODING) for address in BLOCK_ADDRESSES)
        lines.append(END_MARKER)
        separator = self.newline if base and not base.endswith(LF) else b""
        return base + separator + b"".join(line + self.newline for line in lines)
