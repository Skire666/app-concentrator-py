"""Free time: an allowance per cycle of fixed length (30 minutes per 3 hours by default, ``[lock]`` of the ini).

The first free period starts a cycle; every free period started during the cycle uses its allowance; when the
cycle is over, the whole allowance is back at once, and the next free period starts a new cycle (owner
decision, ADR-048 amendment of 2026-12-10).
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Self

from concentrator.domain.site_lock.free_period import FreePeriod


@dataclass(frozen=True, slots=True, kw_only=True)
class FreeTimeQuota:
    """Bounds of the free time (``[lock]`` of ``concentrator.ini``).

    Attributes:
        allowance_seconds: Free time allowed within one cycle.
        window_seconds: Length of a cycle, counted from its first free period.
        minimum_seconds: Free time that must be left to start a period.
    """

    allowance_seconds: int
    window_seconds: int
    minimum_seconds: int

    @property
    def window(self) -> timedelta:
        """Length of a cycle."""
        return timedelta(seconds=self.window_seconds)


@dataclass(frozen=True, slots=True)
class FreeTimeLedger:
    """Periods of free time of the current cycle, oldest first.

    Attributes:
        periods: The periods; the last one may still run (its end is then the planned end).
    """

    periods: tuple[FreePeriod, ...] = ()

    def __len__(self) -> int:
        """Return the number of periods.

        Returns:
            The count.
        """
        return len(self.periods)

    def __iter__(self) -> Iterator[FreePeriod]:
        """Iterate over the periods, oldest first.

        Returns:
            The iterator.
        """
        return iter(self.periods)

    def cycle_ends_at(self, now: datetime, quota: FreeTimeQuota) -> datetime | None:
        """Return when the cycle running now ends, and the whole allowance is back.

        Args:
            now: Current instant.
            quota: Length of a cycle.

        Returns:
            The end of the cycle, ``None`` when no cycle runs (the whole allowance is available).
        """
        cycle = self._last_cycle(quota)
        if not cycle:
            return None
        ends_at = cycle[0].started_at + quota.window
        return ends_at if now < ends_at else None

    def used_seconds(self, now: datetime, quota: FreeTimeQuota) -> int:
        """Return the free time taken in the cycle running now (a running period counts up to now).

        Args:
            now: Current instant.
            quota: Length of a cycle.

        Returns:
            Whole seconds, 0 when no cycle runs.
        """
        if self.cycle_ends_at(now, quota) is None:
            return 0
        return sum(period.seconds_within(period.started_at, now) for period in self._last_cycle(quota))

    def remaining_seconds(self, now: datetime, quota: FreeTimeQuota) -> int:
        """Return the free time that can still be taken now.

        Args:
            now: Current instant.
            quota: Allowance and cycle length.

        Returns:
            Whole seconds, never negative.
        """
        return max(0, quota.allowance_seconds - self.used_seconds(now, quota))

    def can_start(self, now: datetime, quota: FreeTimeQuota) -> bool:
        """Tell whether enough free time is left to start a period.

        Args:
            now: Current instant.
            quota: Allowance, cycle length and minimum.

        Returns:
            Whether at least ``minimum_seconds`` are left.
        """
        return self.remaining_seconds(now, quota) >= quota.minimum_seconds

    def next_available_at(self, now: datetime, quota: FreeTimeQuota) -> datetime | None:
        """Return when a period can start again: the end of the cycle running now.

        Args:
            now: Current instant.
            quota: Allowance, cycle length and minimum.

        Returns:
            ``None`` when a period can start now, else the end of the cycle.
        """
        if self.can_start(now, quota):
            return None
        return self.cycle_ends_at(now, quota)

    def with_period(self, period: FreePeriod) -> Self:
        """Append a period that starts now.

        Args:
            period: The new period, with its planned end.

        Returns:
            The changed ledger.
        """
        return type(self)((*self.periods, period))

    def with_last_end(self, ended_at: datetime) -> Self:
        """Set the end of the last period (blocked again early or late).

        Args:
            ended_at: Instant the sites were blocked again.

        Returns:
            The changed ledger, the same one when there is no period.
        """
        if not self.periods:
            return self
        *earlier, last = self.periods
        return type(self)((*earlier, last.with_end(ended_at)))

    def pruned(self, now: datetime, quota: FreeTimeQuota) -> Self:
        """Keep only the periods of the cycle running now (none when it is over).

        Args:
            now: Current instant.
            quota: Length of a cycle.

        Returns:
            The periods that still count.
        """
        if self.cycle_ends_at(now, quota) is None:
            return type(self)()
        return type(self)(self._last_cycle(quota))

    def _last_cycle(self, quota: FreeTimeQuota) -> tuple[FreePeriod, ...]:
        """Return the periods of the last cycle: a period starts a cycle when the previous one is over.

        Args:
            quota: Length of a cycle.

        Returns:
            The periods, oldest first; empty without any period.
        """
        start = 0
        for index, period in enumerate(self.periods):
            if period.started_at >= self.periods[start].started_at + quota.window:
                start = index
        return self.periods[start:]
