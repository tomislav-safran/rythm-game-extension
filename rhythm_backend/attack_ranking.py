"""Unwhitened attack-energy evidence for an isolated Song focus experiment.

Measure new spectral power in the candidate's active bands against nearby mix
power. Frequency maximum filtering tolerates vibrato; fast and slower comparisons
retain softer attacks. No source separation or new candidate timestamps.
"""
from dataclasses import replace

import librosa
import numpy as np
from scipy.ndimage import maximum_filter1d

from .classic_features import BANDS, FFT, HOP


def rank_attacks(audio, rate, events):
    if not events:
        return [], {"attack_downweighted": 0}
    frequencies = librosa.fft_frequencies(sr=rate, n_fft=FFT)
    edges = np.geomspace(30, min(8000, rate / 2), BANDS + 1)
    masks = [(frequencies >= lo) & (frequencies < hi) for lo, hi in zip(edges, edges[1:])]
    ranked = []
    downweighted = 0
    for event in events:
        # A bounded local transform avoids allocating a whole-song spectrogram.
        origin = max(0, int((event.time - .22) * rate))
        end = min(len(audio), int((event.time + .18) * rate))
        clip = audio[origin:end]
        if len(clip) < FFT:
            clip = np.pad(clip, (0, FFT - len(clip)))
        power = np.abs(librosa.stft(clip, n_fft=FFT, hop_length=HOP, pad_mode="constant")) ** 2
        reference = maximum_filter1d(power, size=3, axis=0)
        fresh = np.zeros_like(power)
        for lag in (2, 6):
            fresh[:, lag:] = np.maximum(fresh[:, lag:], np.maximum(0, power[:, lag:] - reference[:, :-lag]))
        times = origin / rate + np.arange(power.shape[1]) * HOP / rate
        attack = (times >= event.time - .025) & (times <= event.time + .07)
        context = (times >= event.time - .14) & (times <= event.time + .12)
        # Only bands supporting this candidate count as its attack energy.
        bands = np.asarray(event.bands)
        active = bands >= max(float(np.max(bands)) * .35, 1e-8)
        mask = np.zeros(len(frequencies), dtype=bool)
        for include, band_mask in zip(active, masks):
            if include:
                mask |= band_mask
        new = float(np.max(np.sum(fresh[mask][:, attack], axis=0), initial=0))
        nearby = np.sum(power[:, context], axis=0)
        total = float(np.percentile(nearby, 75)) if nearby.size else 0.
        ratio = np.sqrt(new / max(total, 1e-20))
        # A bounded penalty rather than a hard gate or raw-energy leaderboard:
        # strong impacts gain nothing, and softer evidence can still compete.
        weight = .55 + .45 * float(np.clip(ratio / .25, 0, 1))
        ranked.append(replace(event, strength=event.strength * weight))
        downweighted += int(weight < .99)
    return ranked, {"attack_downweighted": downweighted}
