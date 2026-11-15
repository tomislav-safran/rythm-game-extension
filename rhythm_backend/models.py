from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from .classic_tuning import ClassicTuning


class BeatmapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    video_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]
    min_note_gap_seconds: Annotated[float | None, Field(ge=0.1, le=1.0, allow_inf_nan=False)] = None
    selection_mode: Literal["mixed", "expressive", "melody", "melody_only", "phrases", "classic", "spacing"] = "mixed"
    classic_tuning: ClassicTuning = Field(default_factory=ClassicTuning)


class Note(BaseModel):
    time_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    lane: Literal[0, 1, 2]


class Beatmap(BaseModel):
    video_id: str
    duration_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    notes: list[Note]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
