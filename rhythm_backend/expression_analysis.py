"""Bounded-window audio descriptors; no transcripts or source separation."""
import librosa
import numpy as np


def describe_notes(audio: np.ndarray, rate: int, times: list[float]) -> list[dict]:
    n_fft, hop = 2048, 256
    mel_filter = librosa.filters.mel(sr=rate, n_fft=n_fft, n_mels=24, fmax=8000)
    chroma_filter = librosa.filters.chroma(sr=rate, n_fft=n_fft, tuning=0)
    result = []
    for time in times:
        origin = max(0, int((time - .18) * rate))
        end = min(len(audio), int((time + .22) * rate))
        spectrum = np.abs(librosa.stft(audio[origin:end], n_fft=n_fft, hop_length=hop)) ** 2
        frame_times = origin / rate + librosa.frames_to_time(np.arange(spectrum.shape[1]), sr=rate, hop_length=hop)
        attack = (frame_times >= time + .025) & (frame_times <= time + .15)
        before = (frame_times >= time - .14) & (frame_times < time - .025)
        if not np.any(attack):
            result.append({"time_seconds": time, "signature": []})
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
        result.append({"time_seconds": time, "signature": signature.tolist()})
    return result
