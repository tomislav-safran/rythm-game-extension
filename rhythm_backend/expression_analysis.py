"""Bounded-window audio descriptors; no transcripts or source separation."""
import librosa
import numpy as np


def describe_notes(audio: np.ndarray, rate: int, times: list[float]) -> list[dict]:
    n_fft, hop = 2048, 256
    mel_filter = librosa.filters.mel(sr=rate, n_fft=n_fft, n_mels=24, fmax=8000)
    chroma_filter = librosa.filters.chroma(sr=rate, n_fft=n_fft, tuning=0)
    frequencies = librosa.fft_frequencies(sr=rate, n_fft=n_fft)
    result = []
    for time in times:
        origin = max(0, int((time - .18) * rate))
        end = min(len(audio), int((time + 2.12) * rate))
        spectrum = np.abs(librosa.stft(audio[origin:end], n_fft=n_fft, hop_length=hop)) ** 2
        frame_times = origin / rate + librosa.frames_to_time(np.arange(spectrum.shape[1]), sr=rate, hop_length=hop)
        attack = (frame_times >= time + .025) & (frame_times <= time + .15)
        before = (frame_times >= time - .14) & (frame_times < time - .025)
        if not np.any(attack):
            result.append({"time_seconds": time, "signature": [], "hold_seconds": 0})
            continue
        background = np.mean(spectrum[:, before], axis=1) if np.any(before) else np.zeros(spectrum.shape[0])
        current = np.mean(spectrum[:, attack], axis=1)
        excess = np.maximum(0, current - background)
        if np.sum(excess) < np.sum(current) * .05:
            excess = current
        chroma = chroma_filter @ excess
        shape = np.sqrt(mel_filter @ excess)
        chroma /= max(float(np.linalg.norm(chroma)), 1e-12)
        shape /= max(float(np.linalg.norm(shape)), 1e-12)
        pitched = float(np.max(chroma) / max(np.sum(chroma), 1e-12)) >= .22
        signature = np.concatenate((.8 * chroma if pitched else np.zeros(12), .6 * shape if pitched else shape))
        hold = 0
        valid = (frequencies >= 80) & (frequencies <= 2000)
        peak = int(np.argmax(np.where(valid, excess, 0)))
        radius = max(1, int(np.ceil(peak * .06)))
        low, high = max(0, peak - radius), min(len(frequencies), peak + radius + 1)
        track = np.sum(spectrum[low:high], axis=0)
        initial = float(np.median(track[attack]))
        prior = float(np.mean(track[before])) if np.any(before) else 0
        concentrated = float(np.sum(excess[low:high]) / max(np.sum(excess), 1e-12))
        if pitched and concentrated >= .28 and initial > max(prior * 1.35, 1e-10):
            failed_at = None
            last_good = time + .12
            for frame in np.flatnonzero(frame_times >= time + .12):
                at = float(frame_times[frame])
                if at > time + 2:
                    break
                dominant = low + int(np.argmax(spectrum[low:high, frame]))
                stable = abs(dominant - peak) <= max(1, peak * .045)
                if track[frame] >= initial * .3 and stable:
                    failed_at = None
                    last_good = at
                else:
                    if failed_at is None:
                        failed_at = at
                    if at - failed_at >= .05:
                        last_good = failed_at
                        break
            hold = max(0, min(2, len(audio) / rate - time, last_good - time - .025))
            if hold < .45:
                hold = 0
        result.append({"time_seconds": time, "signature": signature.tolist(), "hold_seconds": hold})
    return result
