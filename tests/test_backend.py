import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from rhythm_backend import main, retrieval, service
from rhythm_backend.config import Settings
from rhythm_backend.errors import ProcessingError
from rhythm_backend.mapping import map_notes
from rhythm_backend.models import Beatmap
from rhythm_backend.process import run_process


def test_health_and_validation(monkeypatch):
    monkeypatch.setattr(main, "generate_beatmap", lambda *args: pytest.fail("Invalid input reached retrieval"))
    with TestClient(main.create_app(Settings())) as client:
        assert client.get("/health").json() == {"status": "ok"}
        for value in ("", "https://youtube.com/watch?v=dQw4w9WgXcQ", "../secrets", "dQw4w9WgXcQ\n"):
            assert client.post("/api/v1/beatmaps", json={"video_id": value}).status_code == 422
        assert client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ", "url": "bad"}).status_code == 422


def test_response_and_error_releases_capacity(monkeypatch):
    def fail(*args):
        raise ProcessingError("retrieval_timeout", "Timed out", 504)

    monkeypatch.setattr(main, "generate_beatmap", fail)
    with TestClient(main.create_app(Settings())) as client:
        result = client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ"})
        assert result.status_code == 504
        assert result.json()["error"]["code"] == "retrieval_timeout"
        monkeypatch.setattr(main, "generate_beatmap", lambda video_id, _: Beatmap(video_id=video_id, duration_seconds=3, notes=[]))
        result = client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ"})
        assert result.status_code == 200
        assert result.json() == {"video_id": "dQw4w9WgXcQ", "duration_seconds": 3.0, "notes": []}


def test_request_gap_override_does_not_change_server_default(monkeypatch):
    gaps = []
    modes = []

    def generate(video_id, settings):
        gaps.append(settings.min_note_gap_seconds)
        modes.append(settings.selection_mode)
        return Beatmap(video_id=video_id, duration_seconds=3, notes=[])

    monkeypatch.setattr(main, "generate_beatmap", generate)
    settings = Settings(min_note_gap_seconds=0.7)
    with TestClient(main.create_app(settings)) as client:
        for extra in ({"min_note_gap_seconds": 0.15, "selection_mode": "spacing"}, {}, {"selection_mode": "expressive"}, {"selection_mode": "melody"}, {"selection_mode": "melody_only"}, {"selection_mode": "phrases"}, {"selection_mode": "classic"}):
            assert client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ", **extra}).status_code == 200
        for invalid in (0, 0.05, 1.05, "NaN", "Infinity", "bad"):
            assert client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ", "min_note_gap_seconds": invalid}).status_code == 422
        assert client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ", "selection_mode": "invalid"}).status_code == 422
    assert gaps == [0.15, 0.7, 0.7, 0.7, 0.7, 0.7, 0.7]
    assert modes == ["spacing", "mixed", "expressive", "melody", "melody_only", "phrases", "classic"]
    assert settings.min_note_gap_seconds == 0.7


def test_busy_request(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    entered, release = Event(), Event()

    def work(video_id, settings):
        entered.set()
        assert release.wait(5)
        return Beatmap(video_id=video_id, duration_seconds=1, notes=[])

    monkeypatch.setattr(main, "generate_beatmap", work)
    with TestClient(main.create_app(Settings())) as client, ThreadPoolExecutor() as pool:
        first = pool.submit(client.post, "/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ"})
        try:
            assert entered.wait(5)
            assert client.get("/health").status_code == 200
            assert client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ"}).status_code == 503
        finally:
            release.set()
        assert first.result().status_code == 200


def test_mapping_invariants():
    onsets = [2, 0.5, 0.5, 0.52, 1, -1, float("inf"), 3, float("nan")]
    notes = map_notes(onsets, 3, 0.18, mode="spacing")
    assert [n.time_seconds for n in notes] == [0.5, 1, 2]
    assert all(n.lane in (0, 1, 2) for n in notes)
    assert [n.time_seconds for n in notes] == [n.time_seconds for n in map_notes(onsets, 3, 0.18, mode="spacing")]


def test_stronger_attack_wins_and_faint_attacks_are_removed():
    notes = map_notes([1, 1.2, 2, 3, 4], 5, 0.5, strengths=[2, 10, 0.1, 8, 9], mode="spacing")
    assert [note.time_seconds for note in notes] == [1.2, 3, 4]
    assert all(b.time_seconds - a.time_seconds >= 0.5 for a, b in zip(notes, notes[1:]))


def test_equal_strength_selection_is_stable_and_gap_is_inclusive():
    notes = map_notes([2, 1.25, 1.5, 1, 1], 3, 0.5, strengths=[5] * 5, mode="spacing")
    assert [note.time_seconds for note in notes] == [1, 1.5, 2]


