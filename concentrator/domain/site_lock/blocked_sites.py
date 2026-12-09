"""The sites of the lock list, in the order the user wrote them."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Self

from concentrator.domain.site_lock.host_name import HostName


@dataclass(frozen=True, slots=True)
class BlockedSites:
    """Normalized names, one per non-blank line of the list.

    Attributes:
        hosts: Names in list order; duplicates are kept until ``deduplicated`` (the rules warn about them).
    """

    hosts: tuple[HostName, ...] = ()

    @classmethod
    def from_lines(cls, lines: Iterable[str]) -> Self:
        """Normalize every non-blank line.

        Args:
            lines: Lines of the list as typed.

        Returns:
            The sites, in order.
        """
        return cls(tuple(HostName.from_text(line) for line in lines if line.strip()))

    def __len__(self) -> int:
        """Return the number of names.

        Returns:
            The count.
        """
        return len(self.hosts)

    def __iter__(self) -> Iterator[HostName]:
        """Iterate over the names in order.

        Returns:
            The iterator.
        """
        return iter(self.hosts)

    @property
    def lines(self) -> tuple[str, ...]:
        """The names as stored and shown, one per line."""
        return tuple(host.value for host in self.hosts)

    def deduplicated(self) -> Self:
        """Keep the first occurrence of each name.

        Returns:
            The sites without duplicates.
        """
        return type(self)(tuple(dict.fromkeys(self.hosts)))

    def hosts_to_block(self) -> tuple[str, ...]:
        """Every name written in the hosts file: each site with and without ``www.``.

        Returns:
            Unique names, in list order.
        """
        return tuple(dict.fromkeys(name for host in self.hosts for name in host.variants))
