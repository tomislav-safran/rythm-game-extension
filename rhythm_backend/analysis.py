"""Local analysis worker. FFmpeg supplies mono PCM without trimming the timeline."""
import argparse
import json
from pathlib import Path

import librosa
import numpy as np


def analyze(path: Path, max_duration: float) -> dict:
    sample_rate = 22050
    audio = np.fromfile(path, dtype="<f4")
    duration = len(audio) / sample_rate
    if not audio.size or not np.isfinite(audio).all():
        raise ValueError("Audio is empty or invalid")
    if duration > max_duration:
        return {"too_long": True}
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
    # Bands approximate sound families, not isolated instruments. Independent
    # detection can expose a midrange attack concealed by a loud bass transient.
    centers = librosa.mel_frequencies(n_mels=66, fmin=0, fmax=8000)[1:-1]
    boundaries = [0, int(np.searchsorted(centers, 250)), int(np.searchsorted(centers, 2200)), 64]
    band_envelopes = librosa.onset.onset_strength_multi(
        S=log_mel, sr=sample_rate, hop_length=hop, n_fft=1024,
        channels=boundaries, max_size=3,
    )
    # Use frequency-weighted energy as a salience heuristic. Raw spectral power
    # otherwise makes the bass layer win merely because it carries more energy.
    # This affects ranking only; playback audio is never equalized or altered.
    weighted_mel = mel * (10 ** (librosa.A_weighting(centers, min_db=-40) / 10))[:, None]
    band_energy = np.array([np.sqrt(np.mean(weighted_mel[a:b], axis=0)) for a, b in zip(boundaries, boundaries[1:])])
    band_frames = [librosa.onset.onset_detect(onset_envelope=values, sr=sample_rate, hop_length=hop) for values in band_envelopes]
    events = []
    # Preserve the existing full-band times whenever a band detects that same
    # attack. Standalone band attacks keep their own timestamp, without snapping.
    full_times = np.asarray(times)
    for frame in sorted(set(int(frame) for values in band_frames for frame in values)):
        time = float(librosa.frames_to_time(frame, sr=sample_rate, hop_length=hop))
        if full_times.size:
            closest = int(np.argmin(np.abs(full_times - time)))
            if abs(float(full_times[closest]) - time) <= .05:
                time = float(full_times[closest])
        if not 0 <= time < duration:
            continue
        flux = np.max(band_envelopes[:, max(0, frame - 1):frame + 3], axis=1)
        energy = np.max(band_energy[:, max(0, frame - 3):frame + 3], axis=1)
        events.append({"time_seconds": time, "strengths": (flux * energy).tolist(), "energies": energy.tolist()})
    return {"duration_seconds": duration, "onsets": times.tolist(), "strengths": strengths, "beats": beat_times.tolist(), "band_events": events}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--max-duration", type=float, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.path, args.max_duration), allow_nan=False))


if __name__ == "__main__":
    main()
