"""Empties the DNS cache of Windows, so that a changed hosts file applies at once (ADR-048)."""

import ctypes
import logging

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult

_logger = logging.getLogger(__name__)


def flush_dns_cache() -> ValidationResult:
    """Call ``DnsFlushResolverCache`` of ``dnsapi.dll`` (what ``ipconfig /flushdns`` does, without a console).

    Browsers that keep their own cache (Chrome) watch the hosts file themselves; a connection already open
    stays open until the page is reloaded.

    Returns:
        Success, or a ``LOCK_DNS_FLUSH_FAILED`` warning (the hosts file is changed anyway).
    """
    try:
        function = ctypes.WinDLL("dnsapi").DnsFlushResolverCache
    except (OSError, AttributeError) as error:
        _logger.warning("DnsFlushResolverCache unavailable: %s", error)
        return ValidationResult.warning(ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED)
    function.argtypes = []
    function.restype = ctypes.c_int
    if not function():
        _logger.warning("DnsFlushResolverCache failed")
        return ValidationResult.warning(ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED)
    _logger.info("DNS cache emptied")
    return ValidationResult.success()