def test_smaller_gap_preserves_short_runs_of_attacks():
    onsets = [1, 1.25, 1.5, 1.75, 2]
    dense = map_notes(onsets, 3, 0.2, mode="spacing")
    sparse = map_notes(onsets, 3, 0.5, mode="spacing")
    assert [note.time_seconds for note in dense] == onsets
    assert len(sparse) < len(dense)
    assert all(b.time_seconds - a.time_seconds >= 0.5 for a, b in zip(sparse, sparse[1:]))


def test_mixed_accents_keeps_a_strong_close_pair_at_comparable_count():
    onsets = [1, 1.15, 2, 3]
    strengths = [10, 9, 5, 4]
    strict = map_notes(onsets, 4, .5, strengths=strengths, mode="spacing")
    mixed = map_notes(onsets, 4, .5, strengths=strengths)
    assert len(mixed) == len(strict) == 3
    assert [note.time_seconds for note in mixed] == [1, 1.15, 2]


def test_mixed_accents_preserves_quiet_passage_accents():
    onsets = [1, 2, 3, 9, 10, 11]
    notes = map_notes(onsets, 12, .3, strengths=[.1, .15, .1, 10, 15, 10])
    assert any(note.time_seconds < 4 for note in notes)
    assert any(note.time_seconds >= 9 for note in notes)
    assert len(notes) == len(map_notes(onsets, 12, .3, strengths=[.1, .15, .1, 10, 15, 10], mode="spacing"))


def test_mixed_accents_merges_duplicate_attacks_across_passage_boundary():
    notes = map_notes([3.99, 4.01, 5, 6], 8, .1, strengths=[10, 9, 7, 7])
    times = [note.time_seconds for note in notes]
    assert times == [3.99, 5, 6]


@pytest.mark.parametrize("mode", ["mixed", "expressive", "spacing"])
def test_playability_limits_tight_pairs_and_dense_bursts(mode):
    onsets = [1 + index * .04 for index in range(60)]
    strengths = [5 + index % 4 for index in range(len(onsets))]
    notes = map_notes(onsets, 5, .1, strengths=strengths, mode=mode)
    times = [note.time_seconds for note in notes]
    assert len(times) >= 4
    assert all(b - a >= .12 - 1e-9 for a, b in zip(times, times[1:]))
    assert all(times[index + 4] - times[index] >= .75 - 1e-9 for index in range(len(times) - 4))
    assert all(any(abs(time - onset) < 1e-6 for onset in onsets) for time in times)


def test_stronger_hit_wins_an_unsafe_pair_across_passages():
    notes = map_notes([3.96, 4.04, 5, 6], 8, .1, strengths=[8, 10, 7, 7])
    times = [note.time_seconds for note in notes]
    assert 4.04 in times
    assert 3.96 not in times
    assert times == sorted(times)


def test_close_notes_are_assigned_available_lanes(monkeypatch):
    from rhythm_backend import mapping

    # Always choosing the first available lane would have produced repeated
    # lane-0 hits without the cooldown. Fast 150 ms pairs should remain intact.
    monkeypatch.setattr(mapping.random, "choice", lambda choices: choices[0])
    notes = map_notes([1, 1.15, 2, 2.15, 3, 3.15], 5, .1)
    assert len(notes) == 6
    last_used = {}
    for note in notes:
        if note.lane in last_used:
            assert note.time_seconds - last_used[note.lane] >= .25 - 1e-9
        last_used[note.lane] = note.time_seconds


def test_beat_support_is_a_preference_and_never_invents_notes():
    onsets = [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.31]
    notes = map_notes(onsets, 7, .3, strengths=[5] * 9 + [15], beats=[1, 2, 3, 4, 5, 6])
    times = {note.time_seconds for note in notes}
    assert 5.31 in times  # Strong syncopation survives off the grid.
    assert times <= set(onsets)


def test_never_invents_notes_without_attacks():
    heard = [1, 2, 3, 6, 7, 8, 9, 10]
    notes = map_notes(heard, 12, 0.5)
    assert [note.time_seconds for note in notes] == heard


@pytest.mark.parametrize("fails", [False, True])
def test_temporary_audio_cleanup(monkeypatch, fails):
    directories = []

    def retrieve(video_id, directory, settings):
        directories.append(directory)
        path = directory / "audio.wav"
        path.write_bytes(b"fixture")
        return path

    def analyze(*args):
        if fails:
            raise ProcessingError("analysis_failed", "Bad audio")
        return {"duration_seconds": 2, "notes": []}

    monkeypatch.setattr(service, "retrieve_audio", retrieve)
    monkeypatch.setattr(service, "analyze_local", analyze)
    if fails:
        with pytest.raises(ProcessingError):
            service.generate_beatmap("dQw4w9WgXcQ", Settings())
    else:
        service.generate_beatmap("dQw4w9WgXcQ", Settings())
    assert directories and not directories[0].exists()


