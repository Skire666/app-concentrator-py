from datetime import timedelta

from concentrator.application.site_lock.site_lock_defaults import ChallengeBounds, SiteLockDefaults
from concentrator.application.site_lock.unlock_challenges import UnlockChallenges
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.site_lock.free_time import FreeTimeQuota
from concentrator.domain.site_lock.site_usage import SiteUsage, UrlVisits
from tests.fakes.app_config_factory import make_lock_section
from tests.fakes.fake_site_lock import FakeBrowserHistory, SequenceRandom
from tests.fakes.site_lock_stack import SiteLockStack


def test_defaults_convert_the_ini_minutes_and_hours() -> None:
    defaults = SiteLockDefaults.from_section(make_lock_section(free_minutes=20, top_sites_count=5))

    assert defaults.limits.max_sites == 200
    assert defaults.limits.free_time == FreeTimeQuota(allowance_seconds=1200, window_seconds=10_800, minimum_seconds=60)
    assert defaults.challenge == ChallengeBounds(terms=3, min_term=1, max_term=9)
    assert (defaults.history_seconds, defaults.top_sites_count, defaults.relock_retry_seconds) == (86_400, 5, 30)


def test_a_challenge_has_the_configured_number_of_terms() -> None:
    challenges = UnlockChallenges(SequenceRandom(4, 7, 12), ChallengeBounds(terms=3, min_term=1, max_term=9))

    challenge = challenges.draw()

    assert challenge.terms == (4, 7, 9)
    assert challenge.total == 20


def test_top_sites_are_read_on_the_writer_thread_and_ranked() -> None:
    history = FakeBrowserHistory(
        (UrlVisits(url="https://www.youtube.com/", visits=3), UrlVisits(url="https://reddit.com/", visits=1))
    )
    stack = SiteLockStack(history=history)

    assert stack.top_sites.read().is_success
    assert stack.top_sites.view().busy
    assert stack.top_sites.read().is_skipped
    stack.worker.run_all()

    view = stack.top_sites.view()
    assert view.sites == (SiteUsage(host="youtube.com", visits=3), SiteUsage(host="reddit.com", visits=1))
    assert (view.busy, view.read_at) == (False, stack.clock.now_utc())
    assert history.since == [stack.clock.now_utc() - timedelta(hours=24)]
    assert len(stack.top_events) == 2


def test_a_failed_reading_keeps_the_previous_sites() -> None:
    stack = SiteLockStack(history=FakeBrowserHistory((UrlVisits(url="https://a.com/", visits=1),)))
    stack.top_sites.read()
    stack.worker.run_all()
    stack.history.failure = ErrorCodeEnum.LOCK_HISTORY_NOT_FOUND

    stack.top_sites.read()
    stack.worker.run_all()

    view = stack.top_sites.view()
    assert view.sites == (SiteUsage(host="a.com", visits=1),)
    assert view.outcome.error_codes == (ErrorCodeEnum.LOCK_HISTORY_NOT_FOUND,)
    assert not view.busy
