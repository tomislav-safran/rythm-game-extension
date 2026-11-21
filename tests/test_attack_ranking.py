import numpy as np
import pytest

from rhythm_backend.attack_ranking import rank_attacks
from rhythm_backend.classic import generate
from rhythm_backend.classic_features import Event


def fixture():
    rate = 22050
    t = np.arange(rate * 4) / rate
    audio = .5 * np.sin(2 * np.pi * 110 * t)
    for at, amplitude in [(1., .005), (2., .4)]:
        elapsed = t - at
        envelope = np.where(elapsed >= 0, np.exp(-np.maximum(0, elapsed) / .12), 0)
        audio += amplitude * envelope * np.sin(2 * np.pi * 1800 * t)
    bands = (0., 0., 0., 0., 0., 2., 0., 0.)
    return audio.astype(np.float32), [Event(at, 2., bands, .5) for at in (1., 2.)]


def test_faint_attack_under_loud_backing_loses_priority():
    audio, events = fixture()
    ranked, stats = rank_attacks(audio, 22050, events)
    assert ranked[0].strength < ranked[1].strength * .8
    assert stats['attack_downweighted'] >= 1
    assert [e.time for e in ranked] == [e.time for e in events]
    assert all(.55 * old.strength <= new.strength <= old.strength for old, new in zip(events, ranked))


def test_ranking_is_volume_invariant_and_local():
    audio, events = fixture()
    baseline, _ = rank_attacks(audio, 22050, events)
    quiet, _ = rank_attacks(audio * .01, 22050, events)
    assert [e.strength for e in quiet] == pytest.approx([e.strength for e in baseline], rel=1e-4)
    # A louder later section must not suppress an otherwise identical verse.
    audio[3 * 22050:] *= 20
    changed, _ = rank_attacks(audio, 22050, events)
    assert changed == baseline


def test_worker_matches_generator(tmp_path):
    from rhythm_backend.config import Settings
    from rhythm_backend.classic_tuning import ClassicTuning
    from rhythm_backend.service import analyze_pcm
    from test_classic import clicks
    audio, _ = clicks(120, seconds=4)
    pcm = tmp_path / 'attacks.pcm'
    audio.tofile(pcm)
    tuning = ClassicTuning(audibility_threshold=1)
    actual = analyze_pcm(pcm, Settings(selection_mode='song_focus_attacks', classic_tuning=tuning))
    expected = generate(audio, song_focus_attacks=True, tuning=tuning)
    assert actual['notes']
    assert actual == {key: expected[key] for key in ('duration_seconds', 'notes')}


def test_silence_and_empty_candidates():
    assert rank_attacks(np.zeros(22050), 22050, [])[0] == []
    assert generate(np.zeros(22050), song_focus_attacks=True)['notes'] == []
