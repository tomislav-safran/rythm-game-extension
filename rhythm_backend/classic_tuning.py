"""Validated experimental controls with explicit baseline defaults."""
from pydantic import BaseModel, ConfigDict, Field


class ClassicTuning(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    melodic_detail: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
    rhythm_consistency: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
    intensity_response: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
    beat_grid_influence: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
    audibility_threshold: float = Field(default=0, ge=0, le=2, allow_inf_nan=False)
