"""The whole exchange: the application adapter writes a request, the helper (run in-process) answers."""

import json
from pathlib import Path
from typing import Final, override

import pytest

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.hosts_helper.__main__ import main as helper_main
from concentrator.infrastructure.hosts.elevated_hosts_file import ElevatedHostsFile, HelperCommand, HelperSettings
from concentrator.infrastructure.hosts.hosts_file_editor import HostsFileEditor, ReplaceRetry
from concentrator.infrastructure.hosts.hosts_helper import EXIT_ANSWERED, EXIT_NO_ANSWER, EXIT_USAGE, HostsHelper
from concentrator.infrastructure.system.windows_elevation import ElevatedLauncher

ORIGINAL: Final = b"127.0.0.1 dev.local\r\n"
RETRY: Final = ReplaceRetry(count=0, delay_ms=10)
FLUSHED: Final = ValidationResult.success()
HELPER: Final = HelperCommand(executable=Path("C:/app/hosts-helper/ConcentratorHostsHelper.exe"))


def _flushed() -> ValidationResult:
    return ValidationResult.success()


def _flush_failed() -> ValidationResult:
    return ValidationResult.warning(ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED)


class InProcessLauncher(ElevatedLauncher):
    """Runs the helper in this process instead of asking Windows for administrator rights."""

    def __init__(self, helper: HostsHelper, refusal: ErrorCodeEnum | None = None) -> None:
        self.helper = helper
        self.refusal = refusal
        self.calls: list[tuple[Path, tuple[str, ...], int]] = []

    @override
    def run(self, executable: Path, arguments: tuple[str, ...], timeout_ms: int) -> DataResult[int]:
        self.calls.append((executable, arguments, timeout_ms))
        if self.refusal is not None:
            return DataResult.fail(ValidationResult.failure(self.refusal))
        return DataResult.ok(self.helper.run(Path(arguments[-1])))


class Setup:
    def __init__(self, tmp_path: Path, flush: ValidationResult = FLUSHED) -> None:
        self.hosts = tmp_path / "etc" / "hosts"
        self.hosts.parent.mkdir()
        self.hosts.write_bytes(ORIGINAL)
        self.exchange = tmp_path / "lock"
        self.launcher = InProcessLauncher(HostsHelper(DataResult.ok(self.hosts), lambda: flush))
        self.file = ElevatedHostsFile(
            HostsFileEditor(self.hosts, RETRY),
            HELPER,
            self.launcher,
            HelperSettings(exchange_dir=self.exchange, retry=RETRY, timeout_ms=30_000),
        )


def test_lock_and_unlock_go_through_the_helper(tmp_path: Path) -> None:
    setup = Setup(tmp_path)

    locked = setup.file.lock(("youtube.com",))
    unlocked = setup.file.unlock()

    assert locked.data is not None
    assert locked.data.blocked_hosts == ("youtube.com",)
    assert unlocked.data is not None
    assert not unlocked.data.has_block
    assert setup.hosts.read_bytes() == ORIGINAL
    assert list(setup.exchange.iterdir()) == []
    executable, arguments, timeout_ms = setup.launcher.calls[0]
    assert (executable, timeout_ms) == (HELPER.executable, 30_000)
    assert arguments[-1].endswith(".request.json")


def test_a_failed_dns_flush_is_a_warning(tmp_path: Path) -> None:
    setup = Setup(tmp_path, ValidationResult.warning(ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED))

    locked = setup.file.lock(("youtube.com",))

    assert locked.is_success
    assert locked.validation.error_codes == (ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED,)


def test_a_declined_request_changes_nothing(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    setup.launcher.refusal = ErrorCodeEnum.LOCK_ELEVATION_CANCELLED

    result = setup.file.lock(("youtube.com",))

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_ELEVATION_CANCELLED,)
    assert setup.hosts.read_bytes() == ORIGINAL
    assert list(setup.exchange.iterdir()) == []


