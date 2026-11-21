from .adaptive_tuning import AdaptiveTuning
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from .classic_tuning import ClassicTuning


class BeatmapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    video_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]
    min_note_gap_seconds: Annotated[float | None, Field(ge=0.1, le=1.0, allow_inf_nan=False)] = None
    selection_mode: Literal["mixed", "expressive", "melody", "melody_only", "phrases", "classic", "song_focus", "song_focus_audible", "song_focus_attacks", "song_focus_adaptive", "spacing"] = "mixed"
    adaptive_tuning: AdaptiveTuning = Field(default_factory=AdaptiveTuning)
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
