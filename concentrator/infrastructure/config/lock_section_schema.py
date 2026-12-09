"""Pydantic DTO of the ``[lock]`` section of ``concentrator.ini`` (ADR-048)."""

from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

_STRICT: Final = ConfigDict(strict=True, extra="forbid", frozen=True)
_SECONDS_PER_MINUTE: Final = 60
_FREE_ABOVE_WINDOW: Final = "free_minutes must not exceed free_window_minutes"
_MIN_FREE_ABOVE_ALLOWANCE: Final = "min_free_seconds must not exceed free_minutes"
_CHALLENGE_TERMS_REVERSED: Final = "challenge_min_term must not exceed challenge_max_term"


class LockSectionSchema(BaseModel):
    """``[lock]``."""

    model_config = _STRICT

    max_sites: Annotated[int, Field(ge=1, le=1_000)]
    free_minutes: Annotated[int, Field(ge=1, le=1_440)]
    free_window_minutes: Annotated[int, Field(ge=1, le=10_080)]
    min_free_seconds: Annotated[int, Field(ge=1, le=3_600)]
    relock_retry_seconds: Annotated[int, Field(ge=5, le=3_600)]
    helper_timeout_ms: Annotated[int, Field(ge=1_000, le=300_000)]
    challenge_terms: Annotated[int, Field(ge=2, le=9)]
    challenge_min_term: Annotated[int, Field(ge=0, le=99)]
    challenge_max_term: Annotated[int, Field(ge=1, le=99)]
    history_hours: Annotated[int, Field(ge=1, le=720)]
    top_sites_count: Annotated[int, Field(ge=1, le=50)]

    @model_validator(mode="after")
    def _check_free_time(self) -> Self:
        if self.free_minutes > self.free_window_minutes:
            raise ValueError(_FREE_ABOVE_WINDOW)
        if self.min_free_seconds > self.free_minutes * _SECONDS_PER_MINUTE:
            raise ValueError(_MIN_FREE_ABOVE_ALLOWANCE)
        if self.challenge_min_term > self.challenge_max_term:
            raise ValueError(_CHALLENGE_TERMS_REVERSED)
        return self
