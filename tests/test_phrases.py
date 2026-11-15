import numpy as np

from rhythm_backend.mapping import can_add_note, map_notes, mixed_passages
from rhythm_backend.phrase_mapping import phrase_times, sequence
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
    nodes = [(1, 1.5), (1.2, 1.5), (1.3, 1.8), (1.4, 1.5)]
    _, selected = sequence(nodes, 3, (), 0)
    assert selected == (1, 1.2, 1.4)


def test_focus_stays_consistent_when_local_strengths_fluctuate():
    low = [(round(float(time), 6), 1 + (index % 3) * .01) for index, time in enumerate(np.arange(.4, 12, .5))]
    high = [(round(time + .14, 6), 1 + ((index + 1) % 3) * .01) for index, (time, _) in enumerate(low)]
    features = [feature(time, band) for source, band in ((low, 2), (high, 20)) for time, _ in source]
    selected = phrase_times(sorted(low + high), .4, [], features)
    assert selected
    low_times, high_times = {time for time, _ in low}, {time for time, _ in high}
    dominant = []
    for block in range(3):
        passage = [time for time in selected if block * 4 <= time < (block + 1) * 4]
        counts = [sum(time in family for time in passage) for family in (low_times, high_times)]
        assert max(counts) >= len(passage) * .75
        dominant.append(int(np.argmax(counts)))
    assert len(set(dominant)) == 1


def test_family_focus_does_not_hide_a_clearly_stronger_mixed_accent():
    _, selected = sequence([(1, 1), (2, 1), (3, 4)], 2, (), 0, families={1: 0, 2: 0, 3: 1}, focus=0)
    assert 3 in selected


def test_focus_can_change_when_a_part_ends_and_never_invents_notes():
    rhythm = [(time, 1) for time in (.4, 1.4, 2.4, 3.4)]
    melodic = [(time, 1) for time in (4.6, 5.6, 6.6, 7.6)]
    features = [feature(time, band) for source, band in ((rhythm, 2), (melodic, 20)) for time, _ in source]
    assert phrase_times(rhythm + melodic, .3, [], features) == [time for time, _ in rhythm + melodic]
    assert phrase_times([], .3, []) == []


def test_safety_spans_focus_changes_and_planning_boundaries():
    rhythm = [(round(float(time), 6), 1) for time in np.arange(3, 4, .125)]
    melodic = [(round(float(time), 6), 1) for time in np.arange(4, 5, .125)]
    features = [feature(time, band) for source, band in ((rhythm, 2), (melodic, 20)) for time, _ in source]
    selected = phrase_times(rhythm + melodic, .1, [], features)
    assert selected and any(time < 4 for time in selected) and any(time >= 4 for time in selected)
    previous = []
    for time in selected:
        assert can_add_note(previous, time)
        previous.append(time)


def test_phrase_density_and_song_lanes_are_repeatable():
    times = [round(float(time), 6) for time in np.arange(.3, 8, .2)]
    features = [feature(time, [2, 10, 20][index % 3], [0, 4, 7][index % 3]) for index, time in enumerate(times)]
    dense = map_notes(times, 8, .2, mode="phrases", features=features)
    sparse = map_notes(times, 8, .8, mode="phrases", features=features)
    assert len(dense) > len(sparse)
    assert dense == map_notes(times, 8, .2, mode="phrases", features=features)
    assert all(note.time_seconds in times and set(note.model_dump()) == {"time_seconds", "lane"} for note in dense)


def test_real_audio_phrase_worker_uses_mixed_detection_and_global_lanes(tmp_path, monkeypatch):
    import soundfile as sf
    from test_melody import RATE, melody_fixture
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_local
    from rhythm_backend.analysis import analyze
    from rhythm_backend import melody_analysis, service

    run_process = service.run_process

    def checked_process(command, timeout, stage):
        if stage == "analysis":
            assert "--expressive" in command
            assert "--melody" not in command
        return run_process(command, timeout, stage)

    monkeypatch.setattr(service, "run_process", checked_process)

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
    pcm = tmp_path / "phrases.pcm"
    audio.tofile(pcm)
    # The original onset analysis and descriptor pass must not call HPSS.
    def unexpected_harmonic_detector(*args):
        raise AssertionError("Unexpected harmonic detector")

    monkeypatch.setattr(melody_analysis, "melodic_events", unexpected_harmonic_detector)
    raw = analyze(pcm, 600, expressive=True)
    assert "melody_events" not in raw
    raw_times = {round(time, 6) for time in raw["onsets"]}
    assert all(note["time_seconds"] in raw_times for note in first["notes"])
    expected = map_notes(raw["onsets"], 8, .3, strengths=raw["strengths"], beats=raw["beats"], mode="phrases", features=raw["note_features"])
    assert first["notes"] == [note.model_dump() for note in expected]


def test_flow_keeps_mixed_filters_and_density_and_ignores_harmonic_events():
    times = [1, 1.02, 1.5, 2, 2.5, 3, 3.5]
    strengths = [1, 2, 1, .001, 1, 1, 1]
    candidates = list(zip(times, strengths))
    groups, quotas, _, _ = mixed_passages(candidates, .6, [])
    selected = phrase_times(candidates, .6, [])
    eligible = {time for nodes in groups.values() for time, _ in nodes}
    assert 1 not in eligible and 2 not in eligible
    assert set(selected) <= eligible
    assert len(selected) <= sum(quotas.values())
    extra = [{"time_seconds": time, "strength": 1000} for time in (1.25, 2.25, 3.25)]
    ordinary = map_notes(times, 4, .6, strengths=strengths, mode="phrases")
    assert map_notes(times, 4, .6, strengths=strengths, mode="phrases", melody_events=extra) == ordinary
    assert map_notes([], 4, .6, mode="phrases", melody_events=extra) == []
