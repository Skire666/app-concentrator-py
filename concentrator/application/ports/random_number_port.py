"""Random numbers (the numbers of the unlock question)."""

from typing import Protocol


class RandomNumberPort(Protocol):
    """Source of random integers."""

    def integer(self, low: int, high: int) -> int:
        """Draw an integer.

        Args:
            low: Smallest value.
            high: Largest value (included).

        Returns:
            A value between ``low`` and ``high``.
        """
        ...
