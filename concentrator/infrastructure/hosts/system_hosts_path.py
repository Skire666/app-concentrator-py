"""Where Windows keeps the hosts file: the ``DataBasePath`` of the TCP/IP parameters, as the resolver reads it."""

import logging
import winreg
from pathlib import Path
from typing import Final

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult

_logger = logging.getLogger(__name__)

PARAMETERS_KEY: Final = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters"
DATABASE_VALUE: Final = "DataBasePath"
HOSTS_FILE_NAME: Final = "hosts"


def system_hosts_path() -> DataResult[Path]:
    """Return the hosts file of this Windows installation.

    Returns:
        ``<DataBasePath>/hosts`` (usually ``C:/Windows/System32/drivers/etc/hosts``), or
        ``LOCK_HOSTS_NOT_FOUND`` when the registry value cannot be read.
    """
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, PARAMETERS_KEY) as key:
            value, kind = winreg.QueryValueEx(key, DATABASE_VALUE)
    except OSError as error:
        _logger.warning("Cannot read %s of the TCP/IP parameters: %s", DATABASE_VALUE, error)
        return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND))
    if not isinstance(value, str) or not value:
        _logger.warning("%s of the TCP/IP parameters is not a folder: type %d", DATABASE_VALUE, kind)
        return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_NOT_FOUND))
    folder = winreg.ExpandEnvironmentStrings(value) if kind == winreg.REG_EXPAND_SZ else value
    return DataResult.ok(Path(folder) / HOSTS_FILE_NAME)
