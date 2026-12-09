"""Business rules of the site lock."""

import re
from dataclasses import dataclass
from typing import Final

from concentrator.domain.common.entity_rules import EntityRules
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.time_rules import TimeRules
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_time import FreeTimeLedger, FreeTimeQuota
from concentrator.domain.site_lock.host_name import LABEL_SEPARATOR, PORT_SEPARATOR, HostName
from concentrator.domain.site_lock.site_lock import SiteLock
from concentrator.domain.site_lock.unlock_challenge import UnlockChallenge

SITES_FIELD: Final = "sites"
FREE_PERIODS_FIELD: Final = "free_periods"
STARTED_AT_FIELD: Final = "started_at"
ENDED_AT_FIELD: Final = "ended_at"
ANSWER_FIELD: Final = "answer"
SITE_PARAM: Final = "site"
WILDCARD: Final = "*"
IPV6_OPENING: Final = "["
MAX_HOST_LENGTH: Final = 253
MAX_LABEL_LENGTH: Final = 63
MIN_LABELS: Final = 2
_LABEL: Final = re.compile(r"^[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?$")
_IPV4: Final = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteLockLimits:
    """Bounds from ``concentrator.ini`` (``[lock]``).

    Attributes:
        max_sites: Most sites in the list.
        free_time: Allowance, window and minimum of the free time.
    """

    max_sites: int
    free_time: FreeTimeQuota


def _is_ip_address(value: str) -> bool:
    """Tell whether a name is an IPv4 or IPv6 address.

    Args:
        value: Normalized name.

    Returns:
        Whether the hosts file could not block it as a name.
    """
    return bool(_IPV4.match(value)) or PORT_SEPARATOR in value or value.startswith(IPV6_OPENING)


def _is_valid_name(value: str) -> bool:
    """Tell whether a name has at least two valid labels and does not end with a number.

    Args:
        value: Normalized name.

    Returns:
        Whether the hosts file accepts it.
    """
    if not value.isascii() or len(value) > MAX_HOST_LENGTH:
        return False
    labels = value.split(LABEL_SEPARATOR)
    if len(labels) < MIN_LABELS or labels[-1].isdigit():
        return False
    return all(len(label) <= MAX_LABEL_LENGTH and _LABEL.match(label) for label in labels)


class SiteLockRules:
    """Stateless validation of the lock. Field paths are those of the ``[site_lock]`` section."""

    @staticmethod
    def validate(site_lock: SiteLock, limits: SiteLockLimits) -> ValidationResult:
        """Check the identity, the sites and the free time periods.

        Args:
            site_lock: Lock to check.
            limits: Bounds from the ini.

        Returns:
            The merged result.
        """
        return EntityRules.validate_identity(site_lock).merge(
            SiteLockRules.validate_sites(site_lock.sites, limits.max_sites),
            SiteLockRules.validate_free_time(site_lock.free_time),
        )

    @staticmethod
    def validate_sites(sites: BlockedSites, max_sites: int) -> ValidationResult:
        """Check every name, warn about duplicates and check the count.

        Args:
            sites: Names to check.
            max_sites: ``lock.max_sites``.

        Returns:
            The issues of each name (field ``sites.<index>``), ``LOCK_SITE_DUPLICATE`` warnings, and
            ``LOCK_SITES_TOO_MANY`` (``max``) on ``sites``.
        """
        result = ValidationResult.success()
        seen: set[HostName] = set()
        for index, host in enumerate(sites):
            field = f"{SITES_FIELD}.{index}"
            result = result.merge(SiteLockRules.validate_host(host, field))
            if host in seen:
                result = result.merge(
                    ValidationResult.warning(ErrorCodeEnum.LOCK_SITE_DUPLICATE, field=field, site=host.value)
                )
            seen.add(host)
        if len(sites.deduplicated()) > max_sites:
            result = result.merge(
                ValidationResult.failure(ErrorCodeEnum.LOCK_SITES_TOO_MANY, field=SITES_FIELD, max=max_sites)
            )
        return result

    @staticmethod
    def validate_host(host: HostName, field: str) -> ValidationResult:
        """Check one name.

        Args:
            host: Normalized name.
            field: Field path reported in the issue.

        Returns:
            Success, ``LOCK_SITE_WILDCARD``, ``LOCK_SITE_IP_ADDRESS`` or ``LOCK_SITE_INVALID`` (``site``).
        """
        value = host.value
        if WILDCARD in value:
            return ValidationResult.failure(ErrorCodeEnum.LOCK_SITE_WILDCARD, field=field, site=value)
        if _is_ip_address(value):
            return ValidationResult.failure(ErrorCodeEnum.LOCK_SITE_IP_ADDRESS, field=field, site=value)
        if not _is_valid_name(value):
            return ValidationResult.failure(ErrorCodeEnum.LOCK_SITE_INVALID, field=field, site=value)
        return ValidationResult.success()

    @staticmethod
    def validate_lockable(sites: BlockedSites) -> ValidationResult:
        """Check that there is something to block.

        Args:
            sites: Stored list.

        Returns:
            Success or ``LOCK_SITES_EMPTY`` on ``sites``.
        """
        if len(sites):
            return ValidationResult.success()
        return ValidationResult.failure(ErrorCodeEnum.LOCK_SITES_EMPTY, field=SITES_FIELD)

    @staticmethod
    def validate_free_time(free_time: FreeTimeLedger) -> ValidationResult:
        """Check the instants of every period.

        Args:
            free_time: Periods to check.

        Returns:
            ``DATETIME_NOT_UTC`` on a non-UTC instant, ``LOCK_FREE_PERIOD_INVALID`` on an end before the start
            (fields ``free_periods.<index>.<instant>``).
        """
        result = ValidationResult.success()
        for index, period in enumerate(free_time):
            prefix = f"{FREE_PERIODS_FIELD}.{index}"
            instants = TimeRules.validate_utc(period.started_at, f"{prefix}.{STARTED_AT_FIELD}").merge(
                TimeRules.validate_utc(period.ended_at, f"{prefix}.{ENDED_AT_FIELD}")
            )
            if instants.is_success and period.ended_at < period.started_at:
                instants = ValidationResult.failure(
                    ErrorCodeEnum.LOCK_FREE_PERIOD_INVALID, field=f"{prefix}.{ENDED_AT_FIELD}"
                )
            result = result.merge(instants)
        return result

    @staticmethod
    def validate_answer(challenge: UnlockChallenge, answer: int | None) -> ValidationResult:
        """Check the answer to the unlock question.

        Args:
            challenge: Question asked.
            answer: Number typed, ``None`` when the field is empty.

        Returns:
            Success or ``LOCK_ANSWER_WRONG`` on ``answer``.
        """
        if answer == challenge.total:
            return ValidationResult.success()
        return ValidationResult.failure(ErrorCodeEnum.LOCK_ANSWER_WRONG, field=ANSWER_FIELD)
