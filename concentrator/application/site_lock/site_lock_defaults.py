"""Values of the ``[lock]`` section used by the use cases, the read pipeline and the presentation."""

from dataclasses import dataclass
from typing import Final, Self

from concentrator.application.common.app_config import LockSection
from concentrator.domain.site_lock.free_time import FreeTimeQuota
from concentrator.domain.site_lock.site_lock_rules import SiteLockLimits

SECONDS_PER_MINUTE: Final = 60
SECONDS_PER_HOUR: Final = 3600


@dataclass(frozen=True, slots=True, kw_only=True)
class ChallengeBounds:
    """Shape of the unlock question.

    Attributes:
        terms: Number of numbers to add.
        min_term: Smallest number.
        max_term: Largest number.
    """

    terms: int
    min_term: int
    max_term: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteLockDefaults:
    """Limits and timings of the Lock page.

    Attributes:
        limits: Bounds applied by the domain rules (sites and free time).
        relock_retry_seconds: Delay before asking again to block the sites at the end of the free time.
        challenge: Shape of the unlock question.
        history_seconds: How far back the most visited sites are counted.
        top_sites_count: Number of most visited sites shown.
    """

    limits: SiteLockLimits
    relock_retry_seconds: int
    challenge: ChallengeBounds
    history_seconds: int
    top_sites_count: int

    @classmethod
    def from_section(cls, section: LockSection) -> Self:
        """Build the values from the ``[lock]`` section.

        Args:
            section: Loaded section.

        Returns:
            The defaults.
        """
        quota = FreeTimeQuota(
            allowance_seconds=section.free_minutes * SECONDS_PER_MINUTE,
            window_seconds=section.free_window_minutes * SECONDS_PER_MINUTE,
            minimum_seconds=section.min_free_seconds,
        )
        return cls(
            limits=SiteLockLimits(max_sites=section.max_sites, free_time=quota),
            relock_retry_seconds=section.relock_retry_seconds,
            challenge=ChallengeBounds(
                terms=section.challenge_terms, min_term=section.challenge_min_term, max_term=section.challenge_max_term
            ),
            history_seconds=section.history_hours * SECONDS_PER_HOUR,
            top_sites_count=section.top_sites_count,
        )
