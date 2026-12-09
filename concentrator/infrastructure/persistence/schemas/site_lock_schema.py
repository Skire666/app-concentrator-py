"""DTO of the ``[site_lock]`` section and of its free time periods."""

from pydantic import BaseModel

from concentrator.infrastructure.persistence.schemas.schema_types import PERSISTENCE_MODEL_CONFIG, UtcTimestamp


class FreePeriodSchema(BaseModel):
    """``{ started_at = '...', ended_at = '...' }``: one period of free time, written inline."""

    model_config = PERSISTENCE_MODEL_CONFIG

    started_at: UtcTimestamp
    ended_at: UtcTimestamp


class SiteLockSchema(BaseModel):
    """``[site_lock]``: field order is the order written in the file."""

    model_config = PERSISTENCE_MODEL_CONFIG

    id: str
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    sites: tuple[str, ...] = ()
    free_periods: tuple[FreePeriodSchema, ...] = ()
