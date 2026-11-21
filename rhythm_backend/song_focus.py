"""Conservative, phrase-aware selection over observed multiband events.

Band similarity is continuity evidence, not instrument identification. Empty
paths are legal: neither the beat grid nor target density can create a note.
"""
import math

import numpy as np

from .mapping import can_add_note


def select_events(events, grid, spacing):
    if not math.isfinite(spacing) or not .1 <= spacing <= 1:
        raise ValueError("Invalid target spacing")
    if not events:
        return [], {"focus_windows": 0}
    events = sorted(events, key=lambda event: event.time)
    width = max(2., min(4., grid.period * 4)) if grid.confidence >= .5 else 3.
    groups = {}
    for event in events:
        groups.setdefault(math.floor(event.time / width), []).append(event)
    selected = []
    foreground = None
    last_block = None
    for block, group in sorted(groups.items()):
        if last_block is not None and block > last_block + 1:
            foreground = None
        last_block = block
        peak = max(event.strength for event in group)
        intensity = float(np.median([event.intensity for event in group]))
        # Strong absolute evidence must survive even in a window of residue.
        floor = max(.65, peak * (.52 - .12 * intensity))
        capacity = max(1, math.ceil(width / spacing * (.45 + .55 * intensity)))
        # Bounded beam search preserves competing whole sequences. State:
        # score, chosen events, recent sound signature. Never fill a quota.
        states = [(0., [], foreground)]
        for event in group:
            if event.strength < floor:
                continue
            vector = np.array(event.bands, dtype=float)
            vector /= max(float(np.linalg.norm(vector)), 1e-12)
            evidence = event.strength / max(peak, 1e-12)
            options = list(states)
            for score, path, signature in states:
                recent = [item.time for item in (selected[-4:] + path)[-4:]]
                if len(path) >= capacity or not can_add_note(recent, event.time):
                    continue
                similarity = float(np.dot(signature, vector)) if signature is not None else 1.
                interval = event.time - recent[-1] if recent else math.inf
                # Silence relaxes continuity, allowing another musical voice.
                continuity = .22 * (similarity - .55) * max(0., 1 - interval / 1.5)
                crowding = .28 * max(0., 1 - interval / spacing)
                utility = evidence - (.64 - .12 * intensity) + continuity - crowding
                if utility <= 0:
                    continue
                updated = vector if signature is None or interval > 1.5 else .65 * signature + .35 * vector
                updated = updated / max(float(np.linalg.norm(updated)), 1e-12)
                options.append((score + utility, path + [event], updated))
            states = sorted(options, key=lambda state: (-state[0], len(state[1]), tuple(e.time for e in state[1])))[:24]
        _, choice, foreground = states[0]
        selected.extend(choice)
    return selected, {"focus_windows": len(groups)}
