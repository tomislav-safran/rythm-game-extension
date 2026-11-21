import numpy as np

from rhythm_backend.classic import generate
from rhythm_backend.classic_features import Event, Grid
from rhythm_backend.mapping import can_add_note
from rhythm_backend.models import BeatmapRequest
from rhythm_backend.song_focus import select_events


def event(time, strength=2., intensity=.2, band=3):
    bands = tuple(strength if i == band else 0. for i in range(8))
    return Event(time, strength, bands, intensity)


def test_retains_anchors_without_filling_background_or_silence():
    anchors = [event(t) for t in (.2, 1.2, 2.2, 7.2)]
    background = [event(t, .7, band=7) for t in (.5, .8, 1.5, 1.8, 2.5)]
    chosen, _ = select_events(anchors + background, Grid(), .3)
    assert chosen == anchors
    assert select_events([event(4., .3)], Grid(), .3)[0] == []


def test_dense_sequence_is_deterministic_safe_and_uses_actual_times():
    events = [event(round(i * .13, 6), intensity=.9) for i in range(50)]
    chosen, _ = select_events(events, Grid(.5, 0, .9), .3)
    assert chosen == select_events(list(reversed(events)), Grid(.5, 0, .9), .3)[0]
    assert len(chosen) > 10
    times = []
    for item in chosen:
        assert item in events
        assert can_add_note(times, item.time)
        times.append(item.time)


def test_foreground_can_change_after_a_rest():
    events = [event(.2), event(1.2), event(5.2, band=7), event(6.2, band=7)]
    assert select_events(events, Grid(), .3)[0] == events


def test_silent_audio_and_request_mode():
    assert BeatmapRequest(video_id='abcdefghijk', selection_mode='song_focus').selection_mode == 'song_focus'
    result = generate(np.zeros(22050, dtype=np.float32), song_focus=True)
    assert result['notes'] == []
    assert result['generator_version'] == 'song-focus-v1.0'


def test_real_song_focus_worker(tmp_path):
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_pcm
    from test_classic import clicks

    audio, _ = clicks(120, seconds=4)
    pcm = tmp_path / 'focus.pcm'
    audio.tofile(pcm)
    actual = analyze_pcm(pcm, Settings(selection_mode='song_focus'))
    expected = generate(audio, song_focus=True)
    assert actual['notes']
    assert actual == {key: expected[key] for key in ('duration_seconds', 'notes')}


def test_audibility_mode_off_matches_original_worker(tmp_path):
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_pcm
    from rhythm_backend.classic_tuning import ClassicTuning
    from test_classic import clicks
    audio, _ = clicks(120, seconds=4)
    pcm = tmp_path / 'audible.pcm'
    audio.tofile(pcm)
    original = analyze_pcm(pcm, Settings(selection_mode='song_focus'))
    filtered_off = analyze_pcm(pcm, Settings(selection_mode='song_focus_audible'))
    assert filtered_off == original
    result = analyze_pcm(pcm, Settings(selection_mode='song_focus_audible', classic_tuning=ClassicTuning(audibility_threshold=1)))
    expected = generate(audio, song_focus=True, tuning=ClassicTuning(audibility_threshold=1))
    assert result == {key: expected[key] for key in ('duration_seconds', 'notes')}
