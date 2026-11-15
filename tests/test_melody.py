import numpy as np
import pytest

from rhythm_backend.mapping import can_add_note, map_notes, spaced_times
from rhythm_backend.melody_analysis import melodic_events


RATE = 22050


def melody_fixture(seconds=8, vibrato=False):
    audio = np.zeros(int(RATE * seconds), dtype=np.float32)
    expected = [1.2, 2.1, 3.2, 4.1, 5.2, 6.1]
    for index, start in enumerate(expected):
        t = np.arange(int(.8 * RATE)) / RATE
        frequency = 440 if vibrato else [440, 554, 659, 494, 587, 740][index]
        phase = 2 * np.pi * frequency * t
        if vibrato:
            phase += .25 * np.sin(2 * np.pi * 5 * t)
        # Soft attacks and several harmonics resemble connected pitched playing.
        envelope = np.minimum(t / .09, 1) * np.minimum((.8 - t) / .09, 1)
        tone = sum(np.sin(harmonic * phase) / harmonic for harmonic in (1, 2, 3, 4))
        audio[int(start * RATE):int(start * RATE) + len(t)] += .12 * envelope * tone
    rng = np.random.default_rng(8)
    for start in np.arange(1, 7.5, .5):
        pulse = .8 * rng.normal(size=1400) * np.exp(-np.arange(1400) / 180)
        audio[int(start * RATE):int(start * RATE) + len(pulse)] += pulse
    return audio, expected


def test_harmonic_detector_finds_soft_pitched_changes_under_drums():
    audio, expected = melody_fixture()
    events = melodic_events(audio, RATE)
    times = [event["time_seconds"] for event in events]
    assert sum(any(abs(time - target) < .13 for time in times) for target in expected) >= 5
    assert all(event["strength"] > 0 and np.isfinite(event["strength"]) for event in events)


def test_silence_and_steady_vibrato_do_not_create_a_stream_of_notes():
    assert melodic_events(np.zeros(RATE, dtype=np.float32), RATE) == []
    t = np.arange(RATE * 5) / RATE
    phase = 2 * np.pi * 440 * t + .2 * np.sin(2 * np.pi * 5 * t)
    envelope = np.minimum(t / .15, 1) * np.minimum((5 - t) / .15, 1)
    events = melodic_events((.3 * np.sin(phase) * envelope).astype(np.float32), RATE)
    assert len([event for event in events if .5 < event["time_seconds"] < 4.5]) <= 1


def test_chunk_boundary_preserves_pitched_changes_without_duplicate_notes():
    audio = np.zeros(32 * RATE, dtype=np.float32)
    for start, frequency in [(29.5, 440), (30.2, 660)]:
        t = np.arange(int(.65 * RATE)) / RATE
        envelope = np.minimum(t / .06, 1) * np.minimum((.65 - t) / .06, 1)
        tone = .3 * envelope * (np.sin(2 * np.pi * frequency * t) + .3 * np.sin(4 * np.pi * frequency * t))
        audio[int(start * RATE):int(start * RATE) + len(t)] += tone
    times = [event["time_seconds"] for event in melodic_events(audio, RATE)]
    assert all(sum(abs(time - target) < .13 for time in times) == 1 for target in (29.5, 30.2))
    assert not any(29.9 < time < 30.1 for time in times)


def test_connected_pitch_changes_are_detected_without_new_volume_attacks():
    t = np.arange(5 * RATE) / RATE
    expected = [1.5, 2, 2.5, 3, 3.5]
    frequencies = np.full(len(t), 440.)
    for start, frequency in zip(expected, (554, 659, 494, 587, 740)):
        frequencies[t >= start] = frequency
    phase = np.cumsum(2 * np.pi * frequencies / RATE)
    envelope = np.minimum(t / .2, 1) * np.minimum((5 - t) / .2, 1)
    audio = (.15 * envelope * (np.sin(phase) + .3 * np.sin(2 * phase))).astype(np.float32)
    times = [event["time_seconds"] for event in melodic_events(audio, RATE)]
    assert all(any(abs(time - target) < .10 for time in times) for target in expected)


