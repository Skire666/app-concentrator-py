from typing import Final

import pytest

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.infrastructure.hosts.hosts_document import BEGIN_MARKER, END_MARKER, HostsDocument

WINDOWS_HOSTS: Final = (
    b"# Copyright (c) 1993-2009 Microsoft Corp.\r\n"
    b"#\r\n"
    b"# localhost name resolution is handled within DNS itself.\r\n"
    b"#\t127.0.0.1       localhost\r\n"
    b"127.0.0.1 dev.local   # my project\r\n"
    b"0.0.0.0 facebook.com\r\n"
)


def _parse(content: bytes) -> HostsDocument:
    result = HostsDocument.parse(content)
    assert result.data is not None
    return result.data


def test_a_file_without_block_is_kept_whole() -> None:
    document = _parse(WINDOWS_HOSTS)

    assert not document.has_block
    assert document.without_block() == WINDOWS_HOSTS
    assert document.blocked_hosts == ()
    assert document.user_hosts() == frozenset({"dev.local", "facebook.com"})


def test_with_block_appends_ipv4_and_ipv6_lines_with_the_file_line_break() -> None:
    locked = _parse(WINDOWS_HOSTS).with_block(("youtube.com", "www.youtube.com"))

    assert locked == (
        WINDOWS_HOSTS
        + BEGIN_MARKER
        + b"\r\n0.0.0.0 youtube.com\r\n:: youtube.com\r\n0.0.0.0 www.youtube.com\r\n:: www.youtube.com\r\n"
        + END_MARKER
        + b"\r\n"
    )


def test_lock_then_unlock_gives_back_the_original_bytes() -> None:
    locked = _parse(WINDOWS_HOSTS).with_block(("youtube.com",))

    document = _parse(locked)

    assert document.has_block
    assert document.blocked_hosts == ("youtube.com",)
    assert document.without_block() == WINDOWS_HOSTS


def test_names_already_mapped_by_the_user_are_not_repeated() -> None:
    locked = _parse(WINDOWS_HOSTS).with_block(("facebook.com", "reddit.com"))

    assert _parse(locked).blocked_hosts == ("reddit.com",)
    assert locked.count(b"facebook.com") == 1


def test_a_new_block_replaces_the_previous_one() -> None:
    first = _parse(WINDOWS_HOSTS).with_block(("youtube.com",))

    second = _parse(first).with_block(("reddit.com",))

    assert _parse(second).blocked_hosts == ("reddit.com",)
    assert second.count(BEGIN_MARKER) == 1


def test_lines_after_the_block_are_kept_when_it_is_removed() -> None:
    locked = _parse(WINDOWS_HOSTS).with_block(("youtube.com",))
    edited = locked + b"10.0.0.2 nas.local\r\n"

    document = _parse(edited)

    assert document.without_block() == WINDOWS_HOSTS + b"10.0.0.2 nas.local\r\n"
    assert "nas.local" in document.user_hosts()


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"127.0.0.1 a.local\n", b"127.0.0.1 a.local\n" + BEGIN_MARKER + b"\n" + END_MARKER + b"\n"),
        (b"127.0.0.1 a.local", b"127.0.0.1 a.local\r\n" + BEGIN_MARKER + b"\r\n" + END_MARKER + b"\r\n"),
        (b"", BEGIN_MARKER + b"\r\n" + END_MARKER + b"\r\n"),
    ],
)
def test_line_breaks_follow_the_file(content: bytes, expected: bytes) -> None:
    assert _parse(content).with_block(()) == expected


@pytest.mark.parametrize(
    "content",
    [
        BEGIN_MARKER + b"\r\n0.0.0.0 a.com\r\n",
        b"0.0.0.0 a.com\r\n" + END_MARKER + b"\r\n",
        END_MARKER + b"\r\n" + BEGIN_MARKER + b"\r\n",
        (BEGIN_MARKER + b"\r\n" + END_MARKER + b"\r\n") * 2,
    ],
)
def test_a_damaged_block_is_refused(content: bytes) -> None:
    assert HostsDocument.parse(content).validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_BLOCK_DAMAGED,)


@pytest.mark.parametrize("content", ["127.0.0.1 a\r\n".encode("utf-16"), b"\xfe\xff\x00a", b"1\x002"])
def test_a_utf16_file_is_refused(content: bytes) -> None:
    assert HostsDocument.parse(content).validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_ENCODING_UNSUPPORTED,)


def test_markers_with_surrounding_spaces_are_still_found() -> None:
    content = b"  " + BEGIN_MARKER + b"  \r\n0.0.0.0 a.com\r\n\t" + END_MARKER + b"\r\n"

    assert _parse(content).blocked_hosts == ("a.com",)