def test_the_failure_of_the_helper_is_reported(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    setup.hosts.write_bytes("x".encode("utf-16"))

    result = setup.file.lock(("youtube.com",))

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_ENCODING_UNSUPPORTED,)


def test_a_request_that_cannot_be_written_is_a_helper_failure(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    blocked = tmp_path / "blocked"
    blocked.write_bytes(b"a file where the folder should be")
    setup.file = ElevatedHostsFile(
        HostsFileEditor(setup.hosts, RETRY),
        HELPER,
        setup.launcher,
        HelperSettings(exchange_dir=blocked / "lock", retry=RETRY, timeout_ms=30_000),
    )

    result = setup.file.lock(("youtube.com",))

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HELPER_FAILED,)
    assert setup.launcher.calls == []


class SilentLauncher(ElevatedLauncher):
    """A helper that ends without writing any answer."""

    @override
    def run(self, executable: Path, arguments: tuple[str, ...], timeout_ms: int) -> DataResult[int]:
        return DataResult.ok(EXIT_NO_ANSWER)


def test_no_answer_is_a_helper_failure(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    file = ElevatedHostsFile(
        HostsFileEditor(setup.hosts, RETRY),
        HELPER,
        SilentLauncher(),
        HelperSettings(exchange_dir=setup.exchange, retry=RETRY, timeout_ms=30_000),
    )

    result = file.unlock()

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HELPER_FAILED,)
    assert list(setup.exchange.iterdir()) == []


def test_the_helper_answers_an_invalid_request(tmp_path: Path) -> None:
    request = tmp_path / "x.request.json"
    request.write_bytes(json.dumps({"format": 1, "action": 9}).encode("utf-8"))

    code = HostsHelper(DataResult.ok(tmp_path / "hosts"), _flushed).run(request)

    answer = json.loads((tmp_path / "x.result.json").read_text(encoding="utf-8"))
    assert code == EXIT_ANSWERED
    assert [issue["code"] for issue in answer["issues"]] == [int(ErrorCodeEnum.LOCK_HELPER_REQUEST_INVALID)]


def test_the_helper_reports_a_missing_request_and_an_unknown_hosts_path(tmp_path: Path) -> None:
    missing_hosts: DataResult[Path] = DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND))
    request = tmp_path / "y.request.json"
    request.write_bytes(
        json.dumps({"format": 1, "action": 2, "hosts": [], "retry_count": 0, "retry_delay_ms": 10}).encode()
    )

    HostsHelper(missing_hosts, _flushed).run(request)
    HostsHelper(DataResult.ok(tmp_path / "hosts"), _flushed).run(tmp_path / "absent.request.json")

    unknown = json.loads((tmp_path / "y.result.json").read_text(encoding="utf-8"))
    absent = json.loads((tmp_path / "absent.result.json").read_text(encoding="utf-8"))
    assert [issue["code"] for issue in unknown["issues"]] == [int(ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND)]
    assert [issue["code"] for issue in absent["issues"]] == [int(ErrorCodeEnum.LOCK_HELPER_REQUEST_INVALID)]


def test_the_helper_never_overwrites_an_existing_answer(tmp_path: Path) -> None:
    request = tmp_path / "z.request.json"
    (tmp_path / "z.result.json").write_bytes(b"planted")

    assert HostsHelper(DataResult.ok(tmp_path / "hosts"), _flush_failed).run(request) == EXIT_NO_ANSWER
    assert (tmp_path / "z.result.json").read_bytes() == b"planted"


def test_the_helper_refuses_a_redirected_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def is_junction(path: Path) -> bool:
        return path == tmp_path

    monkeypatch.setattr(Path, "is_junction", is_junction)

    assert HostsHelper(DataResult.ok(tmp_path / "hosts"), _flushed).run(tmp_path / "j.request.json") == EXIT_NO_ANSWER
    assert not (tmp_path / "j.result.json").exists()


def test_the_entry_point_needs_exactly_one_argument() -> None:
    assert helper_main([]) == EXIT_USAGE
    assert helper_main(["a", "b"]) == EXIT_USAGE
