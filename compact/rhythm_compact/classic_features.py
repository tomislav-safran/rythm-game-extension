"""CPU-only multiband novelty and confidence-gated tempo/phase estimation.

Research and provenance: docs/deterministic-generator-research.md.
Inspired by Cascade's multiband whitening/MAD pipeline and SuperFlux's
frequency maximum filter. This implementation uses centered frame timestamps,
bounded FFT windows and separate fast/slow changes rather than a timing offset
copied from an FFT with different frame semantics.
"""
import math
from dataclasses import dataclass

import librosa
import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter, uniform_filter1d
from scipy.signal import correlate, find_peaks

HOP = 256
FFT = 2048
BANDS = 8
MIN_NEW_ENERGY = .005


@dataclass(frozen=True)
class Event:
    time: float
    strength: float
    bands: tuple[float, ...]
    intensity: float


@dataclass(frozen=True)
class Grid:
    period: float = 0
    phase: float = 0
    confidence: float = 0


def audibility_weights(fine: np.ndarray, rate: int, threshold: float) -> np.ndarray:
    """Gate against typical active RMS, with a 6 dB transition above cutoff.

    The reference ignores silence and isolated peaks. This measures relative
    signal level, not listener volume or perceptual instrument separation.
    """
    if not math.isfinite(threshold) or not 0 <= threshold <= 2:
        raise ValueError("Audibility threshold must be between 0 and 2")
    if threshold == 0:
        return np.ones_like(fine)
    loudness = np.sqrt(np.maximum(0, uniform_filter1d(fine ** 2, size=max(1, round(.5 * rate / 64)))))
    active = loudness[loudness > max(float(np.max(loudness, initial=0)) * .001, 1e-8)]
    if not active.size:
        return np.zeros_like(fine)
    reference = float(np.percentile(active, 75))
    cutoff = reference * 10 ** ((-60 + 20 * threshold) / 20)
    # A short neighborhood preserves attack timing instead of delaying the
    # attack until its rising RMS crosses the threshold.
    local = maximum_filter1d(fine, size=max(1, round(.05 * rate / 64)) | 1)
    fraction = np.clip((local - cutoff) / max(cutoff, 1e-12), 0, 1)
    return fraction ** 2 * (3 - 2 * fraction)


