import numpy as np

from rhythm_backend.mapping import map_notes
from rhythm_backend.parts import coherent_groups


def event(time, band, strength, energy=1):
    strengths, energies = [0.0] * 3, [0.0] * 3
    strengths[band], energies[band] = strength, energy
    return {"time_seconds": time, "strengths": strengths, "energies": energies}


def test_articulated_stream_is_not_buried_by_constant_thump():
    bass = [event(index * .5, 0, 8) for index in range(16)]
    lead_times = [.25, 1.1, 1.75, 2.75, 3.25, 4.25, 5.1, 5.75, 6.75, 7.25]
    lead = [event(time, 1, [2, 5, 3, 6, 2][index % 5], .4) for index, time in enumerate(lead_times)]
    events = sorted(bass + lead, key=lambda item: item["time_seconds"])
    diagnostics = []
    groups = coherent_groups(events, 4, diagnostics)
    assert [item["band"] for item in diagnostics] == [1, 1]
    assert {time for group in groups.values() for time, _ in group} == set(lead_times)
    onsets = sorted([item["time_seconds"] for item in events])
    notes = map_notes(onsets, 8, .3, strengths=[8] * len(onsets), band_events=events)
    assert len(notes) >= 6
    assert {note.time_seconds for note in notes} <= set(lead_times)


def test_steady_pulse_still_works_when_it_is_the_only_clear_part():
    events = [event(index * .5, 0, 8) for index in range(16)]
    groups = coherent_groups(events, 4)
    assert {time for group in groups.values() for time, _ in group} == {item["time_seconds"] for item in events}


def test_volume_swells_do_not_make_a_constant_pulse_look_like_a_new_part():
    bass = [event(index * .5, 0, 3 if index % 2 else 12) for index in range(16)]
    lead_times = [.25, 1.1, 1.75, 2.75, 3.25, 4.25, 5.1, 5.75, 6.75, 7.25]
    lead = [event(time, 1, [2, 5, 3, 6, 2][index % 5], .4) for index, time in enumerate(lead_times)]
    diagnostics = []
    coherent_groups(bass + lead, 4, diagnostics)
    assert [item["band"] for item in diagnostics] == [1, 1]


def test_small_energy_changes_do_not_flip_parts_every_passage():
    events = []
    for passage in range(3):
        for index in range(4):
            events.append(event(passage * 4 + index + .1, 0, 5, 1 if passage != 1 else .9))
            events.append(event(passage * 4 + index + .5, 1, 5, .9 if passage != 1 else 1))
    diagnostics = []
    coherent_groups(events, 4, diagnostics)
    assert len({item["band"] for item in diagnostics}) == 1


def test_sparse_or_inaudible_band_evidence_falls_back():
    onsets = [1, 2, 3]
    reference = map_notes(onsets, 5, .3, mode="mixed")
    notes = map_notes(onsets, 5, .3, band_events=[event(1, 1, 5, 0)])
    assert [note.time_seconds for note in notes] == [note.time_seconds for note in reference]


def test_prominent_accent_outside_the_chosen_part_is_still_eligible():
    onsets = [.3, 1.3, 2.3, 3.3, 3.6]
    band_events = [event(time, 1, 4) for time in onsets[:-1]]
    notes = map_notes(onsets, 4, .5, strengths=[1, 1, 1, 1, 10], band_events=band_events)
    assert 3.6 in {note.time_seconds for note in notes}


def test_band_analysis_exposes_a_quieter_attack_under_bass(tmp_path):
    from rhythm_backend.analysis import analyze

    rate = 22050
    audio = np.zeros(rate * 8, dtype=np.float32)
    pulse_time = np.arange(int(rate * .2)) / rate
    bass = .8 * np.sin(2 * np.pi * 80 * pulse_time) * np.exp(-pulse_time / .05)
    lead = .10 * np.sin(2 * np.pi * 700 * pulse_time) * np.exp(-pulse_time / .035)
    expected = [1.14, 2.14, 3.14, 4.14, 5.14, 6.14]
    for time in np.arange(1, 7, .5):
        start = int(time * rate)
        audio[start:start + len(bass)] += bass
    for time in expected:
        start = int(time * rate)
        audio[start:start + len(lead)] += lead
    path = tmp_path / "layers.pcm"
    audio.tofile(path)
    result = analyze(path, 600)
    band_times = [item["time_seconds"] for item in result["band_events"] if item["strengths"][1] > item["strengths"][0]]
    assert sum(any(abs(time - target) < .06 for time in band_times) for target in expected) >= 5
    for mode in ("musical", "mixed", "spacing"):
        notes = map_notes(result["onsets"], result["duration_seconds"], .15, strengths=result["strengths"], beats=result["beats"], band_events=result["band_events"], mode=mode)
        assert notes
        assert all(b.time_seconds - a.time_seconds >= .12 - 1e-9 for a, b in zip(notes, notes[1:]))
