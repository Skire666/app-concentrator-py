"""Most visited sites: web visits grouped by site (the host without ``www.``)."""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from concentrator.domain.site_lock.host_name import HostName

_WEB_ADDRESS: Final = re.compile(r"^https?://", re.IGNORECASE)


@dataclass(frozen=True, slots=True, kw_only=True)
class UrlVisits:
    """Visits of one address, as the browser history counts them.

    Attributes:
        url: Visited address.
        visits: Number of visits.
    """

    url: str
    visits: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SiteUsage:
    """Visits of one site.

    Attributes:
        host: Site name without ``www.``.
        visits: Number of visits of its pages.
    """

    host: str
    visits: int


class SiteUsageRanking:
    """Groups the visits of web pages by site."""

    @staticmethod
    def rank(visits: Iterable[UrlVisits], limit: int) -> tuple[SiteUsage, ...]:
        """Return the most visited sites.

        Only ``http`` and ``https`` addresses count; ``www.youtube.com`` and ``youtube.com`` are one site.

        Args:
            visits: Visits per address.
            limit: Number of sites returned at most.

        Returns:
            The sites, most visited first, then by name.
        """
        counts: Counter[str] = Counter()
        for entry in visits:
            if not _WEB_ADDRESS.match(entry.url):
                continue
            host = HostName.from_text(entry.url).bare
            if host:
                counts[host] += entry.visits
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return tuple(SiteUsage(host=host, visits=count) for host, count in ranked[:limit])
