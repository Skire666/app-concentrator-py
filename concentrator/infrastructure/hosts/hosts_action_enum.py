"""What the elevated helper is asked to do with the hosts file."""

from concentrator.domain.common.base_int_enum import BaseIntEnum


class HostsActionEnum(BaseIntEnum):
    """Action of a request to the hosts helper (values written in the request file)."""

    UNKNOWN = -1
    UNSET = 0
    LOCK = 1
    UNLOCK = 2
