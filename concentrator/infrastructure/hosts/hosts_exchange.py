"""Request and answer files exchanged with the elevated hosts helper (JSON, ADR-048).

The helper trusts nothing in the request: the action, every name and the retry values are checked again,
and the names can only be written with the blocking addresses of ``HostsDocument``.
"""

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.severity_enum import SeverityEnum
from concentrator.domain.common.validation_issue import ValidationIssue
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.host_name import HostName
from concentrator.domain.site_lock.site_lock_rules import SiteLockRules
from concentrator.infrastructure.hosts.hosts_action_enum import HostsActionEnum
from concentrator.infrastructure.hosts.hosts_file_editor import ReplaceRetry

_logger = logging.getLogger(__name__)

FORMAT_VERSION: Final = 1
REQUEST_SUFFIX: Final = ".request.json"
RESULT_SUFFIX: Final = ".result.json"
ENCODING: Final = "utf-8"
MAX_EXCHANGE_BYTES: Final = 1_000_000
MAX_REQUEST_HOSTS: Final = 10_000
RETRY_COUNT_RANGE: Final = (0, 20)
RETRY_DELAY_RANGE: Final = (10, 5_000)
FORMAT_KEY: Final = "format"
ACTION_KEY: Final = "action"
HOSTS_KEY: Final = "hosts"
RETRY_COUNT_KEY: Final = "retry_count"
RETRY_DELAY_KEY: Final = "retry_delay_ms"
ISSUES_KEY: Final = "issues"
CODE_KEY: Final = "code"
SEVERITY_KEY: Final = "severity"
FIELD_KEY: Final = "field"
PARAMS_KEY: Final = "params"
_ACTIONS: Final = frozenset({HostsActionEnum.LOCK, HostsActionEnum.UNLOCK})
ACTION_RANGE: Final = (int(HostsActionEnum.LOCK), int(HostsActionEnum.UNLOCK))
PAIR_LENGTH: Final = 2

type Document = Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class HostsRequest:
    """What the application asks the helper.

    Attributes:
        action: Lock (write the block) or unlock (remove it).
        hosts: Names of the block (lock only).
        retry: Retries of the final replacement of the hosts file.
    """

    action: HostsActionEnum
    hosts: tuple[str, ...]
    retry: ReplaceRetry


def result_path_for(request_path: Path) -> Path:
    """Return where the helper writes its answer.

    Args:
        request_path: ``<name>.request.json``.

    Returns:
        ``<name>.result.json`` in the same folder.
    """
    return request_path.with_name(request_path.name.removesuffix(REQUEST_SUFFIX) + RESULT_SUFFIX)


def _load(content: bytes) -> Document | None:
    """Parse a JSON object.

    Args:
        content: File bytes.

    Returns:
        The object, or ``None`` when the bytes are not a JSON object of the current format.
    """
    if len(content) > MAX_EXCHANGE_BYTES:
        return None
    try:
        loaded: object = json.loads(content.decode(ENCODING))
    except ValueError as error:
        _logger.warning("Hosts helper exchange file is not valid JSON: %s", error)
        return None
    if not isinstance(loaded, dict):
        return None
    document = cast("Document", loaded)
    return document if document.get(FORMAT_KEY) == FORMAT_VERSION else None


def _integer(document: Document, key: str, bounds: tuple[int, int]) -> int | None:
    """Read an integer within bounds.

    Args:
        document: Parsed object.
        key: Key to read.
        bounds: Smallest and largest accepted values.

    Returns:
        The value, or ``None`` when absent, not an integer or out of bounds.
    """
    value = document.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    low, high = bounds
    return value if low <= value <= high else None


def _hosts(document: Document) -> tuple[str, ...] | None:
    """Read the names of a request, each one valid and already normalized.

    Args:
        document: Parsed request.

    Returns:
        The names, or ``None`` when one of them is not acceptable.
    """
    value = document.get(HOSTS_KEY)
    if not isinstance(value, list):
        return None
    names = cast("list[object]", value)
    if len(names) > MAX_REQUEST_HOSTS or not all(isinstance(name, str) for name in names):
        return None
    hosts = tuple(cast("list[str]", names))
    for name in hosts:
        host = HostName(name)
        if HostName.from_text(name) != host or SiteLockRules.validate_host(host, HOSTS_KEY).is_failure:
            return None
    return hosts


