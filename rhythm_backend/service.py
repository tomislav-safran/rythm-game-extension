import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import Settings
from .errors import ProcessingError
from .mapping import map_notes
from .models import Beatmap
from .process import run_process
from .retrieval import retrieve_audio


def analyze_local(path: Path, settings: Settings) -> dict:
    with TemporaryDirectory(prefix="rhythm-pcm-") as directory:
        pcm = Path(directory) / "audio.pcm"
        run_process([
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
            "-t", str(settings.max_duration_seconds + 1), "-vn", "-ac", "1",
            "-ar", "22050", "-f", "f32le", str(pcm),
        ], settings.analysis_timeout_seconds, "decoding")
        return analyze_pcm(pcm, settings)


def analyze_pcm(path: Path, settings: Settings) -> dict:
    flags = {"expressive": ["--expressive"], "melody": ["--melody"], "melody_only": ["--melody"], "phrases": ["--expressive"]}.get(settings.selection_mode, [])
    result = run_process([
        sys.executable, "-m", "rhythm_backend.analysis", str(path),
        "--max-duration", str(settings.max_duration_seconds),
    ] + flags, settings.analysis_timeout_seconds, "analysis")
    try:
        data = json.loads(result.stdout)
        if data.get("too_long"):
            raise ProcessingError("video_too_long", "Audio exceeds the duration limit.", 422)
        duration = float(data["duration_seconds"])
        notes = map_notes(
            data["onsets"], duration, settings.min_note_gap_seconds,
            strengths=data["strengths"], beats=data["beats"], mode=settings.selection_mode,
            features=data.get("note_features"),
            melody_events=data.get("melody_events"),
        )
        return {"duration_seconds": duration, "notes": [note.model_dump() for note in notes]}
    except (ValueError, KeyError, TypeError) as exc:
        raise ProcessingError("analysis_failed", "Audio analysis returned invalid data.") from exc


def generate_beatmap(video_id: str, settings: Settings) -> Beatmap:
    with TemporaryDirectory(prefix="rhythm-") as directory:
        audio = retrieve_audio(video_id, Path(directory), settings)
        return Beatmap(video_id=video_id, **analyze_local(audio, settings))
