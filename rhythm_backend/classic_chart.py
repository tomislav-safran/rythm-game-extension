"""Evidence-supported rhythm patterns, activity-based density, and motif reuse.

Independent of the legacy onset/ranking/beam-search pipeline. Pattern reuse is
inspired by Dancing Monkeys; see docs/deterministic-generator-research.md.
"""
import math
from dataclasses import replace

import numpy as np

from .classic_features import Event, Grid
from .mapping import can_add_note


def snap(event: Event, grid: Grid) -> Event:
    if grid.period <= 0 or grid.confidence < .65:
        return event
    step = grid.period / 4
    target = grid.phase + round((event.time - grid.phase) / step) * step
    return replace(event, time=round(target, 6)) if target >= 0 and abs(target - event.time) <= .012 else event


def safe_subset(events, previous):
    chosen = []
    # Resolve collisions by evidence; do not always let the earlier, weaker
    # event steal a lane/time slot. This is only a physical safety constraint.
    for event in sorted(events, key=lambda event: (-event.strength, event.time)):
        times = sorted(previous[-4:] + [item.time for item in chosen])
        if can_add_note(times, event.time):
            chosen.append(event)
    return sorted(chosen, key=lambda event: event.time)


def select_events(events: list[Event], grid: Grid, spacing: float, rhythm_consistency: float = 1,
                  intensity_response: float = 1, beat_grid_influence: float = 1):
    for value in (intensity_response, beat_grid_influence):
        if not math.isfinite(value) or not 0 <= value <= 2:
            raise ValueError("Intensity response and beat-grid influence must be between 0 and 2")
    if not math.isfinite(rhythm_consistency) or not 0 <= rhythm_consistency <= 2:
        raise ValueError("Rhythm consistency must be between 0 and 2")
    if not math.isfinite(spacing) or not .1 <= spacing <= 1:
        raise ValueError("Target spacing must be between 0.1 and 1 seconds")
    if not events:
        return [], {"patterns": 0, "reused_patterns": 0}
    # Pattern hypotheses tolerate weaker support than timestamp correction:
    # an ill-fitting template loses to observed rhythms, and creates no taps.
    metered = grid.period > 0 and grid.confidence >= .3 and beat_grid_influence > 0
    width, origin = (grid.period * 4, grid.phase) if metered else (2., 0.)
    groups = {}
    for original in events:
        event = snap(original, grid) if beat_grid_influence > 0 else original
        block = math.floor((event.time - origin) / width)
        groups.setdefault(block, []).append(event)
    prototypes, selected = [], []
    reused = 0
    for block, group in sorted(groups.items()):
        group.sort(key=lambda event: event.time)
        beginning = origin + block * width
        peak = max(event.strength for event in group)
        eligible = [event for event in group if event.strength >= max(.25, peak * .18)]
        if not eligible:
            continue
        intensity = float(np.median([event.intensity for event in eligible]))
        # A target, not an inter-note veto. Quiet passages can be sparse and
        # climaxes can contain complete faster patterns within physical limits.
        # Scale contrast around the midpoint; zero uses the same target
        # density for quiet and loud passages. One is exactly the baseline.
        density = (.65 + .65 * intensity) + (intensity_response - 1) * .65 * (intensity - .5)
        target = max(1., width / spacing * density)
        capacity = max(1, math.ceil(target * 1.25))
        previous = [event.time for event in selected[-4:]]
        slots = {}
        off_grid = []
        profile = np.zeros(16)
        for event in eligible:
            position = (event.time - beginning) / width * 16
            slot = int(round(position))
            near = 0 <= slot < 16 and abs(position - slot) * width / 16 <= min(.06, width / 32)
            if metered and near:
                if slot not in slots or event.strength > slots[slot].strength:
                    slots[slot] = event
                profile[slot] = max(profile[slot], event.strength / peak)
            else:
                off_grid.append(event)
        color = np.mean([event.bands for event in eligible], axis=0)
        color /= max(float(np.linalg.norm(color)), 1e-12)
        fingerprint = np.concatenate((profile / max(float(np.linalg.norm(profile)), 1e-12), color))
        fingerprint /= max(float(np.linalg.norm(fingerprint)), 1e-12)
        matched = None
        if metered and slots and rhythm_consistency > 0:
            support = set(slots)
            for index, (signature, old_support, chosen_slots, old_target) in enumerate(prototypes):
                union = support | old_support
                overlap = len(support & old_support) / max(1, len(union))
                if np.dot(signature, fingerprint) >= .94 and overlap >= .75 and .75 <= target / old_target <= 1.33:
                    matched = index
                    break
        # Actual observed rhythms are candidates too; templates never impose
        # an even beat on a syncopated or unmetered musical phrase.
        proposals = []
        for percentile in (0, 25, 50, 70, 85):
            cutoff = float(np.percentile([event.strength for event in eligible], percentile))
            proposals.append((safe_subset([event for event in eligible if event.strength >= cutoff], previous), False, 0))
        # Metric skeletons and subdivisions compete as whole patterns. A
        # pattern only contains detected events, never fabricated grid taps.
        if metered:
            for stride in (8, 4, 2, 1):
                for phase in range(stride):
                    expected = set(range(phase, 16, stride))
                    subset = [slots[slot] for slot in sorted(expected & set(slots))]
                    safe = safe_subset(subset, previous)
                    if len(safe) == len(subset):
                        proposals.append((safe, False, len(expected - set(slots))))
            if matched is not None:
                remembered = prototypes[matched][2]
                subset = [slots[slot] for slot in sorted(remembered & set(slots))]
                proposals.append((safe_subset(subset, previous), True, 0))
        scored = []
        seen = set()
        for proposal, remembered, holes in proposals:
            times = tuple(event.time for event in proposal)
            if not proposal or len(proposal) > capacity or (times, remembered) in seen:
                continue
            seen.add((times, remembered))
            evidence = sum(event.strength / peak - .28 for event in proposal)
            density_cost = 1.2 * max(0, len(proposal) - target)
            recurrence = .18 * len(proposal) * rhythm_consistency if remembered else 0
            # Favor supported subdivision events, never invent grid notes or
            # widen the 12 ms timestamp correction at higher settings.
            grid_reward = .18 * (beat_grid_influence - 1) * sum(event in slots.values() for event in proposal) if metered else 0
            score = evidence - density_cost - .15 * holes + recurrence + grid_reward
            scored.append((score, remembered, proposal))
        if not scored:
            # An oversized dense passage still needs a playable result.
            ranked = sorted(eligible, key=lambda event: (-event.strength, event.time))[:capacity]
            choice, remembered = safe_subset(ranked, previous), False
        else:
            _, remembered, choice = max(scored, key=lambda item: (item[0], item[1], -len(item[2]), tuple(-event.time for event in item[2])))
        selected.extend(choice)
        reused += int(remembered)
        if metered and slots and matched is None and rhythm_consistency > 0:
            chosen = {slot for slot, event in slots.items() if event in choice}
            if chosen:
                prototypes.append((fingerprint, set(slots), chosen, target))
    return selected, {"patterns": len(prototypes), "reused_patterns": reused}
