from pathlib import Path

import numpy as np
import pytest

from rhythm_backend.classic import generate
from rhythm_backend.classic_chart import select_events, snap
from rhythm_backend.classic_features import Event, Grid, estimate_grid, events_from_audio
from rhythm_backend.mapping import can_add_note

RATE = 22050


def clicks(bpm, seconds=30, offset=.437):
    audio = np.zeros(round(seconds * RATE), dtype=np.float32)
    times = np.arange(offset, seconds - .2, 60 / bpm)
    rng = np.random.default_rng(12)
    for time in times:
        pulse = .6 * rng.uniform(-1, 1, 800) * np.exp(-np.arange(800) / 90)
        start = round(time * RATE)
        audio[start:start + len(pulse)] += pulse
    return audio, times


@pytest.mark.parametrize("bpm", [92., 128.4, 174.])
def test_fractional_tempo_phase_and_attack_timing(bpm):
    audio, expected = clicks(bpm)
    events, novelty = events_from_audio(audio)
    assert events
    errors = [min(abs(event.time - time) for time in expected) for event in events]
    assert np.mean(errors) < .015
    assert max(errors) < .035
    assert sum(any(abs(event.time - time) < .035 for event in events) for time in expected) >= len(expected) * .9
    grid = estimate_grid(events, novelty)
    assert grid.confidence >= .65
    assert abs(60 / grid.period - bpm) < .4
    residual = np.abs((expected - grid.phase + grid.period / 2) % grid.period - grid.period / 2)
    assert np.max(residual) < .025


def test_soft_pitched_changes_are_detected_under_drums():
    from test_melody import melody_fixture

    audio, expected = melody_fixture()
    events, _ = events_from_audio(audio)
    assert sum(any(abs(event.time - time) < .075 for event in events) for time in expected) >= 5


def test_first_attack_and_volume_invariance():
    audio, expected = clicks(120, seconds=8, offset=0)
    events, _ = events_from_audio(audio)
    assert min(event.time for event in events) < .025
    quiet, _ = events_from_audio(audio * .01)
    assert len(quiet) == len(events)
    assert max(abs(a.time - b.time) for a, b in zip(events, quiet)) < .005


def test_legato_pitch_changes_without_volume_attacks():
    t = np.arange(5 * RATE) / RATE
    frequency = np.full(len(t), 440.)
    expected = [1., 1.7, 2.4, 3.1, 3.8]
    for start, pitch in zip(expected, [554, 659, 494, 587, 740]):
        frequency[t >= start] = pitch
    phase = np.cumsum(2 * np.pi * frequency / RATE)
    envelope = np.minimum(t / .15, 1) * np.minimum((5 - t) / .1, 1)
    audio = (.2 * envelope * (np.sin(phase) + .3 * np.sin(2 * phase))).astype(np.float32)
    events, _ = events_from_audio(audio)
    assert sum(any(abs(event.time - time) < .075 for event in events) for time in expected) >= 4


def test_silence_vibrato_and_chunk_boundaries():
    silent = generate(np.zeros(RATE, dtype=np.float32))
    assert silent["notes"] == []
    assert silent["diagnostics"]["bpm"] is None
    t = np.arange(5 * RATE) / RATE
    envelope = np.minimum(t / .1, 1) * np.minimum((5 - t) / .1, 1)
    audio = (.3 * envelope * np.sin(2 * np.pi * 440 * t + .2 * np.sin(2 * np.pi * 5 * t))).astype(np.float32)
    events, _ = events_from_audio(audio)
    assert sum(.5 < event.time < 4.5 for event in events) <= 2
    audio, expected = clicks(120, seconds=33, offset=.437)
    events, _ = events_from_audio(audio)
    around = [event.time for event in events if 29 < event.time < 31]
    assert all(min(abs(time - target) for target in expected) < .035 for time in around)
    assert len(around) >= 3


def event(time, strength=1, intensity=.5):
    return Event(time, strength, (1., 0., 0., 0., 0., 0., 0., 0.), intensity)


def test_grid_is_optional_and_snapping_never_drags_a_syncopated_note():
    assert snap(event(1.008), Grid(.5, 0, .95)).time == 1
    assert snap(event(1.08), Grid(.5, 0, .95)).time == 1.08
    assert snap(event(1.008), Grid(.5, 0, .2)).time == 1.008
    rng = np.random.default_rng(4)
    events = [event(float(time)) for time in sorted(rng.uniform(0, 10, 50))]
    assert estimate_grid(events, rng.uniform(0, 1, 900)).confidence < .3
    selected, _ = select_events(events, Grid(), .3)
    assert {item.time for item in selected} <= {item.time for item in events}


