"""The question asked before unlocking: the sum of a few small numbers."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UnlockChallenge:
    """Numbers to add (``SiteLockRules.validate_answer`` checks the answer).

    Attributes:
        terms: The numbers, in the order shown.
    """

    terms: tuple[int, ...]

    @property
    def total(self) -> int:
        """The expected answer."""
        return sum(self.terms)
