import pytest

from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.host_name import HostName
from concentrator.domain.site_lock.site_lock_rules import SiteLockRules


@pytest.mark.parametrize(
    ("typed", "normalized"),
    [
        ("www.youtube.com", "www.youtube.com"),
        ("  WWW.YouTube.COM  ", "www.youtube.com"),
        ("https://www.youtube.com/watch?v=1", "www.youtube.com"),
        ("http://user:secret@reddit.com:8080/r/python", "reddit.com"),
        ("youtube.com.", "youtube.com"),
        ("youtube.com#top", "youtube.com"),
        ("youtube.com\\path", "youtube.com"),
        ("ftp://files.example.org", "files.example.org"),
        ("::1", "::1"),
        ("", ""),
    ],
)
def test_from_text_normalizes_what_the_user_typed(typed: str, normalized: str) -> None:
    assert HostName.from_text(typed).value == normalized


def test_variants_add_the_counterpart_with_or_without_www() -> None:
    assert HostName("youtube.com").variants == ("youtube.com", "www.youtube.com")
    assert HostName("www.youtube.com").variants == ("www.youtube.com", "youtube.com")
    assert HostName("m.youtube.com").variants == ("m.youtube.com", "www.m.youtube.com")


def test_bare_removes_only_a_leading_www() -> None:
    assert HostName("www.youtube.com").bare == "youtube.com"
    assert HostName("wwwyoutube.com").bare == "wwwyoutube.com"


@pytest.mark.parametrize(
    "name", ["youtube.com", "www.youtube.com", "m.youtube.com", "my-site.co.uk", "_dmarc.example.com", "a.b"]
)
def test_validate_host_accepts_site_names(name: str) -> None:
    assert SiteLockRules.validate_host(HostName(name), "sites.0").is_success


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("*.youtube.com", ErrorCodeEnum.LOCK_SITE_WILDCARD),
        ("192.168.1.10", ErrorCodeEnum.LOCK_SITE_IP_ADDRESS),
        ("::1", ErrorCodeEnum.LOCK_SITE_IP_ADDRESS),
        ("[2001:db8::1]", ErrorCodeEnum.LOCK_SITE_IP_ADDRESS),
        ("localhost", ErrorCodeEnum.LOCK_SITE_INVALID),
        ("café.fr", ErrorCodeEnum.LOCK_SITE_INVALID),
        ("-bad.com", ErrorCodeEnum.LOCK_SITE_INVALID),
        ("bad-.com", ErrorCodeEnum.LOCK_SITE_INVALID),
        ("two..dots.com", ErrorCodeEnum.LOCK_SITE_INVALID),
        ("site.123", ErrorCodeEnum.LOCK_SITE_INVALID),
        ("with space.com", ErrorCodeEnum.LOCK_SITE_INVALID),
        (f"{'a' * 64}.com", ErrorCodeEnum.LOCK_SITE_INVALID),
        (".".join(["abcdefghij"] * 25) + ".com", ErrorCodeEnum.LOCK_SITE_INVALID),
    ],
)
def test_validate_host_rejects_what_the_hosts_file_cannot_block(name: str, code: ErrorCodeEnum) -> None:
    result = SiteLockRules.validate_host(HostName(name), "sites.3")

    assert result.error_codes == (code,)
    assert result.issues[0].field == "sites.3"
    assert dict(result.issues[0].params) == {"site": name}


def test_blocked_sites_skip_blank_lines_and_keep_the_order() -> None:
    sites = BlockedSites.from_lines(["https://www.YouTube.com/", "", "  ", "reddit.com", "youtube.com"])

    assert sites.lines == ("www.youtube.com", "reddit.com", "youtube.com")
    assert len(sites) == 3
    assert [host.value for host in sites] == list(sites.lines)


def test_hosts_to_block_lists_each_variant_once() -> None:
    sites = BlockedSites.from_lines(["www.youtube.com", "youtube.com", "reddit.com"])

    assert sites.hosts_to_block() == ("www.youtube.com", "youtube.com", "reddit.com", "www.reddit.com")


def test_deduplicated_keeps_the_first_occurrence() -> None:
    sites = BlockedSites.from_lines(["b.com", "a.com", "B.com"])

    assert sites.deduplicated().lines == ("b.com", "a.com")
