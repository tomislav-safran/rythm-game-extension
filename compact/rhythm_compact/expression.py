import math

LANE_COOLDOWN = .25

def normalized(values):
    if not values or any(not math.isfinite(value) for value in values):
        return None
    norm = math.sqrt(sum(value * value for value in values))
    return [value / norm for value in values] if norm > 1e-12 else None
