import numpy as np
import pytest
from pydantic import ValidationError

from rhythm_backend.classic import generate
from rhythm_backend.classic_chart import select_events
from rhythm_backend.classic_features import Event, Grid, features, audibility_weights, events_from_audio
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


def test_audibility_transition_is_monotonic_gain_invariant_and_ignores_silence():
    fine = np.concatenate((np.zeros(1000), np.full(1000, .0005), np.full(1000, .015), np.full(6000, 1.)))
    fine[-1] = 100  # One exceptional peak must not set the reference level.
    weights = audibility_weights(fine, 22050, 1)
    assert weights[500] == 0
    assert weights[1500] == 0
    assert 0 < weights[2500] < 1
    assert weights[4000] == 1
    assert np.allclose(weights, audibility_weights(fine * .1, 22050, 1))
    assert np.all(audibility_weights(fine, 22050, 2) <= weights + 1e-10)
    assert np.all(audibility_weights(fine, 22050, 0) == 1)
    assert not audibility_weights(np.zeros(100), 22050, 1).any()


def test_audibility_removes_faint_intro_attacks_preserves_audible_notes_and_timing():
    rate = 22050
    audio = np.zeros(8 * rate, dtype=np.float32)
    rng = np.random.default_rng(12)
    for time in np.arange(.5, 8, .5):
        pulse = rng.uniform(-1, 1, 800) * np.exp(-np.arange(800) / 90)
        level = .002 if time < 3 else .5
        start = round(time * rate)
        audio[start:start + 800] += pulse * level
    baseline, _ = events_from_audio(audio)
    gated, _ = events_from_audio(audio, audibility_threshold=1.5)
    assert any(event.time < 2.5 for event in baseline)
    assert not any(event.time < 2.5 for event in gated)
    assert len([event for event in gated if event.time > 3.4]) >= 8
    for event in gated:
        assert min(abs(event.time - original.time) for original in baseline) < 1e-6
    scaled, _ = events_from_audio(audio * .1, audibility_threshold=1.5)
    assert [event.time for event in scaled] == [event.time for event in gated]
