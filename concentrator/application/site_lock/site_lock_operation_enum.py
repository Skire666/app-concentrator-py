"""Changes of the hosts file run by the lock engine."""

from concentrator.domain.common.base_int_enum import BaseIntEnum


class SiteLockOperationEnum(BaseIntEnum):
    """Last operation of the lock engine; its outcome is shown on the Lock page."""

    UNKNOWN = -1
    UNSET = 0
    INSPECT = 1
    LOCK = 2
    UNLOCK = 3
    FREE = 4
    RELOCK = 5
