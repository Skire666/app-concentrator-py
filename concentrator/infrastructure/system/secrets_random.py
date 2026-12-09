"""Random integers from the ``secrets`` module."""

import secrets
from typing import override

from concentrator.application.ports.random_number_port import RandomNumberPort


class SecretsRandomNumbers(RandomNumberPort):
    """Draws with ``secrets.randbelow``."""

    @override
    def integer(self, low: int, high: int) -> int:
        return low + secrets.randbelow(high - low + 1)
