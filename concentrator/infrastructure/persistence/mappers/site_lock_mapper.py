"""``SiteLockSchema`` <-> ``SiteLock``."""

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.site_lock.blocked_sites import BlockedSites
from concentrator.domain.site_lock.free_period import FreePeriod
from concentrator.domain.site_lock.free_time import FreeTimeLedger
from concentrator.domain.site_lock.host_name import HostName
from concentrator.domain.site_lock.site_lock import SiteLock, SiteLockId
from concentrator.domain.site_lock.site_lock_rules import SiteLockLimits, SiteLockRules
from concentrator.infrastructure.persistence.schemas.site_lock_schema import FreePeriodSchema, SiteLockSchema


class SiteLockMapper:
    """Converts the ``[site_lock]`` section."""

    @staticmethod
    def to_domain(schema: SiteLockSchema, field_prefix: str, limits: SiteLockLimits) -> DataResult[SiteLock]:
        """Build and validate the lock; the sites are kept as written (the rules report invalid names).

        Args:
            schema: Validated DTO.
            field_prefix: Dotted path of the section in the file (``site_lock``).
            limits: Bounds from ``concentrator.ini``.

        Returns:
            The lock, or the rule failures with fields such as ``site_lock.sites.2``.
        """
        site_lock = SiteLock(
            id=SiteLockId(schema.id),
            created_at=schema.created_at,
            updated_at=schema.updated_at,
            sites=BlockedSites(tuple(HostName(site) for site in schema.sites)),
            free_time=FreeTimeLedger(
                tuple(FreePeriod(started_at=item.started_at, ended_at=item.ended_at) for item in schema.free_periods)
            ),
        )
        validation = SiteLockRules.validate(site_lock, limits).prefixed(field_prefix)
        if validation.is_failure:
            return DataResult.fail(validation)
        return DataResult.ok(site_lock, validation)

    @staticmethod
    def to_schema(site_lock: SiteLock) -> SiteLockSchema:
        """Build the DTO written to the file.

        Args:
            site_lock: Validated lock.

        Returns:
            The DTO.
        """
        return SiteLockSchema(
            id=site_lock.id,
            created_at=site_lock.created_at,
            updated_at=site_lock.updated_at,
            sites=site_lock.sites.lines,
            free_periods=tuple(
                FreePeriodSchema(started_at=period.started_at, ended_at=period.ended_at)
                for period in site_lock.free_time
            ),
        )
