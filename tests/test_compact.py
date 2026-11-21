import sys
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1] / "compact"))
from rhythm_compact.analysis import generate
from rhythm_compact.main import create_app
from rhythm_compact.config import Settings
from rhythm_compact.service import analyze_pcm
from rhythm_backend.classic import generate as original
from rhythm_backend.classic_tuning import ClassicTuning
from test_classic import clicks


@pytest.mark.parametrize("spacing", [.1, .25, .45])
def test_audibility_parity_with_legacy_burst_rule(spacing, monkeypatch):
    # Verify the deliberate burst-rule removal is the only algorithm change.
    from rhythm_backend.mapping import can_add_note
    monkeypatch.setattr("rhythm_compact.song_focus.can_add_note", can_add_note)
    from test_melody import melody_fixture
    drums, _ = clicks(128, seconds=8)
    melody, _ = melody_fixture()
    for audio in [drums, melody, np.concatenate([drums, drums * .0001, drums]), np.zeros(22050, dtype=np.float32)]:
        expected = original(audio, target_spacing=spacing, song_focus=True, tuning=ClassicTuning(audibility_threshold=1))
        assert generate(audio, target_spacing=spacing) == {key: expected[key] for key in ("notes", "duration_seconds")}


def test_normal_worker_and_api(tmp_path, monkeypatch):
    import rhythm_compact.main as api
    audio, _ = clicks(180, seconds=4)
    pcm = tmp_path / "audio.pcm"
    audio.tofile(pcm)
    result = analyze_pcm(pcm, Settings(min_note_gap_seconds=.1))
    assert result == generate(audio, target_spacing=.1)
    assert result["notes"]
    captured = []
    def fake(video_id, settings):
        captured.append(settings.min_note_gap_seconds)
        return {"video_id": video_id, **result}
    monkeypatch.setattr(api, "generate_beatmap", fake)
    client = TestClient(create_app())
    for spacing in [.1, .25, .45]:
        assert client.post("/api/v1/beatmaps", json={"video_id": "abcdefghijk", "min_note_gap_seconds": spacing}).status_code == 200
    assert captured == [.1, .25, .45]
    assert client.post("/api/v1/beatmaps", json={"video_id": "abcdefghijk", "min_note_gap_seconds": .05}).status_code == 422
    assert client.post("/api/v1/beatmaps", json={"video_id": "abcdefghijk", "selection_mode": "mixed"}).status_code == 422
    assert client.get("/docs").status_code == 404


def test_dense_passage_has_no_burst_cap_and_keeps_lane_cooldown():
    from rhythm_compact.classic_features import Event, Grid
    from rhythm_compact.song_focus import select_events
    from rhythm_compact.song_lanes import song_notes
    from rhythm_backend.song_focus import select_events as baseline_select
    events = [Event(round(i * .12, 6), 2., (0., 0., 2., 0., 0., 0., 0., 0.), 1.) for i in range(20)]
    selected, _ = select_events(events, Grid(), .1)
    assert selected == events
    assert len(baseline_select(events, Grid(), .1)[0]) < len(selected)
    notes = song_notes([event.time for event in selected], [])
    for lane in range(3):
        times = [note.time_seconds for note in notes if note.lane == lane]
        assert all(b - a >= .25 - 1e-9 for a, b in zip(times, times[1:]))


def test_minimum_interval_still_applies_in_both_directions():
    from rhythm_compact.mapping import can_add_note
    assert can_add_note([0., .12, .24, .36], .48)
    assert not can_add_note([0., .12, .24, .36], .47)
    assert not can_add_note([.12], .01)
    assert can_add_note([.12], 0.)
