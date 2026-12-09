"""Free time: at most an allowance within any sliding window (``[lock]`` of ``concentrator.ini``)."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Self

from concentrator.domain.site_lock.free_period import FreePeriod


@dataclass(frozen=True, slots=True, kw_only=True)
class FreeTimeQuota:
    """Bounds of the free time (``[lock]`` of ``concentrator.ini``).

    Attributes:
        allowance_seconds: Free time allowed within any window.
        window_seconds: Length of the sliding window.
        minimum_seconds: Free time that must be left to start a period.
    """

    allowance_seconds: int
    window_seconds: int
    minimum_seconds: int

    @property
    def window(self) -> timedelta:
        """Length of the sliding window."""
        return timedelta(seconds=self.window_seconds)


@dataclass(frozen=True, slots=True)
class FreeTimeLedger:
    """Periods of free time taken recently, oldest first.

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

    def used_seconds(self, now: datetime, quota: FreeTimeQuota) -> int:
        """Return the free time taken within the window that ends now.

        Args:
            now: End of the window.
            quota: Window length.

        Returns:
            Whole seconds.
        """
        start = now - quota.window
        return sum(period.seconds_within(start, now) for period in self.periods)

    def remaining_seconds(self, now: datetime, quota: FreeTimeQuota) -> int:
        """Return the free time that can still be taken now.

        Args:
            now: Current instant.
            quota: Allowance and window.

        Returns:
            Whole seconds, never negative.
        """
        return max(0, quota.allowance_seconds - self.used_seconds(now, quota))

    def can_start(self, now: datetime, quota: FreeTimeQuota) -> bool:
        """Tell whether enough free time is left to start a period.

        Args:
            now: Current instant.
            quota: Allowance, window and minimum.

        Returns:
            Whether at least ``minimum_seconds`` are left.
        """
        return self.remaining_seconds(now, quota) >= quota.minimum_seconds

    def next_available_at(self, now: datetime, quota: FreeTimeQuota) -> datetime | None:
        """Return when a period can start again, if no other free time is taken meanwhile.

        Args:
            now: Current instant.
            quota: Allowance, window and minimum.

        Returns:
            ``None`` when a period can start now, else the first instant (whole second) it can.
        """
        if self.can_start(now, quota):
            return None
        low = max([now, *(period.ended_at for period in self.periods)])
        high = low + quota.window
        if self.can_start(low, quota):
            return low
        while high - low > timedelta(seconds=1):
            middle = low + (high - low) // 2
            middle = middle.replace(microsecond=0)
            if self.can_start(middle, quota):
                high = middle
            else:
                low = middle
        return high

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
        """Forget the periods that ended before the window that ends now.

        Args:
            now: Current instant.
            quota: Window length.

        Returns:
            The recent periods only.
        """
        start = now - quota.window
        return type(self)(tuple(period for period in self.periods if period.ended_at > start))