def test_recurring_passage_reuses_supported_rhythm_and_preserves_rest():
    events = [event(time) for time in (0, .5, 1, 1.5, 2, 2.5, 3, 3.5)]
    events.append(event(2.75, .31))
    selected, diagnostics = select_events(sorted(events, key=lambda item: item.time), Grid(.5, 0, 1), .5)
    assert [item.time for item in selected] == [0, .5, 1, 1.5, 2, 2.5, 3, 3.5]
    assert diagnostics["reused_patterns"] >= 1
    selected, _ = select_events([event(.2), event(10.2)], Grid(), .3)
    assert [item.time for item in selected] == [.2, 10.2]


def test_density_and_safety_are_enforced_after_snapping():
    events = [event(round(float(time), 6)) for time in np.arange(.25, 8, .125)]
    dense, _ = select_events(events, Grid(.5, 0, 1), .2)
    sparse, _ = select_events(events, Grid(.5, 0, 1), .8)
    assert len(dense) > len(sparse)
    previous = []
    for item in dense:
        assert can_add_note(previous, item.time)
        previous.append(item.time)


def test_activity_changes_density_without_inventing_notes():
    quiet = [event(time, intensity=0) for time in np.arange(0, 2, .25)]
    loud = [event(time, intensity=1) for time in np.arange(2, 4, .25)]
    chosen, _ = select_events(quiet + loud, Grid(.5, 0, 1), .3)
    assert sum(item.time >= 2 for item in chosen) > sum(item.time < 2 for item in chosen)
    assert {item.time for item in chosen} <= {item.time for item in quiet + loud}


def test_complete_generator_is_repeatable_and_uses_only_new_pipeline(tmp_path, monkeypatch):
    from rhythm_backend import analysis
    from rhythm_backend import mapping

    audio, _ = clicks(128.4, seconds=8)
    pcm = tmp_path / "clicks.pcm"
    audio.tofile(pcm)

    def forbidden(*args, **kwargs):
        raise AssertionError("Legacy detector/selector was invoked")

    monkeypatch.setattr(analysis.librosa.onset, "onset_detect", forbidden)
    monkeypatch.setattr(mapping, "map_notes", forbidden)
    first = analysis.analyze(pcm, 600, classic=True)
    second = analysis.analyze(pcm, 600, classic=True)
    assert first == second
    assert first["notes"]
    assert first["generator_version"] == "classic-v2.0"
    assert all(set(note) == {"time_seconds", "lane"} for note in first["notes"])
    assert min(note["time_seconds"] for note in first["notes"]) > .35
    for lane in range(3):
        times = [note["time_seconds"] for note in first["notes"] if note["lane"] == lane]
        assert all(b - a >= .25 - 1e-9 for a, b in zip(times, times[1:]))


@pytest.mark.parametrize("tuned", [False, True])
def test_real_worker_and_ffmpeg_path(tmp_path, tuned):
    import soundfile as sf
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_local
    from rhythm_backend.classic_tuning import ClassicTuning

    audio, _ = clicks(128.4, seconds=8)
    wav = tmp_path / "clicks.wav"
    sf.write(wav, audio, RATE, subtype="FLOAT")
    tuning = ClassicTuning(melodic_detail=1.7, rhythm_consistency=0, intensity_response=2, beat_grid_influence=0, audibility_threshold=1.5) if tuned else ClassicTuning()
    result = analyze_local(wav, Settings(selection_mode="classic", min_note_gap_seconds=.4, classic_tuning=tuning))
    expected = generate(audio, target_spacing=.4, tuning=tuning)
    assert result == {key: expected[key] for key in ("duration_seconds", "notes")}


def test_input_validation():
    short = generate(np.array([.1], dtype=np.float32))
    assert short["duration_seconds"] > 0
    assert short["notes"] == []
    for audio in (np.array([], dtype=np.float32), np.array([np.nan], dtype=np.float32)):
        with pytest.raises(ValueError):
            generate(audio)
    for spacing in (0, 1.1, np.nan):
        with pytest.raises(ValueError):
            generate(np.zeros(RATE, dtype=np.float32), target_spacing=spacing)