class HostsExchange:
    """Encodes and decodes the request and answer files."""

    @staticmethod
    def encode_request(request: HostsRequest) -> bytes:
        """Write a request.

        Args:
            request: What the helper must do.

        Returns:
            The JSON bytes.
        """
        document = {
            FORMAT_KEY: FORMAT_VERSION,
            ACTION_KEY: int(request.action),
            HOSTS_KEY: list(request.hosts),
            RETRY_COUNT_KEY: request.retry.count,
            RETRY_DELAY_KEY: request.retry.delay_ms,
        }
        return json.dumps(document).encode(ENCODING)

    @staticmethod
    def decode_request(content: bytes) -> DataResult[HostsRequest]:
        """Read and check a request (helper side).

        Args:
            content: File bytes.

        Returns:
            The request, or ``LOCK_HELPER_REQUEST_INVALID``.
        """
        document = _load(content)
        invalid: DataResult[HostsRequest] = DataResult.fail(
            ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_REQUEST_INVALID)
        )
        if document is None:
            return invalid
        action = HostsActionEnum.parse(_integer(document, ACTION_KEY, ACTION_RANGE) or HostsActionEnum.UNSET)
        hosts = _hosts(document)
        count = _integer(document, RETRY_COUNT_KEY, RETRY_COUNT_RANGE)
        delay = _integer(document, RETRY_DELAY_KEY, RETRY_DELAY_RANGE)
        if action not in _ACTIONS or hosts is None or count is None or delay is None:
            return invalid
        return DataResult.ok(HostsRequest(action=action, hosts=hosts, retry=ReplaceRetry(count=count, delay_ms=delay)))

    @staticmethod
    def encode_result(result: ValidationResult) -> bytes:
        """Write the outcome of a request (helper side).

        Args:
            result: Outcome of the change of the hosts file.

        Returns:
            The JSON bytes.
        """
        issues = [
            {
                CODE_KEY: int(issue.code),
                SEVERITY_KEY: int(issue.severity),
                FIELD_KEY: issue.field,
                PARAMS_KEY: [list(pair) for pair in issue.params],
            }
            for issue in result.issues
        ]
        return json.dumps({FORMAT_KEY: FORMAT_VERSION, ISSUES_KEY: issues}).encode(ENCODING)

    @staticmethod
    def decode_result(content: bytes) -> DataResult[ValidationResult]:
        """Read the outcome written by the helper.

        Args:
            content: File bytes.

        Returns:
            The outcome, or ``LOCK_HELPER_FAILED`` for an unreadable answer.
        """
        document = _load(content)
        entries = document.get(ISSUES_KEY) if document is not None else None
        if not isinstance(entries, list):
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_FAILED))
        issues = [_issue(entry) for entry in cast("list[object]", entries)]
        if any(issue is None for issue in issues):
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_FAILED))
        return DataResult.ok(ValidationResult.of(*(issue for issue in issues if issue is not None)))


def _issue(entry: object) -> ValidationIssue | None:
    """Read one issue of an answer.

    Args:
        entry: Parsed JSON value.

    Returns:
        The issue, or ``None`` when the entry is malformed.
    """
    if not isinstance(entry, dict):
        return None
    document = cast("Document", entry)
    code = document.get(CODE_KEY)
    severity = document.get(SEVERITY_KEY)
    field = document.get(FIELD_KEY)
    params = document.get(PARAMS_KEY)
    if not isinstance(code, int) or not isinstance(severity, int) or not isinstance(field, str):
        return None
    if not isinstance(params, list):
        return None
    pairs = [cast("list[object]", pair) for pair in cast("list[object]", params) if isinstance(pair, list)]
    texts = tuple((str(pair[0]), str(pair[1])) for pair in pairs if len(pair) == PAIR_LENGTH)
    return ValidationIssue(
        code=ErrorCodeEnum.parse(code), severity=SeverityEnum.parse(severity), field=field, params=texts
    )
