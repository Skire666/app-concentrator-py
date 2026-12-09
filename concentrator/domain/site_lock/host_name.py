"""Name of a web site as the hosts file knows it."""

import re
from dataclasses import dataclass
from typing import Final, Self

WWW_PREFIX: Final = "www."
PORT_SEPARATOR: Final = ":"
USER_INFO_SEPARATOR: Final = "@"
LABEL_SEPARATOR: Final = "."
_SCHEME: Final = re.compile(r"^[a-z][a-z0-9+.-]*://")
_PATH_START: Final = re.compile(r"[/?#\\]")


def _without_port(text: str) -> str:
    """Remove a ``:port`` suffix; an IPv6 literal (several colons) is left as typed.

    Args:
        text: Host, possibly followed by a port.

    Returns:
        The host alone.
    """
    if text.count(PORT_SEPARATOR) != 1:
        return text
    return text.partition(PORT_SEPARATOR)[0]


@dataclass(frozen=True, slots=True, order=True)
class HostName:
    """Lower-case host name without scheme, user, path, port or final dot.

    ``SiteLockRules.validate_host`` checks it: what the user typed is kept as normalized, even if invalid,
    so that the error can name it.

    Attributes:
        value: The normalized name, for example ``www.youtube.com``.
    """

    value: str

    @classmethod
    def from_text(cls, text: str) -> Self:
        """Normalize what the user typed or a visited address.

        ``https://User@WWW.YouTube.com:443/watch?v=1`` becomes ``www.youtube.com``.

        Args:
            text: A host name or a web address.

        Returns:
            The normalized name (possibly empty or invalid).
        """
        candidate = _SCHEME.sub("", text.strip().lower())
        candidate = _PATH_START.split(candidate, maxsplit=1)[0]
        candidate = candidate.rpartition(USER_INFO_SEPARATOR)[2]
        return cls(_without_port(candidate).rstrip(LABEL_SEPARATOR))

    @property
    def bare(self) -> str:
        """The name without its leading ``www.`` (the site, as the top sites group it)."""
        return self.value.removeprefix(WWW_PREFIX)

    @property
    def variants(self) -> tuple[str, ...]:
        """The name and its counterpart with or without ``www.``, both blocked (ADR-048)."""
        bare = self.bare
        if bare != self.value:
            return self.value, bare
        return self.value, WWW_PREFIX + self.value
