import argparse
import json
from dataclasses import replace
from pathlib import Path

from .config import Settings
from .service import analyze_local


def main():
    parser = argparse.ArgumentParser(description="Generate notes from local audio without YouTube retrieval")
    parser.add_argument("audio", type=Path)
    parser.add_argument("--mode", choices=("mixed", "expressive", "melody", "melody_only", "phrases", "classic", "song_focus", "song_focus_audible", "song_focus_attacks", "song_focus_adaptive", "spacing"), default="mixed")
    parser.add_argument("--spacing", type=float, help="Target spacing in seconds (0.1–1.0)")
    args = parser.parse_args()
    if args.spacing is not None and not .1 <= args.spacing <= 1:
        parser.error("--spacing must be between 0.1 and 1.0 seconds")
    settings = replace(Settings.from_env(), selection_mode=args.mode)
    if args.spacing is not None:
        settings = replace(settings, min_note_gap_seconds=args.spacing)
    print(json.dumps(analyze_local(args.audio.resolve(), settings), indent=2))


if __name__ == "__main__":
    main()
