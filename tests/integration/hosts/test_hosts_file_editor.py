from pathlib import Path
from typing import Final

import pytest

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.infrastructure.hosts.hosts_document import BEGIN_MARKER
from concentrator.infrastructure.hosts.hosts_file_editor import HostsFileEditor, HostsFileSystem, ReplaceRetry

ORIGINAL: Final = b"# Windows hosts\r\n127.0.0.1 dev.local\r\n"
RETRY: Final = ReplaceRetry(count=2, delay_ms=10)


class RefusingReplace:
    """Refuses ``os.replace`` a number of times, then does it."""

    def __init__(self, refusals: int, error: OSError | None = None) -> None:
        self.refusals = refusals
        self.error = error or PermissionError("held by the antivirus")
        self.calls = 0
        self.sleeps: list[float] = []

    def replace(self, source: Path, target: Path) -> None:
        self.calls += 1
        if self.calls <= self.refusals:
            raise self.error
        source.replace(target)

    def file_system(self) -> HostsFileSystem:
        return HostsFileSystem(replace=self.replace, sleep=self.sleeps.append)


@pytest.fixture
def hosts(tmp_path: Path) -> Path:
    path = tmp_path / "etc" / "hosts"
    path.parent.mkdir()
    path.write_bytes(ORIGINAL)
    return path


def test_inspect_reports_the_path_backup_and_state(hosts: Path) -> None:
    status = HostsFileEditor(hosts, RETRY).inspect()

    assert status.data is not None
    assert status.data.path == hosts
    assert status.data.backup_path == hosts.with_name("hosts.concentrator.bak")
    assert not status.data.has_block
    assert status.data.modified_at.tzinfo is not None


def test_lock_writes_the_backup_then_the_block(hosts: Path) -> None:
    editor = HostsFileEditor(hosts, RETRY)

    status = editor.lock(("youtube.com", "www.youtube.com"))

    assert status.data is not None
    assert status.data.has_block
    assert status.data.blocked_hosts == ("youtube.com", "www.youtube.com")
    assert editor.backup_path.read_bytes() == ORIGINAL
    assert hosts.read_bytes().startswith(ORIGINAL + BEGIN_MARKER)
    assert not hosts.with_name("hosts.concentrator.tmp").exists()


def test_unlock_gives_back_the_original_bytes(hosts: Path) -> None:
    editor = HostsFileEditor(hosts, RETRY)
    editor.lock(("youtube.com",))

    status = editor.unlock()

    assert status.data is not None
    assert not status.data.has_block
    assert hosts.read_bytes() == ORIGINAL


def test_unlock_without_block_writes_nothing(hosts: Path) -> None:
    replace = RefusingReplace(0)

    status = HostsFileEditor(hosts, RETRY, replace.file_system()).unlock()

    assert status.is_success
    assert replace.calls == 0


def test_a_refused_replace_is_retried(hosts: Path) -> None:
    replace = RefusingReplace(2)

    status = HostsFileEditor(hosts, RETRY, replace.file_system()).lock(("youtube.com",))

    assert status.is_success
    assert replace.calls == 3
    assert replace.sleeps == [0.01, 0.01]


def test_a_replace_refused_every_time_leaves_the_file_unchanged(hosts: Path) -> None:
    replace = RefusingReplace(10)

    status = HostsFileEditor(hosts, RETRY, replace.file_system()).lock(("youtube.com",))

    assert status.validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_ACCESS_DENIED,)
    assert hosts.read_bytes() == ORIGINAL
    assert not hosts.with_name("hosts.concentrator.tmp").exists()


def test_another_replace_error_is_a_write_failure(hosts: Path) -> None:
    replace = RefusingReplace(1, OSError("device not ready"))

    status = HostsFileEditor(hosts, RETRY, replace.file_system()).lock(("youtube.com",))

    assert status.validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_WRITE_FAILED,)
    assert hosts.read_bytes() == ORIGINAL


def test_a_missing_file_is_reported(tmp_path: Path) -> None:
    editor = HostsFileEditor(tmp_path / "hosts", RETRY)

    assert editor.inspect().validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND,)
    assert editor.lock(("a.com",)).validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND,)
    assert editor.unlock().validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND,)


def test_an_unreadable_file_is_reported(tmp_path: Path) -> None:
    folder = tmp_path / "hosts"
    folder.mkdir()

    assert HostsFileEditor(folder, RETRY).inspect().validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_UNREADABLE,)


def test_a_damaged_block_is_never_rewritten(hosts: Path) -> None:
    hosts.write_bytes(ORIGINAL + BEGIN_MARKER + b"\r\n")

    status = HostsFileEditor(hosts, RETRY).lock(("a.com",))

    assert status.validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_BLOCK_DAMAGED,)
    assert hosts.read_bytes() == ORIGINAL + BEGIN_MARKER + b"\r\n"


def test_a_backup_that_cannot_be_written_stops_the_lock(hosts: Path) -> None:
    editor = HostsFileEditor(hosts, RETRY)
    editor.backup_path.mkdir()

    status = editor.lock(("a.com",))

    assert status.validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_BACKUP_FAILED,)
    assert hosts.read_bytes() == ORIGINAL


def test_a_temporary_file_that_cannot_be_written_is_a_write_failure(hosts: Path) -> None:
    hosts.with_name("hosts.concentrator.tmp").mkdir()

    status = HostsFileEditor(hosts, RETRY).lock(("a.com",))

    assert status.validation.error_codes in {
        (ErrorCodeEnum.LOCK_HOSTS_ACCESS_DENIED,),
        (ErrorCodeEnum.LOCK_HOSTS_WRITE_FAILED,),
    }
    assert hosts.read_bytes() == ORIGINAL
