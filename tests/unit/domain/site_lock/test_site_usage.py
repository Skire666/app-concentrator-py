from concentrator.domain.site_lock.site_usage import SiteUsage, SiteUsageRanking, UrlVisits


def test_rank_groups_by_site_without_www_and_sorts_by_visits() -> None:
    visits = [
        UrlVisits(url="https://www.youtube.com/watch?v=1", visits=3),
        UrlVisits(url="https://youtube.com/", visits=2),
        UrlVisits(url="http://reddit.com/r/python", visits=5),
        UrlVisits(url="https://github.com/", visits=5),
        UrlVisits(url="https://m.youtube.com/", visits=1),
    ]

    assert SiteUsageRanking.rank(visits, 10) == (
        SiteUsage(host="github.com", visits=5),
        SiteUsage(host="reddit.com", visits=5),
        SiteUsage(host="youtube.com", visits=5),
        SiteUsage(host="m.youtube.com", visits=1),
    )


def test_rank_ignores_other_schemes_and_empty_hosts() -> None:
    visits = [
        UrlVisits(url="chrome://settings/", visits=9),
        UrlVisits(url="file:///C:/notes.txt", visits=9),
        UrlVisits(url="https:///nothing", visits=9),
        UrlVisits(url="HTTPS://Example.COM/a", visits=1),
    ]

    assert SiteUsageRanking.rank(visits, 10) == (SiteUsage(host="example.com", visits=1),)


def test_rank_keeps_the_limit() -> None:
    visits = [UrlVisits(url=f"https://site{index}.com/", visits=index) for index in range(1, 15)]

    ranked = SiteUsageRanking.rank(visits, 10)

    assert len(ranked) == 10
    assert ranked[0] == SiteUsage(host="site14.com", visits=14)
