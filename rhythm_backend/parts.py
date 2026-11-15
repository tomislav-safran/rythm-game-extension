"""Frequency-stream ranking, with continuity across passages and no song rules."""
import math
from statistics import median, pstdev


def coherent_groups(events: list[dict], passage_length: float, diagnostics: list[dict] | None = None) -> dict[int, list[tuple[float, float]]]:
    grouped = {}
    for event in events:
        time = float(event["time_seconds"])
        strengths = event["strengths"]
        energies = event["energies"]
        if len(strengths) != 3 or len(energies) != 3:
            raise ValueError("Expected three frequency bands")
        if not math.isfinite(time) or time < 0 or any(not math.isfinite(value) or value < 0 for value in [*strengths, *energies]):
            raise ValueError("Invalid frequency-band event")
        grouped.setdefault(int(time / passage_length), []).append(event)

    profiles = {}
    passage_energies = {}
    streams = {}
    for key, group in sorted(grouped.items()):
        energies = [sum(event["energies"][band] for event in group) / len(group) for band in range(3)]
        strongest_energy = max(energies)
        passage_energies[key] = energies
        qualities = []
        for band in range(3):
            values = [event["strengths"][band] for event in group if event["strengths"][band] > 0]
            if not values or strongest_energy <= 0 or energies[band] < strongest_energy * .02:
                streams[key, band] = []
                qualities.append(-2)
                continue
            peak = max(values)
            baseline = median(values)
            cutoff = max(peak * .15, baseline * .45)
            # Merge nearby band detections before judging rhythm regularity.
            chosen = []
            for event in sorted(group, key=lambda event: (-event["strengths"][band], event["time_seconds"])):
                time, strength = event["time_seconds"], event["strengths"][band]
                if strength >= cutoff and all(abs(time - other[0]) >= .06 for other in chosen):
                    chosen.append((time, strength))
            chosen.sort()
            streams[key, band] = chosen
            if len(chosen) < 2:
                qualities.append(-1)
                continue
            intervals = [b[0] - a[0] for a, b in zip(chosen, chosen[1:])]
            strengths = [strength for _, strength in chosen]
            mean_strength = sum(strengths) / len(strengths)
            contrast = min(1, pstdev(strengths) / max(mean_strength, 1e-12))
            presence = math.sqrt(energies[band] / max(strongest_energy, 1e-12))
            density = len(chosen) / passage_length
            quality = 1 + .45 * contrast + .3 * presence - .15 * max(0, density - 4)
            # A mechanically repeating layer can remain the pulse, but a more
            # articulated audible stream gets a chance to be the playable part.
            if len(chosen) >= 5 and pstdev(intervals) / max(sum(intervals) / len(intervals), 1e-12) < .15:
                quality -= .35
            qualities.append(quality)
        profiles[key] = qualities

    # Three-state dynamic programming: switch only when a passage's evidence
    # outweighs the continuity preference. Silent gaps reset that preference.
    keys = sorted(profiles)
    if not keys:
        return {}
    scores, paths = {}, {}
    for index, key in enumerate(keys):
        for band in range(3):
            if index == 0:
                scores[key, band] = profiles[key][band]
                paths[key, band] = []
            else:
                previous = keys[index - 1]
                cost = .22 if key == previous + 1 else 0
                best = max(range(3), key=lambda other: scores[previous, other] - (cost if other != band else 0))
                scores[key, band] = profiles[key][band] + scores[previous, best] - (cost if best != band else 0)
                paths[key, band] = paths[previous, best] + [best]
    last = max(range(3), key=lambda band: scores[keys[-1], band])
    selected_bands = paths[keys[-1], last] + [last]
    result = {}
    for key, band in zip(keys, selected_bands):
        primary = streams[key, band]
        if diagnostics is not None:
            diagnostics.append({"passage": key, "band": band, "quality": profiles[key][band], "attacks": len(primary), "qualities": profiles[key], "energies": passage_energies[key]})
        if not primary or profiles[key][band] < 0:
            continue  # Caller falls back to mixed attacks for sparse passages.
        peak = max(strength for _, strength in primary)
        baseline = median(strength for _, strength in primary)
        ranked = [(time, 1 + min(3, strength / baseline) ** .5 + strength / peak) for time, strength in primary]
        # Preserve unusually strong contrasting accents from other streams,
        # with a lower rank than the chosen part's normal attacks.
        for other in range(3):
            if other == band or not streams[key, other]:
                continue
            other_values = [strength for _, strength in streams[key, other]]
            other_median = median(other_values)
            for time, strength in streams[key, other]:
                if strength >= other_median * 1.8 and all(abs(time - existing) >= .06 for existing, _ in ranked):
                    ranked.append((time, .7 * (1 + min(3, strength / other_median) ** .5)))
        result[key] = ranked
    return result
