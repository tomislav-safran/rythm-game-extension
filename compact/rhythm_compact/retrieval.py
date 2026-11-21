import json
import sys
from pathlib import Path

from .config import Settings
from .errors import ProcessingError
from .process import run_process


def retrieve_audio(video_id: str, directory: Path, settings: Settings) -> Path:
    # IDs are validated at the API boundary; never accept caller-provided URLs/options.
    if len(video_id) != 11 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for c in video_id):
        raise ValueError("Invalid YouTube video ID")
    output = directory / "source.%(ext)s"
    result = run_process([
        sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist",
        "--no-progress", "--no-warnings", "--retries", "1", "--socket-timeout", "20",
        "--match-filter", f"!is_live & duration <= {settings.max_duration_seconds}",
        "--max-filesize", str(settings.max_download_bytes), "-f", "bestaudio/best",
        "--print", "after_move:%()j", "-o", str(output),
        f"https://www.youtube.com/watch?v={video_id}",
    ], settings.download_timeout_seconds, "retrieval")
    files = [p for p in directory.glob("source.*") if p.is_file() and p.suffix not in {".part", ".ytdl"}]
    if len(files) != 1:
        raise ProcessingError("video_unavailable", "Video is unavailable, live, or exceeds processing limits.", 422)
    if files[0].stat().st_size > settings.max_download_bytes:
        raise ProcessingError("audio_too_large", "Audio exceeds the download size limit.", 422)
    # Metadata is advisory; decoded duration is checked independently as well.
    try:
        metadata = json.loads(result.stdout.strip().splitlines()[-1])
        duration = metadata.get("duration")
        if duration is not None and float(duration) > settings.max_duration_seconds:
            raise ProcessingError("video_too_long", "Video exceeds the duration limit.", 422)
    except (ValueError, IndexError, TypeError):
        raise ProcessingError("retrieval_failed", "Audio metadata was invalid.")
    return files[0]