def test_retrieval_and_limits(monkeypatch, tmp_path):
    def download(command, timeout, stage):
        assert command[-1] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        assert "--ignore-config" in command
        (tmp_path / "source.webm").write_bytes(b"audio")
        return subprocess.CompletedProcess(command, 0, '{"duration": 4}\n', "")

    monkeypatch.setattr(retrieval, "run_process", download)
    assert retrieval.retrieve_audio("dQw4w9WgXcQ", tmp_path, Settings()).name == "source.webm"
    with pytest.raises(ProcessingError, match="size limit"):
        retrieval.retrieve_audio("dQw4w9WgXcQ", tmp_path, Settings(max_download_bytes=2))


def test_process_timeout():
    with pytest.raises(ProcessingError) as result:
        run_process([sys.executable, "-c", "import time; time.sleep(5)"], 0.05, "analysis")
    assert result.value.status == 504


def write_wav(path: Path, audio: np.ndarray, rate=22050):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes((audio * 30000).astype("<i2").tobytes())


def test_real_audio_pipeline_preserves_leading_silence(tmp_path):
    rate = 22050
    audio = np.zeros(rate * 5)
    expected = [1.0, 1.75, 2.5, 3.25, 4.0]
    rng = np.random.default_rng(7)
    for time in expected:
        length = 1102
        pulse = rng.uniform(-1, 1, length) * np.exp(-np.arange(length) / 180)
        start = int(time * rate)
        audio[start:start + length] = pulse
    path = tmp_path / "clicks.wav"
    write_wav(path, audio)
    result = service.analyze_local(path, Settings())
    assert result["duration_seconds"] == pytest.approx(5, abs=0.01)
    times = [n["time_seconds"] for n in result["notes"]]
    assert len(times) == len(expected)
    assert all(abs(actual - target) < 0.08 for actual, target in zip(times, expected))
    assert all(n["lane"] in (0, 1, 2) for n in result["notes"])


def test_real_audio_prefers_accents_over_faint_interleaved_attacks(tmp_path):
    rate = 22050
    audio = np.zeros(rate * 6)
    rng = np.random.default_rng(12)
    accents = [1, 2, 3, 4, 5]
    for time in accents:
        pulse = rng.uniform(-1, 1, 1102) * np.exp(-np.arange(1102) / 180)
        for offset, amplitude in [(0, 1), (0.3, 0.04)]:
            start = int((time + offset) * rate)
            audio[start:start + len(pulse)] = amplitude * pulse
    path = tmp_path / "accents.wav"
    write_wav(path, audio)
    result = service.analyze_local(path, Settings())
    times = [note["time_seconds"] for note in result["notes"]]
    assert len(times) == len(accents)
    assert all(abs(actual - target) < 0.08 for actual, target in zip(times, accents))


def test_real_audio_gap_changes_density_without_moving_attacks(tmp_path):
    rate = 22050
    audio = np.zeros(rate * 5)
    rng = np.random.default_rng(23)
    expected = [1, 1.25, 1.5, 2.25, 3.5]
    pulse = rng.uniform(-1, 1, 1102) * np.exp(-np.arange(1102) / 180)
    for time in expected:
        start = int(time * rate)
        audio[start:start + len(pulse)] = pulse
    path = tmp_path / "accents.wav"
    write_wav(path, audio)
    dense = service.analyze_local(path, Settings(min_note_gap_seconds=0.15))
    sparse = service.analyze_local(path, Settings(min_note_gap_seconds=0.5))
    times = [note["time_seconds"] for note in dense["notes"]]
    assert len(times) == len(expected)
    assert len(sparse["notes"]) < len(times)
    assert all(min(abs(time - target) for target in expected) < 0.045 for time in times)
    assert {note["time_seconds"] for note in sparse["notes"]} <= set(times)


def test_silence_and_duration_limit(tmp_path):
    path = tmp_path / "silence.wav"
    write_wav(path, np.zeros(22050 * 2))
    assert service.analyze_local(path, Settings())["notes"] == []
    with pytest.raises(ProcessingError) as result:
        service.analyze_local(path, Settings(max_duration_seconds=1))
    assert result.value.code == "video_too_long"


def test_invalid_configuration(monkeypatch):
    monkeypatch.setenv("MAX_DURATION_SECONDS", "nan")
    with pytest.raises(ValueError):
        Settings.from_env()


def test_tone_lane_response_contains_only_tap_notes(monkeypatch):
    from rhythm_backend.models import Note

    def generate(video_id, settings):
        return Beatmap(video_id=video_id, duration_seconds=3, notes=[Note(time_seconds=1, lane=0), Note(time_seconds=2, lane=1)])

    monkeypatch.setattr(main, "generate_beatmap", generate)
    with TestClient(main.create_app(Settings())) as client:
        response = client.post("/api/v1/beatmaps", json={"video_id": "dQw4w9WgXcQ", "selection_mode": "expressive"})
    assert response.status_code == 200
    assert response.json()["notes"] == [{"time_seconds": 1, "lane": 0}, {"time_seconds": 2, "lane": 1}]
