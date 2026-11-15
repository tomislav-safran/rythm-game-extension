import numpy as np
import pytest
from pydantic import ValidationError

from rhythm_backend.classic import generate
from rhythm_backend.classic_chart import select_events
from rhythm_backend.classic_features import Event, Grid, features
from rhythm_backend.classic_tuning import ClassicTuning
from rhythm_backend.mapping import can_add_note
from rhythm_backend.models import BeatmapRequest


def test_tuning_validation():
    for key in ClassicTuning.model_fields:
        for value in (-.1, 2.1, float("nan"), float("inf")):
            with pytest.raises(ValidationError):
                BeatmapRequest(video_id="dQw4w9WgXcQ", classic_tuning={key: value})
    with pytest.raises(ValidationError):
        ClassicTuning(unknown=1)


def test_tuning_preserves_defaults_and_changes_feature_balance():
    rate = 22050
    time = np.arange(rate * 3) / rate
    audio = (np.sin(2 * np.pi * 440 * time) * (.3 + .2 * np.sin(2 * np.pi * 3 * time))).astype(np.float32)
    audio[rate:rate + 1000] += np.random.default_rng(2).normal(0, .2, 1000)
    assert generate(audio) == generate(audio, tuning=ClassicTuning())
    low = features(audio, rate, 0)[0]
    high = features(audio, rate, 2)[0]
    assert not np.allclose(low, high)
    for detail in (0, 2):
        result = generate(audio, tuning=ClassicTuning(melodic_detail=detail, rhythm_consistency=2))
        previous = []
        for note in result["notes"]:
            assert can_add_note(previous, note["time_seconds"])
            previous.append(note["time_seconds"])


def test_zero_consistency_disables_reuse_without_inventing_notes():
    events = [Event(time, 1, (1,) * 8, .5) for time in np.arange(0, 8, .5)]
    baseline, stats = select_events(events, Grid(.5, 0, 1), .5)
    assert stats["reused_patterns"] > 0
    chosen, stats = select_events(events, Grid(.5, 0, 1), .5, 0)
    assert stats["reused_patterns"] == 0
    assert {item.time for item in chosen} <= {item.time for item in events}
    assert baseline == select_events(events, Grid(.5, 0, 1), .5, 1)[0]


def test_intensity_response_controls_quiet_loud_density_contrast():
    events = [Event(float(time), 1, (1,) * 8, float(time >= 2)) for time in np.arange(0, 4, .25)]
    def counts(response):
        selected, _ = select_events(events, Grid(.5, 0, 1), .3, rhythm_consistency=0, intensity_response=response)
        return sum(item.time < 2 for item in selected), sum(item.time >= 2 for item in selected)
    quiet, loud = counts(0)
    assert quiet == loud
    quiet, loud = counts(2)
    assert loud > quiet


def test_grid_zero_keeps_original_timing_and_high_values_keep_safety():
    events = [Event(float(time + .008), 1, (1,) * 8, .5) for time in np.arange(0, 4, .25)]
    ungridded, stats = select_events(events, Grid(.5, 0, 1), .3, beat_grid_influence=0)
    assert stats["patterns"] == 0
    assert {item.time for item in ungridded} <= {item.time for item in events}
    gridded, _ = select_events(events, Grid(.5, 0, 1), .3, beat_grid_influence=2)
    assert gridded and ungridded != gridded
    previous = []
    for item in gridded:
        assert min(abs(item.time - original.time) for original in events) <= .012
        assert can_add_note(previous, item.time)
        previous.append(item.time)
    # A weak tempo estimate never changes selection or timing at any positive setting.
    assert select_events(events, Grid(.5, 0, .1), .3, beat_grid_influence=2) == select_events(events, Grid(.5, 0, .1), .3)
