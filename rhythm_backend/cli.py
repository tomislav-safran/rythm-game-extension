import argparse
import json
from pathlib import Path

from .config import Settings
from .service import analyze_local


def main():
    parser = argparse.ArgumentParser(description="Generate notes from local audio without YouTube retrieval")
    parser.add_argument("audio", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze_local(args.audio.resolve(), Settings.from_env()), indent=2))
