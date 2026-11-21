"""Deterministic sound families fitted once across a song's candidate events."""
import math

import numpy as np

from .expression import LANE_COOLDOWN, normalized
from .models import Note


def sound_families(features: list[dict]) -> tuple[dict, np.ndarray]:
    lookup = {}
    for feature in features:
        signature = normalized(feature.get("signature", []))
        if signature is not None and len(signature) == 36:
            lookup[round(feature["time_seconds"], 6)] = signature
    if not lookup:
        return {}, np.empty((0, 36))
    # Sort and deduplicate so feature order and repeated identical attacks do
    # not change initialization or drown out a rarer recurring sound family.
    points = np.unique(np.round(np.array(list(lookup.values())), 6), axis=0)
    centers = [points[0]]
    for _ in range(2):
        distance = 1 - np.max(points @ np.array(centers).T, axis=1)
        index = int(np.argmax(distance))
        if distance[index] < 1e-5:
            break
        centers.append(points[index])
    centers = np.array(centers)
    for _ in range(24):
        labels = np.argmax(points @ centers.T, axis=1)
        updated = np.array([
            np.mean(points[labels == group], axis=0) if np.any(labels == group) else center
            for group, center in enumerate(centers)
        ])
        updated /= np.maximum(np.linalg.norm(updated, axis=1, keepdims=True), 1e-12)
        if np.allclose(updated, centers, atol=1e-5):
            break
        centers = updated
    # Order families by spectral brightness: lower/darker left, brighter right.
    # Chroma describes pitch class, not absolute register; this is not a MIDI
    # low/middle/high split or an instrument classifier.
    brightness = [float(np.dot(center[12:] ** 2, np.arange(24)) / max(np.sum(center[12:] ** 2), 1e-12)) for center in centers]
    order = sorted(range(len(centers)), key=lambda index: (brightness[index], tuple(centers[index])))
    return lookup, centers[order]


def song_notes(times: list[float], features: list[dict]) -> list[Note]:
    lookup, centers = sound_families(features)
    last_used = [-math.inf] * 3
    notes = []
    for time in times:
        choices = [lane for lane in range(3) if time - last_used[lane] + 1e-9 >= LANE_COOLDOWN]
        if not choices:
            raise ValueError("Selected notes violate lane availability")
        signature = lookup.get(round(time, 6))
        if signature is not None and len(centers):
            scores = np.array(signature) @ centers.T
            preferred = int(np.argmax(scores))
            lane = max(choices, key=lambda candidate: (float(scores[candidate]) if candidate < len(scores) else -2, -abs(candidate - preferred), -candidate))
        else:
            # Missing descriptors have no musical family. Use a stable center
            # preference with an oldest-used fallback rather than randomness.
            lane = min(choices, key=lambda candidate: (last_used[candidate], abs(candidate - 1), candidate))
        notes.append(Note(time_seconds=time, lane=lane))
        last_used[lane] = time
    return notes
