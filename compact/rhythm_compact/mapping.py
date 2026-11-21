from bisect import bisect_left

MIN_TAP_INTERVAL = .12


def can_add_note(selected: list[float], time: float) -> bool:
    """Keep original timestamps and a minimum interval, with no burst cap."""
    position = bisect_left(selected, time)
    if position and time - selected[position - 1] + 1e-9 < MIN_TAP_INTERVAL:
        return False
    if position < len(selected) and selected[position] - time + 1e-9 < MIN_TAP_INTERVAL:
        return False
    return True
