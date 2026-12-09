"""Draws the numbers of the unlock question."""

from concentrator.application.ports.random_number_port import RandomNumberPort
from concentrator.application.site_lock.site_lock_defaults import ChallengeBounds
from concentrator.domain.site_lock.unlock_challenge import UnlockChallenge


class UnlockChallenges:
    """A new question each time the dialog opens and after each wrong answer."""

    def __init__(self, random: RandomNumberPort, bounds: ChallengeBounds) -> None:
        """Create the source.

        Args:
            random: Random integers.
            bounds: Number of terms and their range (``[lock]``).
        """
        self._random = random
        self._bounds = bounds

    def draw(self) -> UnlockChallenge:
        """Draw a question.

        Returns:
            The numbers to add.
        """
        bounds = self._bounds
        return UnlockChallenge(
            tuple(self._random.integer(bounds.min_term, bounds.max_term) for _ in range(bounds.terms))
        )
