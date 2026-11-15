"""Experimental harmonic-change candidates, computed in bounded audio windows."""
import librosa
import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d


def melodic_events(audio: np.ndarray, rate: int) -> list[dict]:
    # Context keeps median filtering and peak picking away from chunk boundaries.
    # Thirty-second cores bound HPSS memory even for the maximum song length.
    hop, n_fft = 256, 2048
    core, context = 30 * rate, rate
    events = []
    frequencies = librosa.fft_frequencies(sr=rate, n_fft=n_fft)
    band = (frequencies >= 180) & (frequencies <= 5000)
    for start in range(0, len(audio), core):
        origin, end = max(0, start - context), min(len(audio), start + core + context)
        clip = audio[origin:end]
        if np.max(np.abs(clip), initial=0) < 1e-7:
            continue
        spectrum = np.abs(librosa.stft(clip, n_fft=n_fft, hop_length=hop))
        harmonic, _ = librosa.decompose.hpss(spectrum, kernel_size=(13, 31), margin=(2, 1))
        harmonic = harmonic[band]
        # Require audible harmonic energy, rather than amplifying separation residue.
        power = np.sum(harmonic ** 2, axis=0)
        total = np.sum(spectrum[band] ** 2, axis=0)
        # Log spectra amplify broad, quiet separation residue. Keep prominent
        # partials and compare normalized spectral shapes instead of loudness.
        prominent = np.where(harmonic >= np.max(harmonic, axis=0) * .12, harmonic, 0)
        shape = np.sqrt(prominent)
        shape /= np.maximum(np.linalg.norm(shape, axis=0), 1e-12)
        # A frequency max filter tolerates small pitch fluctuations, reducing
        # vibrato events without quantizing the performance to semitones.
        reference = maximum_filter1d(shape, size=3, axis=0)
        envelope = np.zeros(shape.shape[1])
        envelope[3:] = np.linalg.norm(np.maximum(0, shape[:, 3:] - reference[:, :-3]), axis=0)
        concentrated = np.sum(np.sort(harmonic ** 2, axis=0)[-24:], axis=0) / np.maximum(power, 1e-12)
        audible_frames = (power >= max(float(np.max(power)) * .015, 1e-8)) & (power >= total * .08) & (concentrated >= .55)
        envelope *= audible_frames
        envelope = uniform_filter1d(envelope, size=3)
        frames = librosa.onset.onset_detect(
            onset_envelope=envelope, sr=rate, hop_length=hop,
            delta=.09, wait=max(1, round(.10 * rate / hop)),
        )
        for frame in frames:
            # New partials must persist beyond a short transient. A drum over
            # an already sounding guitar can change the harmonic mask briefly;
            # its disappearing residue should not count as another guitar note.
            before = reference[:, max(0, frame - 3)]
            novel = np.maximum(0, shape[:, frame] - before)
            future = np.mean(reference[:, frame + 4:frame + 9], axis=1) if frame + 9 <= shape.shape[1] else before
            retained = np.minimum(novel, np.maximum(0, future - before))
            if np.sum(retained) < np.sum(novel) * .5 or np.sum(novel) <= 1e-8:
                continue
            # The STFT is centered, and the shape envelope adds no analysis
            # shift. Allow a small correction for its three-frame comparison.
            at = origin / rate + frame * hop / rate - .012
            first, last = max(0, frame - 4), min(len(power), frame + 4)
            audible = float(np.max(power[first:last], initial=0))
            mix = float(np.max(total[first:last], initial=0))
            if audible < max(float(np.max(power)) * .015, 1e-8) or audible < mix * .08:
                continue
            if not start / rate <= at < min(start + core, len(audio)) / rate:
                continue
            strength = float(np.max(envelope[frame:frame + 3])) * float(np.sqrt(audible))
            if strength > 0:
                events.append({"time_seconds": round(at, 6), "strength": strength})
    return events
