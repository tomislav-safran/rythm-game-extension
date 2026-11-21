from .adaptive_tuning import AdaptiveTuning
import os
from dataclasses import dataclass, field
from .classic_tuning import ClassicTuning


@dataclass(frozen=True)
class Settings:
    max_duration_seconds: float = 600
    download_timeout_seconds: float = 120
    analysis_timeout_seconds: float = 120
    max_download_bytes: int = 50_000_000
    min_note_gap_seconds: float = 0.3
    selection_mode: str = "mixed"
    adaptive_tuning: AdaptiveTuning = field(default_factory=AdaptiveTuning)
    classic_tuning: ClassicTuning = field(default_factory=ClassicTuning)
    cors_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls):
        values = {}
        for key, cast in (
            ("max_duration_seconds", float), ("download_timeout_seconds", float),
            ("analysis_timeout_seconds", float), ("max_download_bytes", int),
            ("min_note_gap_seconds", float),
        ):
            value = cast(os.getenv(key.upper(), str(getattr(cls, key))))
            if not 0 < value < float("inf"):
                raise ValueError(f"{key.upper()} must be finite and positive")
            values[key] = value
        values["cors_origins"] = tuple(x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip())
        return cls(**values)
