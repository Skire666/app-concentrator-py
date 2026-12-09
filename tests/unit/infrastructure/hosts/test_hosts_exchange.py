import json
from pathlib import Path

import pytest

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.severity_enum import SeverityEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.infrastructure.hosts.hosts_action_enum import HostsActionEnum
from concentrator.infrastructure.hosts.hosts_exchange import HostsExchange, HostsRequest, result_path_for
from concentrator.infrastructure.hosts.hosts_file_editor import ReplaceRetry

REQUEST = HostsRequest(
    action=HostsActionEnum.LOCK, hosts=("youtube.com", "www.youtube.com"), retry=ReplaceRetry(count=5, delay_ms=200)
)


def _request(**changes: object) -> bytes:
    document: dict[str, object] = {
        "format": 1,
        "action": 1,
        "hosts": ["youtube.com"],
        "retry_count": 5,
        "retry_delay_ms": 200,
    }
    document.update(changes)
    return json.dumps(document).encode("utf-8")


def test_request_round_trip() -> None:
    assert HostsExchange.decode_request(HostsExchange.encode_request(REQUEST)).data == REQUEST


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        b"\xff\xfe",
        b"[1, 2]",
        _request(format=2),
        _request(action=3),
        _request(action=True),
        _request(hosts="youtube.com"),
        _request(hosts=["YouTube.com"]),
        _request(hosts=["*.youtube.com"]),
        _request(hosts=["evil.com 1.2.3.4"]),
        _request(hosts=[1]),
        _request(retry_count=21),
        _request(retry_delay_ms="200"),
        b" " * 1_000_001,
    ],
)
def test_a_request_the_helper_cannot_trust_is_refused(content: bytes) -> None:
    result = HostsExchange.decode_request(content)

    assert result.validation.error_codes == (ErrorCodeEnum.LOCK_HELPER_REQUEST_INVALID,)


def test_unlock_request_without_names_is_accepted() -> None:
    result = HostsExchange.decode_request(_request(action=2, hosts=[]))

    assert result.data is not None
    assert result.data.action is HostsActionEnum.UNLOCK


def test_result_round_trip_keeps_codes_severities_fields_and_params() -> None:
    outcome = ValidationResult.warning(ErrorCodeEnum.LOCK_DNS_FLUSH_FAILED, field="dns", reason="x").merge(
        ValidationResult.failure(ErrorCodeEnum.LOCK_HOSTS_ACCESS_DENIED)
    )

    decoded = HostsExchange.decode_result(HostsExchange.encode_result(outcome))

    assert decoded.data == outcome
    assert decoded.data is not None
    assert decoded.data.issues[0].severity is SeverityEnum.WARNING


@pytest.mark.parametrize(
    "content",
    [
        b"{}",
        b'{"format": 1}',
        b'{"format": 1, "issues": [{"code": "x"}]}',
        b'{"format": 1, "issues": [3]}',
        b'{"format": 1, "issues": [{"code": 1, "severity": 4, "field": "", "params": 2}]}',
    ],
)
def test_an_unreadable_answer_is_a_helper_failure(content: bytes) -> None:
    assert HostsExchange.decode_result(content).validation.error_codes == (ErrorCodeEnum.LOCK_HELPER_FAILED,)


def test_result_path_sits_next_to_the_request() -> None:
    assert result_path_for(Path("C:/x/0123.request.json")) == Path("C:/x/0123.result.json")
