"""Experimental bounded tempo adaptation and tonal candidate reweighting.

Uses only existing detected events. Chroma concentration is tonal evidence,
not proof of a foreground voice. Baseline Song focus is deliberately untouched.
"""
from .adaptive_tuning import AdaptiveTuning
from dataclasses import replace
import math

import numpy as np

from .song_focus import select_events as baseline_select


def select_events(events, grid, spacing, descriptors, tuning=None):
    tuning = tuning or AdaptiveTuning()
    if not math.isfinite(spacing) or not .1 <= spacing <= 1:
        raise ValueError("Invalid target spacing")
    # Confidence gates tempo use. Limit influence to +/-20% so half/double
    # tempo errors cannot double the chart density. The slider remains primary.
    factor = float(np.clip(grid.period / .5, .8, 1.2)) if grid.confidence >= .65 and grid.period > 0 else 1.
    factor = 1 + (factor - 1) * tuning.tempo_influence
    effective = float(np.clip(spacing * factor, .1, 1.))
    lookup = {round(d['time_seconds'], 6): d.get('signature', []) for d in descriptors}
    weighted = []
    boosted = 0
    for event in events:
        signature = np.asarray(lookup.get(round(event.time, 6), []), dtype=float)
        tonal = 0.
        if signature.size == 36 and np.isfinite(signature).all():
            chroma = np.maximum(0, signature[:12])
            total = float(np.sum(chroma))
            if total > 1e-9:
                concentration = float(np.max(chroma)) / total
                tonal = float(np.clip((concentration - .22) / .23, 0, 1))
        # At most 18%: compete for existing slots, never append a melodic chart.
        # Weak residue cannot pass the baseline absolute gate through boosting.
        boost = .18 * tuning.tonal_preference * tonal if event.strength >= .65 else 0.
        weighted.append(replace(event, strength=event.strength * (1 + boost)))
        boosted += int(boost > 0)
    selected, diagnostics = baseline_select(weighted, grid, effective)
    originals = {event.time: event for event in events}
    return [originals[event.time] for event in selected], {
        **diagnostics, 'effective_spacing': effective, 'tonal_candidates_boosted': boosted,
    }
