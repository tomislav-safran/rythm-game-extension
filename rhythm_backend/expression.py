"""Experimental sound-family lanes over Mixed accents."""
import math

from .models import Note

SIMILARITY = .86
LANE_COOLDOWN = .25


def normalized(values):
    if not values or any(not math.isfinite(value) for value in values):
        return None
    norm = math.sqrt(sum(value * value for value in values))
    return [value / norm for value in values] if norm > 1e-12 else None


def similarity(left, right):
    if left is None or right is None or len(left) != len(right):
        return -1
    return sum(a * b for a, b in zip(left, right))


def expressive_notes(times: list[float], features: list[dict]) -> list[Note]:
    lookup = {round(item["time_seconds"], 6): item for item in features}
    signatures = [normalized(lookup.get(time, {}).get("signature", [])) for time in times]
    prototypes = [None] * 3
    last_used = [-math.inf] * 3
    notes: list[Note] = []
    previous_lane = None
    for time, signature in zip(times, signatures):
        choices = [lane for lane in range(3) if time - last_used[lane] + 1e-9 >= LANE_COOLDOWN]
        if not choices:
            raise ValueError("Selected notes violate lane availability")
        best = max(choices, key=lambda lane: similarity(signature, prototypes[lane]))
        if similarity(signature, prototypes[best]) >= SIMILARITY:
            lane = best
        else:
            different = [lane for lane in choices if lane != previous_lane] or choices
            empty = [lane for lane in different if prototypes[lane] is None]
            lane = empty[0] if empty else max(different, key=lambda lane: (similarity(signature, prototypes[lane]), -last_used[lane]))
        notes.append(Note(time_seconds=time, lane=lane))
        last_used[lane] = time
        if signature is not None:
            old = prototypes[lane]
            prototypes[lane] = signature if old is None or similarity(old, signature) < SIMILARITY else normalized([.8 * a + .2 * b for a, b in zip(old, signature)])
        previous_lane = lane
    return notes
