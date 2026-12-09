"""One period of free time: the sites were unblocked between two instants."""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Self


@dataclass(frozen=True, slots=True, kw_only=True)
class FreePeriod:
    """Free time taken from the quota.

    Attributes:
        started_at: When the sites were unblocked (timezone-aware UTC).
        ended_at: When they were blocked again, or the planned end while the period runs.
    """

    started_at: datetime
    ended_at: datetime

    def seconds_within(self, start: datetime, end: datetime) -> int:
        """Return how much of the period falls inside an interval.

        Args:
            start: Start of the interval.
            end: End of the interval.

        Returns:
            Whole seconds, 0 when they do not overlap.
        """
        overlap = min(self.ended_at, end) - max(self.started_at, start)
        return max(0, int(overlap.total_seconds()))

    def with_end(self, ended_at: datetime) -> Self:
        """Return the period ending at another instant (ended early, or blocked again late).

        Args:
            ended_at: New end, never before the start.

        Returns:
            The changed period.
        """
        return replace(self, ended_at=max(ended_at, self.started_at))
