"""Pages of the main window."""

from concentrator.domain.common.base_int_enum import BaseIntEnum


class ShellPageEnum(BaseIntEnum):
    """Menu A (Focus), menu B (Journal), menu C (Settings), the Clock page (ADR-047) and the Lock page (ADR-048).

    The values are never renumbered; the order of the module bar and of the stacked pages comes from
    ``PAGE_ACTIONS`` of the shell presenter.
    """

    UNKNOWN = -1
    UNSET = 0
    FOCUS = 1
    JOURNAL = 2
    SETTINGS = 3
    CLOCK = 4
    LOCK = 5
