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
    for key in ("melodic_detail", "rhythm_consistency"):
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
