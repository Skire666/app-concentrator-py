"""Windows adapters of the Lock page that do not need administrator rights to be tested."""

import ctypes
import winreg
from pathlib import Path

import pytest

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.infrastructure.hosts import system_hosts_path as hosts_path_module
from concentrator.infrastructure.hosts.system_hosts_path import system_hosts_path
from concentrator.infrastructure.system import windows_dns
from concentrator.infrastructure.system.secrets_random import SecretsRandomNumbers
from concentrator.infrastructure.system.windows_elevation import ShellElevatedLauncher

REFUSED = "access denied"


class FakeFunction:
    def __init__(self, result: int) -> None:
        self.result = result
        self.argtypes: list[object] = []
        self.restype: object = None

    def __call__(self) -> int:
        return self.result


class FakeLibrary:
    def __init__(self, result: int) -> None:
        self.DnsFlushResolverCache = FakeFunction(result)


def test_system_hosts_path_comes_from_the_tcpip_parameters() -> None:
    result = system_hosts_path()

    assert result.data is not None
    assert result.data.name == "hosts"
    assert result.data.parent.name.lower() == "etc"


def test_system_hosts_path_reports_an_unreadable_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(key: int, sub_key: str) -> object:
        assert (key, sub_key) == (winreg.HKEY_LOCAL_MACHINE, hosts_path_module.PARAMETERS_KEY)
        raise PermissionError(REFUSED)

    monkeypatch.setattr(hosts_path_module.winreg, "OpenKey", refuse)

    assert system_hosts_path().validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND,)


def test_system_hosts_path_reports_a_value_that_is_not_a_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    def query(key: object, name: str) -> tuple[object, int]:
        assert key is not None
        assert name == hosts_path_module.DATABASE_VALUE
        return 3, winreg.REG_DWORD

    monkeypatch.setattr(hosts_path_module.winreg, "QueryValueEx", query)

    assert system_hosts_path().validation.error_codes == (ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND,)


@pytest.mark.parametrize(("result", "codes"), [(1, ()), (0, (ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED,))])
def test_flush_dns_cache_reports_a_failure_as_a_warning(
    monkeypatch: pytest.MonkeyPatch, result: int, codes: tuple[ErrorCodeEnum, ...]
) -> None:
    def library(name: str) -> FakeLibrary:
        assert name == "dnsapi"
        return FakeLibrary(result)

    monkeypatch.setattr(windows_dns.ctypes, "WinDLL", library)

    flushed = windows_dns.flush_dns_cache()

    assert flushed.is_success
    assert flushed.error_codes == codes


def test_flush_dns_cache_without_the_library_is_a_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> object:
        raise OSError(name)

    monkeypatch.setattr(windows_dns.ctypes, "WinDLL", missing)

    assert windows_dns.flush_dns_cache().error_codes == (ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED,)


def test_a_missing_helper_is_never_started(tmp_path: Path) -> None:
    result = ShellElevatedLauncher().run(tmp_path / "missing.exe", ("request.json",), 1000)

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_ELEVATION_FAILED,)


def test_random_integers_stay_within_their_bounds() -> None:
    numbers = SecretsRandomNumbers()

    drawn = {numbers.integer(1, 3) for _ in range(200)}

    assert drawn == {1, 2, 3}
    assert numbers.integer(7, 7) == 7
    assert ctypes.sizeof(ctypes.c_int) == 4
