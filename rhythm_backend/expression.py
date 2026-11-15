"""Experimental sound-family lanes and conservative holds over Mixed accents."""
import math

from .models import Note

SIMILARITY = .86
MIN_HOLD = .45
MAX_HOLD = 2
LANE_COOLDOWN = .25
RELEASE_GAP = .12


def normalized(values):
    if not values or any(not math.isfinite(value) for value in values):
        return None
    norm = math.sqrt(sum(value * value for value in values))
    return [value / norm for value in values] if norm > 1e-12 else None


def similarity(left, right):
    if left is None or right is None or len(left) != len(right):
        return -1
    return sum(a * b for a, b in zip(left, right))


def expressive_notes(times: list[float], features: list[dict], duration: float) -> list[Note]:
    lookup = {round(item["time_seconds"], 6): item for item in features}
    signatures = [normalized(lookup.get(time, {}).get("signature", [])) for time in times]
    prototypes = [None] * 3
    last_used = [-math.inf] * 3
    free_at = [-math.inf] * 3
    notes: list[Note] = []
    previous_lane = None
    for index, (time, signature) in enumerate(zip(times, signatures)):
        choices = [lane for lane in range(3) if time + 1e-9 >= free_at[lane]]
        if not choices:
            # Shorten a hold rather than lose an onset or overlap its lane.
            for prior in notes:
                if prior.duration_seconds and prior.time_seconds + prior.duration_seconds + RELEASE_GAP > time and time - prior.time_seconds + 1e-9 >= LANE_COOLDOWN:
                    length = min(prior.duration_seconds, time - RELEASE_GAP - prior.time_seconds)
                    prior.duration_seconds = round(length, 6) if length >= MIN_HOLD else None
                    free_at[prior.lane] = max(last_used[prior.lane] + LANE_COOLDOWN, prior.time_seconds + (prior.duration_seconds or 0) + RELEASE_GAP)
                    if free_at[prior.lane] <= time + 1e-9:
                        choices.append(prior.lane)
                        break
        if not choices:
            raise ValueError("Selected notes violate lane availability")
        best = max(choices, key=lambda lane: similarity(signature, prototypes[lane]))
        if similarity(signature, prototypes[best]) >= SIMILARITY:
            lane = best
        else:
            different = [lane for lane in choices if lane != previous_lane] or choices
            empty = [lane for lane in different if prototypes[lane] is None]
            lane = empty[0] if empty else max(different, key=lambda lane: (similarity(signature, prototypes[lane]), -last_used[lane]))
        requested = lookup.get(time, {}).get("hold_seconds", 0)
        if not math.isfinite(requested) or requested < 0:
            raise ValueError("Invalid hold duration")
        length = min(requested, MAX_HOLD, duration - time)
        for next_time, next_signature in zip(times[index + 1:], signatures[index + 1:]):
            if next_time >= time + length + RELEASE_GAP:
                break
            if similarity(signature, next_signature) >= SIMILARITY:
                length = min(length, next_time - time - RELEASE_GAP)
                break
        if any(note.duration_seconds and note.time_seconds + note.duration_seconds > time for note in notes):
            length = 0
        length = round(length, 6) if length >= MIN_HOLD else None
        if length is not None:
            length = min(length, duration - time)
        notes.append(Note(time_seconds=time, lane=lane, duration_seconds=length))
        last_used[lane] = time
        free_at[lane] = max(time + LANE_COOLDOWN, time + (length or 0) + RELEASE_GAP)
        if signature is not None:
            old = prototypes[lane]
            prototypes[lane] = signature if old is None or similarity(old, signature) < SIMILARITY else normalized([.8 * a + .2 * b for a, b in zip(old, signature)])
        previous_lane = lane
    return notes
