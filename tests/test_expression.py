import numpy as np

from rhythm_backend.expression import expressive_notes, similarity
from rhythm_backend.mapping import map_notes


def feature(time, signature):
    return {"time_seconds": time, "signature": signature}


def assert_lanes_available(notes):
    previous = {}
    for note in notes:
        if note.lane in previous:
            before = previous[note.lane]
            assert note.time_seconds - before.time_seconds >= .25 - 1e-9
        previous[note.lane] = note


def test_similar_sounds_group_and_different_sounds_change_lanes():
    times = [1, 2, 3, 4, 5]
    features = [feature(1, [1, 0, 0]), feature(2, [10, 0, 0]), feature(3, [0, 1, 0]), feature(4, [0, .99, .01]), feature(5, [1, 0, 0])]
    baseline = map_notes(times, 7, .3, mode="mixed")
    notes = map_notes(times, 7, .3, mode="expressive", features=features)
    assert [note.time_seconds for note in notes] == [note.time_seconds for note in baseline]
    assert [note.lane for note in notes] == [0, 0, 1, 1, 0]
    assert all(set(note.model_dump()) == {"time_seconds", "lane"} for note in notes)


def test_similar_fast_notes_respect_lane_cooldown():
    times = [1, 1.15, 2]
    notes = expressive_notes(times, [feature(time, [1, 0]) for time in times])
    assert notes[0].lane != notes[1].lane
    assert notes[0].lane == notes[2].lane
    assert_lanes_available(notes)


def test_a_new_sound_keeps_its_lane_after_reusing_an_old_family_slot():
    times = [1, 2, 3, 4, 5]
    families = [0, 1, 2, 3, 3]
    features = [feature(time, [int(family == index) for index in range(4)]) for time, family in zip(times, families)]
    notes = expressive_notes(times, features)
    assert notes[-1].lane == notes[-2].lane
    assert notes[-2].lane != notes[-3].lane


def test_real_audio_signatures_preserve_baseline_selection(tmp_path):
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
    features = [min(detailed["note_features"], key=lambda item: abs(item["time_seconds"] - time)) for time in (1, 3, 5)]
    assert similarity(features[0]["signature"], features[1]["signature"]) > similarity(features[0]["signature"], features[2]["signature"]) + .15
    from rhythm_backend.song_lanes import song_notes

    grouped = song_notes([round(item["time_seconds"], 6) for item in features], detailed["note_features"])
    assert grouped[0].lane == grouped[1].lane
    assert grouped[0].lane != grouped[2].lane
    assert_lanes_available(notes)
    # Also exercise the real FFmpeg + worker-CLI path and tap-only JSON serialization.
    import soundfile as sf
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_local

    wav = tmp_path / "tones.wav"
    sf.write(wav, audio, rate, subtype="FLOAT")
    response = analyze_local(wav, Settings(selection_mode="expressive"))
    assert [note["time_seconds"] for note in response["notes"]] == [note.time_seconds for note in baseline]
    assert all(set(note) == {"time_seconds", "lane"} for note in response["notes"])


def test_short_percussion_has_finite_sound_signature():
    from rhythm_backend.expression_analysis import describe_notes

    rate = 22050
    audio = np.zeros(rate * 3, dtype=np.float32)
    rng = np.random.default_rng(3)
    pulse = rng.uniform(-1, 1, 1102) * np.exp(-np.arange(1102) / 140)
    audio[rate:rate + len(pulse)] = pulse
    signature = describe_notes(audio, rate, [1])[0]["signature"]
    assert len(signature) == 36
    assert np.all(np.isfinite(signature))
    assert np.linalg.norm(signature) > 0
