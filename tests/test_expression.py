import numpy as np

from rhythm_backend.expression import expressive_notes, similarity
from rhythm_backend.mapping import map_notes


def feature(time, signature, hold=0):
    return {"time_seconds": time, "signature": signature, "hold_seconds": hold}


def assert_lanes_available(notes):
    previous = {}
    for note in notes:
        if note.lane in previous:
            before = previous[note.lane]
            assert note.time_seconds - before.time_seconds >= .25 - 1e-9
            if before.duration_seconds:
                assert note.time_seconds >= before.time_seconds + before.duration_seconds + .12 - 1e-9
        previous[note.lane] = note


def test_similar_sounds_group_and_different_sounds_change_lanes():
    times = [1, 2, 3, 4, 5]
    features = [feature(1, [1, 0, 0]), feature(2, [10, 0, 0]), feature(3, [0, 1, 0]), feature(4, [0, .99, .01]), feature(5, [1, 0, 0])]
    baseline = map_notes(times, 7, .3, mode="mixed")
    notes = map_notes(times, 7, .3, mode="expressive", features=features)
    assert [note.time_seconds for note in notes] == [note.time_seconds for note in baseline]
    assert [note.lane for note in notes] == [0, 0, 1, 1, 0]
    assert all(note.duration_seconds is None for note in baseline)


def test_similar_fast_notes_respect_lane_cooldown():
    times = [1, 1.15, 2]
    notes = expressive_notes(times, [feature(time, [1, 0]) for time in times], 3)
    assert notes[0].lane != notes[1].lane
    assert notes[0].lane == notes[2].lane
    assert_lanes_available(notes)


def test_a_new_sound_keeps_its_lane_after_reusing_an_old_family_slot():
    times = [1, 2, 3, 4, 5]
    families = [0, 1, 2, 3, 3]
    features = [feature(time, [int(family == index) for index in range(4)]) for time, family in zip(times, families)]
    notes = expressive_notes(times, features, 7)
    assert notes[-1].lane == notes[-2].lane
    assert notes[-2].lane != notes[-3].lane


def test_hold_reserves_its_lane_and_preserves_other_onsets():
    times = [1, 1.6, 2.2, 2.8, 3.4]
    features = [feature(1, [1, 0, 0], 2), feature(1.6, [0, 1, 0]), feature(2.2, [0, 0, 1]), feature(2.8, [0, 1, 0]), feature(3.4, [1, 0, 0])]
    notes = expressive_notes(times, features, 5)
    assert notes[0].duration_seconds == 2
    assert [note.time_seconds for note in notes] == times
    assert all(note.lane != notes[0].lane for note in notes[1:4])
    assert_lanes_available(notes)


def test_hold_shortens_when_a_dense_run_needs_the_lane():
    times = [1, 1.4, 1.52, 1.64]
    features = [feature(time, [int(index == lane) for lane in range(4)], 2 if index == 0 else 0) for index, time in enumerate(times)]
    notes = expressive_notes(times, features, 4)
    assert [note.time_seconds for note in notes] == times
    assert notes[0].duration_seconds == .52
    assert_lanes_available(notes)


def test_old_finished_hold_cannot_unlock_a_new_active_hold():
    times = [1, 2.8, 3.2, 3.32, 3.44]
    features = [feature(1, [1, 0, 0, 0], 1), feature(2.8, [1, 0, 0, 0], 2), feature(3.2, [0, 1, 0, 0]), feature(3.32, [0, 0, 1, 0]), feature(3.44, [0, 0, 0, 1])]
    notes = expressive_notes(times, features, 6)
    assert notes[1].duration_seconds == .52
    assert_lanes_available(notes)


def test_holds_stop_before_repeated_similar_hits_and_source_end():
    notes = expressive_notes([1, 1.5], [feature(1, [1, 0], 2), feature(1.5, [1, 0], 2)], 2)
    assert notes[0].duration_seconds is None
    assert notes[1].duration_seconds == .5
    assert_lanes_available(notes)


def test_real_audio_signatures_and_holds_preserve_baseline_selection(tmp_path):
    from rhythm_backend.analysis import analyze

    rate = 22050
    audio = np.zeros(rate * 7, dtype=np.float32)
    for start, frequency, amplitude in [(1, 440, .5), (3, 440, .2), (5, 660, .5)]:
        t = np.arange(int(rate * 1.2)) / rate
        envelope = np.minimum(t / .015, 1) * np.minimum((1.2 - t) / .03, 1)
        audio[int(start * rate):int(start * rate) + len(t)] = amplitude * envelope * np.sin(2 * np.pi * frequency * t)
    path = tmp_path / "tones.pcm"
    audio.tofile(path)
    plain = analyze(path, 600)
    detailed = analyze(path, 600, expressive=True)
    assert detailed["onsets"] == plain["onsets"]
    assert "note_features" not in plain
    baseline = map_notes(plain["onsets"], plain["duration_seconds"], .3, strengths=plain["strengths"], beats=plain["beats"])
    notes = map_notes(detailed["onsets"], detailed["duration_seconds"], .3, strengths=detailed["strengths"], beats=detailed["beats"], mode="expressive", features=detailed["note_features"])
    assert [note.time_seconds for note in notes] == [note.time_seconds for note in baseline]
    assert any(note.duration_seconds and note.duration_seconds >= .8 for note in notes)
    features = [min(detailed["note_features"], key=lambda item: abs(item["time_seconds"] - time)) for time in (1, 3, 5)]
    assert similarity(features[0]["signature"], features[1]["signature"]) > similarity(features[0]["signature"], features[2]["signature"]) + .15
    assert_lanes_available(notes)
    # Also exercise the real FFmpeg + worker-CLI path and hold JSON serialization.
    import soundfile as sf
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_local

    wav = tmp_path / "tones.wav"
    sf.write(wav, audio, rate, subtype="FLOAT")
    response = analyze_local(wav, Settings(selection_mode="expressive"))
    assert [note["time_seconds"] for note in response["notes"]] == [note.time_seconds for note in baseline]
    assert any(note.get("duration_seconds", 0) >= .8 for note in response["notes"])


def test_short_percussion_does_not_become_a_hold():
    from rhythm_backend.expression_analysis import describe_notes

    rate = 22050
    audio = np.zeros(rate * 3, dtype=np.float32)
    rng = np.random.default_rng(3)
    pulse = rng.uniform(-1, 1, 1102) * np.exp(-np.arange(1102) / 140)
    audio[rate:rate + len(pulse)] = pulse
    assert describe_notes(audio, rate, [1])[0]["hold_seconds"] == 0
