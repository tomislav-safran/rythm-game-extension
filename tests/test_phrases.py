import numpy as np

from rhythm_backend.mapping import can_add_note, map_notes
from rhythm_backend.phrase_mapping import phrase_times
from rhythm_backend.song_lanes import song_notes, sound_families


def feature(time, band, pitch=0, scale=1):
    signature = [0.] * 36
    signature[pitch] = .8 * scale
    signature[12 + band] = .6 * scale
    return {"time_seconds": time, "signature": signature}


def test_song_families_repeat_consistently_and_order_by_brightness():
    times = [1, 2, 3, 10, 11, 12]
    features = [feature(time, band, pitch, scale) for time, band, pitch, scale in zip(times, [2, 11, 21, 2, 11, 21], [0, 4, 7, 0, 4, 7], [1, 1, 1, 5, .2, 2])]
    notes = song_notes(times, features)
    assert [note.lane for note in notes] == [0, 1, 2, 0, 1, 2]
    assert [note.lane for note in song_notes(times, list(reversed(features)))] == [note.lane for note in notes]
    # Fitting uses all candidates, independent of which notes the slider keeps.
    sparse = song_notes([1, 3, 11], features)
    assert [note.lane for note in sparse] == [0, 2, 1]


def test_song_families_keep_safety_and_missing_signatures_deterministic():
    times = [1, 1.13, 1.26, 1.39, 2]
    features = [feature(time, 8) for time in times]
    notes = song_notes(times, features)
    assert notes[0].lane == notes[-1].lane
    for lane in range(3):
        used = [note.time_seconds for note in notes if note.lane == lane]
        assert all(b - a >= .25 - 1e-9 for a, b in zip(used, used[1:]))
    invalid = [{"time_seconds": 1, "signature": [float("nan")] * 36}]
    assert song_notes(times, invalid) == song_notes(times, [])
    assert song_notes([], []) == []
    assert len(sound_families(features)[1]) == 1


def test_sequence_preserves_a_quieter_run_over_an_isolated_conflicting_hit():
    rhythm = [(1, 1), (1.2, 1), (1.26, 2), (1.4, 1)]
    selected = phrase_times(rhythm, [], 1.2, [])
    assert selected == [1, 1.2, 1.4]


def test_focus_stays_consistent_when_local_strengths_fluctuate():
    rhythm = [(round(float(time), 6), 1 + (index % 3) * .1) for index, time in enumerate(np.arange(.4, 12, .5))]
    melodic = [(round(time + .2, 6), 1 + ((index + 1) % 3) * .1) for index, (time, _) in enumerate(rhythm)]
    selected = phrase_times(rhythm, melodic, .3, [])
    assert selected
    rhythm_times, melodic_times = {time for time, _ in rhythm}, {time for time, _ in melodic}
    assert set(selected) <= rhythm_times or set(selected) <= melodic_times


def test_focus_can_change_when_a_part_ends_and_never_invents_notes():
    rhythm = [(time, 1) for time in (.4, 1.4, 2.4, 3.4)]
    melodic = [(time, 1) for time in (4.6, 5.6, 6.6, 7.6)]
    assert phrase_times(rhythm, melodic, .3, []) == [time for time, _ in rhythm + melodic]
    assert phrase_times([], [], .3, []) == []


def test_safety_spans_focus_changes_and_planning_boundaries():
    rhythm = [(round(float(time), 6), 1) for time in np.arange(3, 4, .125)]
    melodic = [(round(float(time), 6), 1) for time in np.arange(4, 5, .125)]
    selected = phrase_times(rhythm, melodic, .1, [])
    assert selected and any(time < 4 for time in selected) and any(time >= 4 for time in selected)
    previous = []
    for time in selected:
        assert can_add_note(previous, time)
        previous.append(time)


def test_phrase_density_and_song_lanes_are_repeatable():
    times = [round(float(time), 6) for time in np.arange(.3, 8, .2)]
    features = [feature(time, [2, 10, 20][index % 3], [0, 4, 7][index % 3]) for index, time in enumerate(times)]
    events = [{"time_seconds": time, "strength": 1} for time in times]
    dense = map_notes([], 8, .2, mode="phrases", melody_events=events, features=features)
    sparse = map_notes([], 8, .8, mode="phrases", melody_events=events, features=features)
    assert len(dense) > len(sparse)
    assert dense == map_notes([], 8, .2, mode="phrases", melody_events=events, features=features)
    assert all(note.time_seconds in times and set(note.model_dump()) == {"time_seconds", "lane"} for note in dense)


def test_real_audio_phrase_worker_uses_both_detectors_and_global_lanes(tmp_path):
    import soundfile as sf
    from test_melody import RATE, melody_fixture
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_local

    audio, _ = melody_fixture()
    wav = tmp_path / "phrases.wav"
    sf.write(wav, audio, RATE, subtype="FLOAT")
    first = analyze_local(wav, Settings(selection_mode="phrases"))
    second = analyze_local(wav, Settings(selection_mode="phrases"))
    assert first == second
    assert first["duration_seconds"] == 8
    assert first["notes"]
    assert min(note["time_seconds"] for note in first["notes"]) > .8
    assert all(set(note) == {"time_seconds", "lane"} for note in first["notes"])