def features(audio: np.ndarray, rate: int, melodic_detail: float = 1, audibility_threshold: float = 0):
    if not np.isfinite(melodic_detail) or not 0 <= melodic_detail <= 2:
        raise ValueError("Melodic detail must be between 0 and 2")
    frames = len(audio) // HOP + 1
    flux = np.zeros((BANDS, frames), dtype=np.float32)
    energy = np.zeros_like(flux)
    amplitude = max(float(np.max(np.abs(audio), initial=0)), 1e-8)
    frequencies = librosa.fft_frequencies(sr=rate, n_fft=FFT)
    edges = np.geomspace(30, min(8000, rate / 2), BANDS + 1)
    bins = [(frequencies >= lo) & (frequencies < hi) for lo, hi in zip(edges, edges[1:])]
    core, context = round(30 * rate / HOP), round(2 * rate / HOP)
    for first in range(0, frames, core):
        origin, end = max(0, first - context), min(frames, first + core + context)
        clip = audio[origin * HOP:min(len(audio), end * HOP)]
        if len(clip) < FFT:
            clip = np.pad(clip, (0, FFT - len(clip)))
        spectrum = np.abs(librosa.stft(clip / amplitude, n_fft=FFT, hop_length=HOP, pad_mode="constant"))
        frame_peak = np.max(spectrum, axis=0)
        logged = np.log1p(10 * spectrum)
        reference = maximum_filter1d(logged, size=3, axis=0)
        power = spectrum ** 2
        power_reference = maximum_filter1d(power, size=3, axis=0)
        new_power = np.zeros_like(power)
        new_power[:, 0] = power[:, 0]
        new_power[:, 2:] = np.maximum(0, power[:, 2:] - power_reference[:, :-2])
        slower_power = np.zeros_like(power)
        slower_power[:, 6:] = np.maximum(0, power[:, 6:] - power_reference[:, :-6])
        change = np.zeros_like(logged)
        change[:, 0] = logged[:, 0]
        change[:, 2:] = np.maximum(0, logged[:, 2:] - reference[:, :-2])
        slow = np.zeros_like(logged)
        slow[:, 6:] = np.maximum(0, logged[:, 6:] - reference[:, :-6]) / 2
        change = np.maximum(change, slow)
        for band, mask in enumerate(bins):
            if not np.any(mask):
                continue
            band_energy = np.mean(logged[mask], axis=0)
            changes = change[mask]
            count = min(3, len(changes))
            partials = np.partition(changes, len(changes) - count, axis=0)[-count:]
            # Concentrated new partials deserve evidence even when a broad
            # region's mean barely moves (a quiet picked note after a drum).
            partial_weight = .5 * melodic_detail
            band_flux = (1 - partial_weight) * np.mean(changes, axis=0) + partial_weight * np.mean(partials, axis=0)
            scale = maximum_filter1d(band_energy, size=2 * round(1.5 * rate / HOP) + 1)
            band_flux /= np.maximum(scale, max(float(np.max(band_energy)) * .025, 1e-5))
            # Whitening must not promote remote FFT leakage into a competing
            # instrument. Require an audible partial in this frequency region.
            band_flux *= np.max(spectrum[mask], axis=0) >= frame_peak * .02
            # Logarithms expose quiet attacks but also tiny amplitude changes
            # in a sustained partial. Require genuinely new energy within the
            # same band; assess bands separately so bass cannot mask melody.
            fresh = np.maximum(np.sum(new_power[mask], axis=0), np.sum(slower_power[mask], axis=0))
            band_flux *= fresh >= np.maximum(np.sum(power[mask], axis=0), 1e-10) * MIN_NEW_ENERGY
            begin = first - origin
            count = min(core, frames - first, len(band_flux) - begin)
            flux[band, first:first + count] = band_flux[begin:begin + count]
            energy[band, first:first + count] = band_energy[begin:begin + count]
    # Percentile scaling per band keeps a bass transient from automatically
    # eclipsing a new upper partial. Do not normalize numerical residue.
    for band in range(BANDS):
        positive = flux[band][flux[band] > 1e-5]
        if positive.size:
            flux[band] = np.minimum(3, flux[band] / max(float(np.percentile(positive, 90)), .015))
    fine = librosa.feature.rms(y=audio, frame_length=256, hop_length=64, pad_mode="constant")[0]
    if audibility_threshold != 0:
        weights = audibility_weights(fine, rate, audibility_threshold)
        positions = np.minimum(np.arange(frames) * (HOP // 64), len(weights) - 1)
        flux *= weights[positions]
    loudness = np.sqrt(np.maximum(0, uniform_filter1d(fine ** 2, size=max(1, round(.5 * rate / 64)))))
    active = loudness[loudness > max(float(np.max(loudness)) * .001, 1e-8)]
    lo, hi = np.percentile(active, [10, 90]) if active.size else (0., 0.)
    if hi - lo > max(hi * .05, 1e-8):
        intensity = np.clip((loudness - lo) / (hi - lo), 0, 1)
    else:
        intensity = np.full(len(loudness), .5)
    return flux, energy, fine, intensity


def events_from_audio(audio: np.ndarray, rate: int = 22050, melodic_detail: float = 1, audibility_threshold: float = 0):
    if not audio.size or float(np.max(np.abs(audio))) < 1e-7:
        return [], np.zeros(len(audio) // HOP + 1)
    flux, energy, fine, intensity = features(audio, rate, melodic_detail, audibility_threshold)
    # Include single-band changes as well as broad attacks. Averaging all
    # frequency regions would lose the quiet melodic event we want to expose.
    novelty = np.mean(np.sort(flux, axis=0)[-2:], axis=0)
    signals = np.vstack((flux, novelty))
    window = max(5, round(.4 * rate / HOP) | 1)
    center = median_filter(signals, size=(1, window), mode="nearest")
    deviation = median_filter(np.abs(signals - center), size=(1, window), mode="nearest")
    thresholds = np.maximum(.16, center + 1.5 * deviation)
    peak_frames = set()
    for signal, threshold in zip(signals, thresholds):
        if signal[0] >= threshold[0] and (len(signal) == 1 or signal[0] > signal[1]):
            peak_frames.add(0)
        peaks, _ = find_peaks(signal, height=threshold, distance=max(1, round(.07 * rate / HOP)), prominence=.06)
        peak_frames.update(int(frame) for frame in peaks)
    derivative = np.maximum(0, np.diff(fine, prepend=fine[0]))
    audible_floor = max(float(np.max(fine)) * .001, 1e-7)
    candidates = []
    for frame in sorted(peak_frames):
        if frame >= len(novelty):
            continue
        # Refine only a genuine energy attack; legato pitch changes retain
        # their spectral timestamp instead of jumping to a nearby waveform wiggle.
        time = frame * HOP / rate
        first = max(1, round((time - .055) * rate / 64))
        last = min(len(fine), round((time + .045) * rate / 64) + 1)
        if first >= last:
            continue
        rise = first + int(np.argmax(derivative[first:last]))
        peak = float(np.max(fine[first:last]))
        if peak < audible_floor:
            continue
        if derivative[rise] > peak * .08:
            time = rise * 64 / rate
        at = min(len(fine) - 1, max(0, round(time * rate / 64)))
        before = fine[max(0, at - 20):max(1, at - 4)]
        after = fine[at:min(len(fine), at + 14)]
        if before.size and after.size and np.max(after) < np.median(before) * .65:
            continue  # A release is not another attack.
        if not 0 <= time < len(audio) / rate:
            continue
        bands = np.max(flux[:, max(0, frame - 1):frame + 2], axis=1)
        strength = float(np.max(bands)) + .15 * float(np.mean(bands))
        event = Event(round(time, 6), strength, tuple(float(value) for value in bands), float(intensity[at]))
        # Fuse coincident multiband detections, preserving the stronger attack.
        candidates.append(event)
    merged = []
    for event in sorted(candidates, key=lambda event: (event.time, -event.strength)):
        if merged and event.time - merged[-1].time < .045:
            if event.strength > merged[-1].strength:
                merged[-1] = event
        else:
            merged.append(event)
    return merged, novelty


def estimate_grid(events: list[Event], novelty: np.ndarray, rate: int = 22050) -> Grid:
    if len(events) < 6 or len(novelty) < 64:
        return Grid()
    signal = uniform_filter1d(novelty.astype(float), size=3)
    signal -= np.mean(signal)
    ac = correlate(signal, signal, mode="full", method="fft")[len(signal) - 1:]
    ac /= np.arange(len(signal), 0, -1)
    first = max(2, math.floor(60 / 210 * rate / HOP))
    last = min(len(ac) // 2 - 1, math.ceil(rate / HOP))
    if last <= first or ac[0] <= 1e-12:
        return Grid()
    lags = np.arange(first, last + 1)
    bpm = 60 * rate / (lags * HOP)
    prior = np.exp(-.5 * np.log2(bpm / 130) ** 2)
    lag = int(lags[np.argmax(ac[lags] * prior)])
    # Long-lag refinement resolves fractional BPM; a rounded beat lag drifts
    # badly over long tracks even if the first few beats look correct.
    fractional = float(lag)
    for multiple in (8, 4, 2, 1):
        lo, hi = max(1, lag * multiple - multiple), min(len(ac) // 2, lag * multiple + multiple + 1)
        if hi <= lo:
            continue
        best = lo + int(np.argmax(ac[lo:hi]))
        if ac[best] < ac[lag] * .3:
            continue
        a, b, c = ac[best - 1:best + 2]
        denominator = a - 2 * b + c
        fraction = float(np.clip(.5 * (a - c) / denominator, -.5, .5)) if abs(denominator) > 1e-12 else 0
        fractional = (best + fraction) / multiple
        break
    period = fractional * HOP / rate
    times = np.array([event.time for event in events])
    weights = np.array([min(3., event.strength) for event in events])
    phases = np.mod(times, period)
    histogram, _ = np.histogram(phases, bins=256, range=(0, period), weights=weights)
    smooth = uniform_filter1d(histogram, size=5, mode="wrap")
    phase = (int(np.argmax(smooth)) + .5) * period / 256
    for _ in range(3):
        positions = np.rint((times - phase) / period)
        residual = times - (phase + positions * period)
        mask = np.abs(residual) <= min(.06, period * .12)
        if np.count_nonzero(mask) < 6 or np.ptp(positions[mask]) < 4:
            break
        design = np.column_stack((positions[mask], np.ones(np.count_nonzero(mask))))
        root = np.sqrt(weights[mask])
        fitted, offset = np.linalg.lstsq(design * root[:, None], times[mask] * root, rcond=None)[0]
        if not .98 * period <= fitted <= 1.02 * period:
            break
        period, phase = float(fitted), float(offset % fitted)
    residual = np.abs((times - phase + period / 2) % period - period / 2)
    supported = residual <= min(.045, period * .1)
    support = float(np.sum(weights[supported]) / max(np.sum(weights), 1e-12))
    periodicity = float(np.clip(ac[lag] / ac[0], 0, 1))
    confidence = math.sqrt(support * periodicity)
    # Never manufacture a confident 120 BPM fallback for unmetered/noisy audio.
    return Grid(period, phase, confidence)
