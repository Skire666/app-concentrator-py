"""State of the site lock, read from the hosts file and the running free time."""

from concentrator.domain.common.base_int_enum import BaseIntEnum


class SiteLockStateEnum(BaseIntEnum):
    """Whether the sites are blocked now.

    ``FREE`` is a free period: the block is out of the hosts file until the period ends.
    """

    UNKNOWN = -1
    UNSET = 0
    UNLOCKED = 1
    LOCKED = 2
    FREE = 3
