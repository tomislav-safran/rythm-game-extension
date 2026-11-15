import math
import random
from bisect import bisect_left, bisect_right
from statistics import median

from .models import Note
from .expression import expressive_notes


MIN_TAP_INTERVAL = .12
LANE_COOLDOWN = .25
BURST_WINDOW = .75
MAX_BURST_NOTES = 4


def can_add_note(selected: list[float], time: float) -> bool:
    """Conservative MVP limits; keep original timestamps and skip unsafe hits."""
    position = bisect_left(selected, time)
    if position and time - selected[position - 1] + 1e-9 < MIN_TAP_INTERVAL:
        return False
    if position < len(selected) and selected[position] - time + 1e-9 < MIN_TAP_INTERVAL:
        return False
    nearby = selected[bisect_right(selected, time - BURST_WINDOW):bisect_left(selected, time + BURST_WINDOW)]
    nearby.insert(bisect_left(nearby, time), time)
    return all(nearby[index + MAX_BURST_NOTES] - nearby[index] + 1e-9 >= BURST_WINDOW for index in range(len(nearby) - MAX_BURST_NOTES))


def assign_lanes(times: list[float]) -> list[Note]:
    last_used = [-math.inf] * 3
    notes = []
    for time in times:
        choices = [lane for lane in range(3) if time - last_used[lane] + 1e-9 >= LANE_COOLDOWN]
        # The global interval guarantees a lane is free. Do not fall back to
        # an impossible repeat if future selection rules change that invariant.
        if not choices:
            continue
        lane = random.choice(choices)
        last_used[lane] = time
        notes.append(Note(time_seconds=time, lane=lane))
    return notes


def spaced_times(candidates: list[tuple[float, float]], gap: float) -> list[float]:
    """Previous strict-gap selector, retained as a comparison and density reference."""
    if not candidates:
        return []
    cutoff = max(median(s for _, s in candidates) * 0.5, max(s for _, s in candidates) * 0.1)
    selected: list[float] = []
    for time, strength in sorted(candidates, key=lambda item: (-item[1], item[0])):
        if strength < cutoff:
            continue
        if not can_add_note(selected, time):
            continue
        position = bisect_left(selected, time)
        if position and time - selected[position - 1] + 1e-9 < gap:
            continue
        if position < len(selected) and selected[position] - time + 1e-9 < gap:
            continue
        selected.insert(position, time)
    return selected


def credible_beats(beats: list[float], candidates: list[tuple[float, float]]) -> tuple[list[float], float]:
    beats = sorted(set(time for time in beats if math.isfinite(time)))
    if len(beats) < 4:
        return [], 0
    intervals = [b - a for a, b in zip(beats, beats[1:])]
    period = median(intervals)
    if period <= 0 or median(abs(interval - period) for interval in intervals) > period * 0.15:
        return [], 0
    times = [time for time, _ in candidates]
    # Check only the span containing real attacks, excluding long silent tails.
    supported = total = 0
    for beat in beats:
        if not times[0] - 0.1 <= beat <= times[-1] + 0.1:
            continue
        total += 1
        position = bisect_left(times, beat)
        supported += any(abs(times[index] - beat) <= 0.1 for index in (position - 1, position) if 0 <= index < len(times))
    return (beats, period) if total >= 4 and supported / total >= 0.5 else ([], 0)


def beat_bonus(time: float, beats: list[float]) -> float:
    position = bisect_right(beats, time)
    if position == 0 or position == len(beats):
        return 1
    start, end = beats[position - 1], beats[position]
    # Beat/subdivision alignment is a gentle preference, never a rejection.
    subdivisions = [(0, .3), (1, .3), (.5, .18), (.25, .08), (.75, .08), (1 / 3, .08), (2 / 3, .08)]
    return 1 + max(weight * max(0, 1 - abs(time - (start + fraction * (end - start))) / .075) for fraction, weight in subdivisions)


def mixed_passages(candidates: list[tuple[float, float]], target_gap: float, beats: list[float], budget: int | None = None):
    if not candidates:
        return {}, {}, [], 0
    # Use the old selector's COUNT to keep A/B comparisons at similar density.
    # Its timestamps never veto close notes in the musical selector.
    if budget is None:
        budget = len(spaced_times(candidates, target_gap))
    unique = []
    for time, strength in sorted(candidates, key=lambda item: (-item[1], item[0])):
        position = bisect_left(unique, (time,))
        if position and time - unique[position - 1][0] < .035:
            continue
        if position < len(unique) and unique[position][0] - time < .035:
            continue
        unique.insert(position, (time, strength))
    candidates = unique
    beats, period = credible_beats(beats, candidates)
    passage_length = min(6, max(2, period * 8)) if beats else 4
    times = [time for time, _ in candidates]
    groups: dict[int, list[tuple[float, float]]] = {}
    for time, strength in candidates:
        local = [value for _, value in candidates[bisect_left(times, time - 2):bisect_right(times, time + 2)]]
        baseline = median(local)
        peak = max(local)
        if strength < max(baseline * .35, peak * .08):
            continue
        # Local contrast preserves clear quiet-verse accents even when the
        # chorus is much louder. Cap outliers so one hit cannot dominate a phrase.
        score = min(3, strength / baseline) ** .5 + strength / peak
        if beats:
            score *= beat_bonus(time, beats)
        groups.setdefault(int(time / passage_length), []).append((time, score))

    available = sum(len(group) for group in groups.values())
    if not available:
        return {}, {}, beats, period
    budget = min(budget, available)
    exact = {key: budget * len(group) / available for key, group in groups.items()}
    quotas = {key: math.floor(value) for key, value in exact.items()}
    remainder = budget - sum(quotas.values())
    for key in sorted(groups, key=lambda key: (-(exact[key] - quotas[key]), key))[:remainder]:
        quotas[key] += 1
    return groups, quotas, beats, period


