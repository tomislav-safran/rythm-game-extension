"""Fixed audibility pipeline; calculations preserved from the approved detector."""
import argparse
import json
from pathlib import Path
import numpy as np
from .classic_features import events_from_audio, estimate_grid
from .expression_analysis import describe_notes
from .song_focus import select_events
from .song_lanes import song_notes


def generate(audio, sample_rate=22050, target_spacing=.1):
    if not audio.size or not np.isfinite(audio).all():
        raise ValueError("Audio is empty or invalid")
    duration = len(audio) / sample_rate
    events, novelty = events_from_audio(audio, sample_rate, 1, 1)
    grid = estimate_grid(events, novelty, sample_rate)
    selected, _ = select_events(events, grid, target_spacing)
    selected = [event for event in selected if 0 <= event.time < duration]
    descriptors = describe_notes(audio, sample_rate, [event.time for event in events]) if events else []
    notes = song_notes([event.time for event in selected], descriptors)
    return {"duration_seconds": duration, "notes": [note.model_dump() for note in notes]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--max-duration", type=float, required=True)
    parser.add_argument("--target-spacing", type=float, default=.1)
    args = parser.parse_args()
    audio = np.fromfile(args.path, dtype="<f4")
    result = {"too_long": True} if len(audio) / 22050 > args.max_duration else generate(audio, target_spacing=args.target_spacing)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
