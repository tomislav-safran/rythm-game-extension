"""Optional offline benchmark; --examples downloads public librosa examples.

Run in the test container with the repository's tools directory mounted at
/app/tools. No downloaded music is written to the repository or committed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault("LIBROSA_DATA_DIR", "/tmp/librosa-data")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import librosa
import numpy as np

from rhythm_backend.classic import generate


def synthetic(seconds, rate=22050):
    audio = np.zeros(round(seconds * rate), dtype=np.float32)
    rng = np.random.default_rng(10)
    for index, start in enumerate(np.arange(.437, seconds - .8, .5)):
        n = np.arange(round(.035 * rate))
        hit = .45 * rng.uniform(-1, 1, len(n)) * np.exp(-n / 120)
        at = round(start * rate)
        audio[at:at + len(hit)] += hit
        if index % 2 == 0:
            t = np.arange(round(.65 * rate)) / rate
            pitch = [440, 554, 659, 494][(index // 2) % 4]
            envelope = np.minimum(t / .08, 1) * np.minimum((.65 - t) / .08, 1)
            tone = .12 * envelope * (np.sin(2 * np.pi * pitch * t) + .3 * np.sin(4 * np.pi * pitch * t))
            at = round((start + .12) * rate)
            audio[at:at + len(t)] += tone
    return audio


def measure(name, audio, output):
    started = time.perf_counter()
    result = generate(audio)
    elapsed = time.perf_counter() - started
    notes = result["notes"]
    used = np.bincount([note["lane"] for note in notes], minlength=3).tolist()
    payload = json.dumps(notes, sort_keys=True, separators=(",", ":")).encode()
    row = {
        "name": name, "duration_seconds": round(len(audio) / 22050, 3),
        "processing_seconds": round(elapsed, 3), "lanes": used,
        "notes_sha256": hashlib.sha256(payload).hexdigest(), **result["diagnostics"],
    }
    print(json.dumps(row), flush=True)
    output.append(row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--examples", action="store_true")
    parser.add_argument("--worker", action="store_true", help="Also measure FFmpeg plus a fresh analysis subprocess")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = []
    if args.seconds:
        audio = synthetic(args.seconds)
        measure(f"synthetic-{args.seconds}s", audio, rows)
        if args.worker:
            import soundfile as sf
            from tempfile import TemporaryDirectory
            from rhythm_backend.config import Settings
            from rhythm_backend.service import analyze_local

            with TemporaryDirectory(prefix="classic-benchmark-") as directory:
                wav = Path(directory) / "audio.wav"
                sf.write(wav, audio, 22050, subtype="FLOAT")
                started = time.perf_counter()
                result = analyze_local(wav, Settings(selection_mode="classic"))
                elapsed = time.perf_counter() - started
            digest = hashlib.sha256(json.dumps(result["notes"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if digest != rows[0]["notes_sha256"]:
                raise RuntimeError("Fresh worker differs from direct generator")
            row = {"name": f"worker-{args.seconds}s", "duration_seconds": args.seconds,
                   "processing_seconds": round(elapsed, 3), "selected_notes": len(result["notes"]),
                   "notes_sha256": digest, "matches_direct_generator": True}
            rows.append(row)
            print(json.dumps(row), flush=True)
    if args.examples:
        for key in ("trumpet", "choice", "brahms", "fishin", "sweetwaltz"):
            try:
                audio, _ = librosa.load(librosa.ex(key), sr=22050, duration=45)
                measure(key, audio, rows)
            except Exception as exc:
                row = {"name": key, "error": str(exc)}
                rows.append(row)
                print(json.dumps(row), flush=True)
    try:
        import resource
        memory_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:
        memory_kib = None
    report = {"generator": "classic-v2.0", "rows": rows, "process_peak_rss_kib": memory_kib}
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"process_peak_rss_kib": memory_kib}), flush=True)


if __name__ == "__main__":
    main()