def test_melody_competes_without_doubling_density_and_safety_is_preserved():
    rhythm = list(np.arange(1, 7, .25))
    melodic = [{"time_seconds": time + .13, "strength": .01} for time in rhythm]
    notes = map_notes(rhythm, 8, .3, strengths=[100] * len(rhythm), mode="melody", melody_events=melodic)
    assert any(any(abs(note.time_seconds - event["time_seconds"]) < 1e-6 for event in melodic) for note in notes)
    assert len(notes) <= max(len(spaced_times([(time, 100) for time in rhythm], .3)), len(spaced_times([(event["time_seconds"], .01) for event in melodic], .3)))
    selected = []
    for note in notes:
        assert can_add_note(selected, note.time_seconds)
        selected.append(note.time_seconds)
    for lane in range(3):
        times = [note.time_seconds for note in notes if note.lane == lane]
        assert all(b - a >= .25 - 1e-9 for a, b in zip(times, times[1:]))


def test_coincident_melody_preserves_attack_time_and_empty_melody_falls_back():
    rhythm = [1, 2, 3, 4]
    coincident = [{"time_seconds": time + .03, "strength": .1} for time in rhythm]
    for events in ([], coincident):
        notes = map_notes(rhythm, 5, .3, mode="melody", melody_events=events)
        assert [note.time_seconds for note in notes] == rhythm
    assert map_notes([], 5, .3, mode="melody", melody_events=[]) == []
    assert [note.time_seconds for note in map_notes([], 5, .3, mode="melody", melody_events=coincident)] == [event["time_seconds"] for event in coincident]


@pytest.mark.parametrize("mode", ["melody", "melody_only"])
def test_real_worker_melody_mode_preserves_timeline_and_tap_contract(tmp_path, mode):
    import soundfile as sf
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_local

    audio, expected = melody_fixture()
    wav = tmp_path / "melody.wav"
    sf.write(wav, audio, RATE, subtype="FLOAT")
    result = analyze_local(wav, Settings(selection_mode=mode, min_note_gap_seconds=.2))
    baseline = analyze_local(wav, Settings(selection_mode="expressive", min_note_gap_seconds=.2))
    assert result["duration_seconds"] == 8
    assert result["notes"]
    assert sum(any(abs(note["time_seconds"] - target) < .13 for note in result["notes"]) for target in expected) >= 4
    def coverage(notes):
        return sum(any(abs(note["time_seconds"] - target) < .13 for note in notes) for target in expected)

    assert coverage(result["notes"]) > coverage(baseline["notes"])
    assert all(set(note) == {"time_seconds", "lane"} for note in result["notes"])
    assert min(note["time_seconds"] for note in result["notes"]) > .8
    if mode == "melody_only":
        candidates = {event["time_seconds"] for event in melodic_events(audio, RATE)}
        assert all(note["time_seconds"] in candidates for note in result["notes"])


def test_melody_only_ignores_drum_candidates_and_beat_grid_without_fallback():
    events = [{"time_seconds": time, "strength": 1} for time in (1.2, 2.2, 3.2, 4.2)]
    expected = [event["time_seconds"] for event in events]
    for rhythm, beats in (([], []), ([1, 2, 3, 4], [1, 2, 3, 4]), (list(np.arange(0, 5, .13)), list(np.arange(0, 5, .5)))):
        notes = map_notes(rhythm, 5, .3, strengths=[1000] * len(rhythm), beats=beats, mode="melody_only", melody_events=events)
        assert [note.time_seconds for note in notes] == expected
    assert map_notes([1, 2, 3, 4], 5, .3, mode="melody_only", melody_events=[]) == []


def test_melody_only_density_tone_lanes_and_dense_run_safety():
    times = [round(float(time), 6) for time in np.arange(1, 5, .13)]
    events = [{"time_seconds": time, "strength": 1} for time in times]
    features = [{"time_seconds": time, "signature": [1, 0]} for time in times]
    dense = map_notes([], 6, .15, mode="melody_only", melody_events=events, features=features)
    sparse = map_notes([], 6, .8, mode="melody_only", melody_events=events, features=features)
    assert len(dense) > len(sparse)
    selected, last_used = [], {}
    for note in dense:
        assert note.time_seconds in times
        assert can_add_note(selected, note.time_seconds)
        assert note.time_seconds - last_used.get(note.lane, -1) >= .25 - 1e-9
        selected.append(note.time_seconds)
        last_used[note.lane] = note.time_seconds
    repeated = map_notes([], 6, .3, mode="melody_only", melody_events=[{"time_seconds": time, "strength": 1} for time in (1, 2, 3)], features=[{"time_seconds": time, "signature": [1, 0]} for time in (1, 2, 3)])
    assert len({note.lane for note in repeated}) == 1
