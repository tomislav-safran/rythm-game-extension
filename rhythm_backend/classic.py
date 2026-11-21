"""Standalone deterministic v2 generator; CPU only, no learned weights."""
import math

import numpy as np

from .classic_chart import select_events
from .classic_features import estimate_grid, events_from_audio
from .expression_analysis import describe_notes
from .song_lanes import song_notes
from .classic_tuning import ClassicTuning
from .adaptive_tuning import AdaptiveTuning

VERSION = "classic-v2.0"


def generate(audio: np.ndarray, sample_rate: int = 22050, target_spacing: float = .3, tuning: ClassicTuning | None = None, song_focus: bool = False, song_focus_adaptive: bool = False, adaptive_tuning: AdaptiveTuning | None = None, song_focus_attacks: bool = False) -> dict:
    tuning = tuning or ClassicTuning()
    if not audio.size or not np.isfinite(audio).all():
        raise ValueError("Audio is empty or invalid")
    if not math.isfinite(target_spacing) or not .1 <= target_spacing <= 1:
        raise ValueError("Invalid target spacing")
    duration = len(audio) / sample_rate
    events, novelty = events_from_audio(audio, sample_rate, tuning.melodic_detail, tuning.audibility_threshold)
    grid = estimate_grid(events, novelty, sample_rate)
    descriptors = describe_notes(audio, sample_rate, [event.time for event in events]) if song_focus_adaptive and events else []
    if song_focus_attacks:
        from .attack_ranking import rank_attacks
        from .song_focus import select_events as select_focus
        ranked, ranking = rank_attacks(audio, sample_rate, events)
        selected, patterns = select_focus(ranked, grid, target_spacing)
        patterns.update(ranking)
    elif song_focus_adaptive:
        from .song_focus_adaptive import select_events as select_adaptive
        selected, patterns = select_adaptive(events, grid, target_spacing, descriptors, adaptive_tuning)
    elif song_focus:
        from .song_focus import select_events as select_focus
        selected, patterns = select_focus(events, grid, target_spacing)
    else:
        selected, patterns = select_events(events, grid, target_spacing, tuning.rhythm_consistency,
                                       tuning.intensity_response, tuning.beat_grid_influence)
    selected = [event for event in selected if 0 <= event.time < duration]
    # Fit lane families on this generator's own events, independent of density.
    descriptors = descriptors if song_focus_adaptive else (describe_notes(audio, sample_rate, [event.time for event in events]) if events else [])
    # Bounded grid corrections need descriptors at their corrected timestamps.
    lookup = {event.time: descriptor for event, descriptor in zip(events, descriptors)}
    for event in selected:
        if event.time not in lookup and events:
            original = min(events, key=lambda original: abs(original.time - event.time))
            lookup[event.time] = {**lookup[original.time], "time_seconds": event.time}
    notes = song_notes([event.time for event in selected], list(lookup.values()))
    return {
        "duration_seconds": duration,
        "notes": [note.model_dump() for note in notes],
        "generator_version": "song-focus-attacks-v1.0" if song_focus_attacks else "song-focus-adaptive-v1.0" if song_focus_adaptive else ("song-focus-v1.0" if song_focus else VERSION),
        "diagnostics": {
            "tuning": tuning.model_dump(),
            "detected_events": len(events), "selected_notes": len(notes),
            "bpm": round(60 / grid.period, 3) if grid.period else None,
            "grid_confidence": round(grid.confidence, 4),
            "grid_phase_seconds": round(grid.phase, 6) if grid.period else None,
            **patterns,
        },
    }
