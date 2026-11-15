from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class BeatmapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    video_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]
    min_note_gap_seconds: Annotated[float | None, Field(ge=0.1, le=1.0, allow_inf_nan=False)] = None
    selection_mode: Literal["mixed", "expressive", "spacing"] = "mixed"


class Note(BaseModel):
    time_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    lane: Literal[0, 1, 2]
    duration_seconds: Annotated[float | None, Field(gt=0, le=2, allow_inf_nan=False)] = None


class Beatmap(BaseModel):
    video_id: str
    duration_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    notes: list[Note]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
