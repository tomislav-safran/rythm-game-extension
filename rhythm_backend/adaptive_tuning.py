"""Controls for the adaptive experiment only; defaults preserve its first release."""
from pydantic import BaseModel, ConfigDict, Field


class AdaptiveTuning(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    tempo_influence: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
    tonal_preference: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