def mixed_times(candidates: list[tuple[float, float]], target_gap: float, beats: list[float], budget: int | None = None) -> list[float]:
    groups, quotas, _, _ = mixed_passages(candidates, target_gap, beats, budget)
    selected = []
    counts = {key: 0 for key in groups}
    ranked = [(time, score, key) for key, group in groups.items() for time, score in group]
    for time, _, key in sorted(ranked, key=lambda item: (-item[1], item[0])):
        if counts[key] >= quotas[key] or not can_add_note(selected, time):
            continue
        selected.insert(bisect_left(selected, time), time)
        counts[key] += 1
    return selected


def rhythm_melody_times(rhythm, melodic, target_gap, beats):
    if not melodic:
        return mixed_times(rhythm, target_gap, beats) if rhythm else []
    # Share a density budget, rather than adding two full charts together.
    # A melodic-only passage can supply its own budget if attacks are scarce.
    budget = max(len(spaced_times(source, target_gap)) for source in (rhythm, melodic))

    def comparable(source, preference):
        times = [time for time, _ in source]
        result = []
        for time, strength in source:
            local = [value for _, value in source[bisect_left(times, time - 2):bisect_right(times, time + 2)]]
            # Separate local normalization stops loud drums drowning out the
            # harmonic detector. Reject weak residue before normalization.
            if strength < max(median(local) * .35, max(local) * .08):
                continue
            score = (min(3, strength / median(local)) ** .5 + strength / max(local)) * preference
            result.append((time, score))
        return result

    combined = comparable(rhythm, 1)
    for time, strength in comparable(melodic, 1.5):
        position = bisect_left(combined, (time,))
        nearest = min((index for index in (position - 1, position) if 0 <= index < len(combined)), key=lambda index: abs(combined[index][0] - time), default=None)
        if nearest is not None and abs(combined[nearest][0] - time) < .06:
            # Preserve the existing attack timestamp when both detectors hear it.
            at, old = combined[nearest]
            combined[nearest] = (at, max(old, strength))
        else:
            combined.insert(position, (time, strength))
    return mixed_times(combined, target_gap, beats, budget) if combined else []


def map_notes(
    onsets: list[float], duration: float, min_gap: float,
    strengths: list[float] | None = None,
    beats: list[float] | None = None,
    mode: str = "mixed",
    features: list[dict] | None = None,
    melody_events: list[dict] | None = None,
) -> list[Note]:
    """Select musical attacks at a target density, with a strict-gap A/B option."""
    if mode not in {"mixed", "expressive", "melody", "melody_only", "phrases", "spacing"}:
        raise ValueError("Unknown note selection mode")
    weighted = strengths if strengths is not None else [1.0] * len(onsets)
    candidates = []
    for time, strength in zip(onsets, weighted, strict=True):
        if not math.isfinite(time) or not math.isfinite(strength) or strength <= 0:
            continue
        time = round(time, 6)
        if 0 <= time < duration:
            candidates.append((time, strength))
    melodic = []
    if mode in {"melody", "melody_only"}:
        for event in melody_events or []:
            time, strength = event["time_seconds"], event["strength"]
            if math.isfinite(time) and math.isfinite(strength) and strength > 0:
                time = round(time, 6)
                if 0 <= time < duration:
                    melodic.append((time, strength))
        melodic.sort()
    if not candidates and not melodic:
        return []
    candidates.sort()
    if mode == "phrases":
        from .phrase_mapping import phrase_times
        from .song_lanes import song_notes
        return song_notes(phrase_times(candidates, min_gap, beats or [], features or []), features or [])
    elif mode == "melody_only":
        # Neither drum candidates nor the drum-derived beat grid influence
        # selection or density. No rhythm fallback in quiet/unpitched passages.
        selected = mixed_times(melodic, min_gap, []) if melodic else []
    elif mode == "melody":
        selected = rhythm_melody_times(candidates, melodic, min_gap, beats or [])
    else:
        selected = spaced_times(candidates, min_gap) if mode == "spacing" else mixed_times(candidates, min_gap, beats or [])
    if mode in {"expressive", "melody", "melody_only"} and features:
        return expressive_notes(selected, features)
    return assign_lanes(selected)
