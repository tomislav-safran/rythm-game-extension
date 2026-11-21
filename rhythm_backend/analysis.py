"""Local analysis worker. FFmpeg supplies mono PCM without trimming the timeline."""
import argparse
import json
from pathlib import Path

import librosa
import numpy as np
from .classic_tuning import ClassicTuning
from .adaptive_tuning import AdaptiveTuning


def analyze(path: Path, max_duration: float, expressive: bool = False, melody: bool = False, classic: bool = False, target_spacing: float = .3, tuning: ClassicTuning | None = None, song_focus: bool = False, song_focus_adaptive: bool = False, adaptive_tuning: AdaptiveTuning | None = None, song_focus_attacks: bool = False) -> dict:
    sample_rate = 22050
    audio = np.fromfile(path, dtype="<f4")
    duration = len(audio) / sample_rate
    if not audio.size or not np.isfinite(audio).all():
        raise ValueError("Audio is empty or invalid")
    if duration > max_duration:
        return {"too_long": True}
    if classic or song_focus or song_focus_adaptive or song_focus_attacks:
        from .classic import generate
        return generate(audio, sample_rate, target_spacing, tuning, song_focus=song_focus, song_focus_adaptive=song_focus_adaptive, adaptive_tuning=adaptive_tuning, song_focus_attacks=song_focus_attacks)
    hop = 256
    # Detect actual attacks. Beat estimates below only inform ranking, never
    # invent notes, move attack times, or impose half-time thinning.
    mel = librosa.feature.melspectrogram(y=audio, sr=sample_rate, hop_length=hop, n_fft=1024, n_mels=64, fmax=8000)
    log_mel = librosa.power_to_db(mel, ref=np.max)
    envelope = librosa.onset.onset_strength(S=log_mel, sr=sample_rate, hop_length=hop, n_fft=1024)
    frames = librosa.onset.onset_detect(onset_envelope=envelope, sr=sample_rate, hop_length=256, backtrack=False)
    times = librosa.frames_to_time(frames, sr=sample_rate, hop_length=hop)
    # Detection marks the rising edge; measure its nearby peak without moving
    # the note later to the peak itself (which would introduce timing drift).
    strengths = []
    # Refine the detected attack toward a nearby energy minimum using a short
    # RMS window. Bound this correction: never backtrack through an intro or
    # a preceding note. All times remain relative to the untrimmed source.
    if frames.size:
        energy = librosa.feature.rms(y=audio, frame_length=256, hop_length=64)[0]
        # Flux detects a change; local RMS helps rank how audible that attack
        # actually is, rather than treating a faint spectral change as a hit.
        strengths = [
            float(np.max(envelope[frame:frame + 3]) * np.max(energy[max(0, frame * 4 - 12):frame * 4 + 5]))
            for frame in frames
        ]
        fine_frames = np.minimum(frames * 4, len(energy) - 1)
        starts = librosa.onset.onset_backtrack(fine_frames, energy)
        refined = librosa.frames_to_time(starts, sr=sample_rate, hop_length=64)
        times = np.maximum(times - 0.045, refined)
        times = np.maximum(times, 0)

    _, beats = librosa.beat.beat_track(onset_envelope=envelope, sr=sample_rate, hop_length=hop, trim=False)
    beat_times = librosa.frames_to_time(beats, sr=sample_rate, hop_length=hop)
    result = {"duration_seconds": duration, "onsets": times.tolist(), "strengths": strengths, "beats": beat_times.tolist()}
    if melody:
        from .melody_analysis import melodic_events
        result["melody_events"] = melodic_events(audio, sample_rate)
    if expressive or melody:
        from .expression_analysis import describe_notes
        feature_times = sorted(set(times.tolist()) | {
            event["time_seconds"] for event in result.get("melody_events", [])
        })
        result["note_features"] = describe_notes(audio, sample_rate, feature_times)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--max-duration", type=float, required=True)
    parser.add_argument("--expressive", action="store_true")
    parser.add_argument("--melody", action="store_true")
    parser.add_argument("--song-focus-attacks", action="store_true")
    parser.add_argument("--song-focus-adaptive", action="store_true")
    parser.add_argument("--song-focus", action="store_true")
    parser.add_argument("--classic", action="store_true")
    parser.add_argument("--target-spacing", type=float, default=.3)
    parser.add_argument("--melodic-detail", type=float, default=1)
    parser.add_argument("--rhythm-consistency", type=float, default=1)
    parser.add_argument("--intensity-response", type=float, default=1)
    parser.add_argument("--beat-grid-influence", type=float, default=1)
    parser.add_argument("--audibility-threshold", type=float, default=0)
    parser.add_argument("--tempo-influence", type=float, default=1)
    parser.add_argument("--tonal-preference", type=float, default=1)
    args = parser.parse_args()
    adaptive_tuning = AdaptiveTuning(tempo_influence=args.tempo_influence, tonal_preference=args.tonal_preference)
    tuning = ClassicTuning(melodic_detail=args.melodic_detail, rhythm_consistency=args.rhythm_consistency,
                           intensity_response=args.intensity_response, beat_grid_influence=args.beat_grid_influence,
                           audibility_threshold=args.audibility_threshold)
    print(json.dumps(analyze(args.path, args.max_duration, args.expressive, args.melody, args.classic, args.target_spacing, tuning, args.song_focus, args.song_focus_adaptive, adaptive_tuning, args.song_focus_attacks), allow_nan=False))


if __name__ == "__main__":
    main()
