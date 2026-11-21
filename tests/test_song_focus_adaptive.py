from pathlib import Path
import zipfile

import numpy as np
import pytest

from rhythm_backend.classic import generate
from rhythm_backend.classic_features import Grid
from rhythm_backend.song_focus_adaptive import select_events
from test_song_focus import event
from test_classic import clicks


def test_original_matches_preserved_generator():
    archive = Path(__file__).parents[1] / 'snapshots/song-focus-v1.0.zip'
    if not archive.exists():
        pytest.skip('Source snapshot not packaged in Docker image; run with workspace mount')
    with zipfile.ZipFile(archive) as z:
        assert z.read('rhythm_backend/song_focus.py') == (archive.parents[1] / 'rhythm_backend/song_focus.py').read_bytes()
        old_source = z.read('rhythm_backend/classic.py')
    namespace = {'__name__': 'rhythm_backend.preserved_classic', '__package__': 'rhythm_backend'}
    exec(compile(old_source, 'preserved_classic.py', 'exec'), namespace)
    audio, _ = clicks(120, seconds=4)
    assert generate(audio, song_focus=True) == namespace['generate'](audio, song_focus=True)


def test_tempo_influence_is_bounded_and_confidence_gated():
    for period, confidence, expected in [(1., .9, .36), (.25, .9, .24), (1., .4, .3)]:
        _, d = select_events([], Grid(period, 0, confidence), .3, [])
        assert d['effective_spacing'] == pytest.approx(expected)


def test_tonal_preference_rescues_existing_accent_without_promoting_residue():
    events = [event(.2, 2.), event(1.2, 1.), event(2.2, .3)]
    signature = [0.] * 36
    signature[0] = .8
    descriptors = [{'time_seconds': t, 'signature': signature} for t in (1.2, 2.2)]
    plain, _ = select_events(events, Grid(), .3, [])
    tonal, _ = select_events(events, Grid(), .3, descriptors)
    assert events[1] not in plain
    assert events[1] in tonal
    assert events[2] not in tonal
    assert all(item in events for item in tonal)


@pytest.mark.parametrize("tempo,tonal", [(1, 1), (0, 2)])
def test_adaptive_worker(tmp_path, tempo, tonal):
    from rhythm_backend.config import Settings
    from rhythm_backend.service import analyze_pcm
    audio, _ = clicks(120, seconds=4)
    pcm = tmp_path / 'adaptive.pcm'
    audio.tofile(pcm)
    from rhythm_backend.adaptive_tuning import AdaptiveTuning
    tuning = AdaptiveTuning(tempo_influence=tempo, tonal_preference=tonal)
    actual = analyze_pcm(pcm, Settings(selection_mode='song_focus_adaptive', adaptive_tuning=tuning))
    expected = generate(audio, song_focus_adaptive=True, adaptive_tuning=tuning)
    assert actual['notes']
    assert actual == {key: expected[key] for key in ('duration_seconds', 'notes')}


def test_adaptive_controls_validation_and_off_switch():
    from rhythm_backend.adaptive_tuning import AdaptiveTuning
    for bad in (-1, 3, float('nan'), float('inf')):
        with pytest.raises(ValueError):
            AdaptiveTuning(tonal_preference=bad)
    tuning = AdaptiveTuning(tempo_influence=0, tonal_preference=0)
    events = [event(.2, 2.), event(1.2, 1.)]
    signature = [.8] + [0.] * 35
    chosen, d = select_events(events, Grid(1., 0, .9), .3,
        [{'time_seconds': 1.2, 'signature': signature}], tuning)
    assert d['effective_spacing'] == .3
    assert d['tonal_candidates_boosted'] == 0
    assert events[1] not in chosen
