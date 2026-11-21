# Song focus (experimental)

## Attack-ranking experiment

**Song focus + attack ranking (test)** / `song_focus_attacks` keeps the existing
candidate detector, tempo estimate, Song focus selector, and lane descriptors.
A separate bounded local STFT measures positive new spectral power before log
compression or band whitening. Only bands supporting the candidate contribute.
Two comparison lags and frequency maximum filtering tolerate slower entrances
and small pitch fluctuations. New power is compared with nearby mix power,
not the loudest chorus, and scales candidate strength by 0.55 to 1.0. Strong
impacts receive no bonus. There are no new candidates or timing corrections.

The quiet-passage filter is also available, sharing its saved setting with the
audibility mode. Compare these two modes with the same spacing and filter value
to isolate the effect of attack ranking. Filter Off disables only the passage
gate; attack ranking remains active. Original Song focus remains unchanged.

This measures physical energy, not perceived foreground importance. Overlapping
attacks can contaminate the estimate; quiet but important melody can still lose
priority. The bounded penalty limits that risk. Synthetic tests cover a faint
pitched attack under sustained bass, volume invariance, local normalization,
and worker routing. Listening comparisons determine whether it feels better.

## Current experiment: audibility

The adaptive experiment did not improve listening results and is retired from
the extension dropdown. Saved adaptive selections migrate to original Song
focus. Its backend code remains available for reproducibility.

**Song focus + audibility (test)** uses the original selector with the existing
relative RMS gate enabled. The slider defaults to -40 dB relative to the 75th
percentile of active smoothed RMS; this is a typical-level reference, not an
arithmetic song average. Off matches the original mode. Settings are saved
separately. The transition spans approximately 6 dB and protects short attacks.
This gate measures whole-mix level; it cannot remove quiet accompaniment under
loud foreground audio. Aggressive settings may remove intentional quiet verses.
API mode `song_focus_audible` accepts `classic_tuning.audibility_threshold` from
0 (off) to 2 (-20 dB); 1 is -40 dB. Other Classic tuning fields are ignored in
this mode. API/CLI default is off unless explicitly supplied; the extension
sends its slider value. Original Song focus ignores this control entirely.

## Preserved baseline

The user-approved original is archived in `snapshots/song-focus-v1.0.zip`, with
per-file checksums in `snapshots/song-focus-v1.0.sha256.json`. Do not overwrite
these artifacts or change `song_focus` behavior when experimenting. The archive
contains backend, extension, tests, build configuration, and this original
design document. It preserves source, not the Python dependency environment.
The regression suite compares the current original mode against its archived
generator. Future changes to shared detection or lane assignment must also
preserve this mode or move it to isolated frozen dependencies.

## Separate adaptive experiment

Adaptive controls are saved separately in the extension. Both range from 0
(off) to 2, with 1 restoring the initial adaptive behavior. Tempo influence
scales the maximum spacing adjustment from 0% to 40%; tonal preference scales
the maximum tonal boost from 0% to 36%. Target spacing still controls overall
density. Reset restores both controls to 1 and leaves target spacing alone.
Recalculate after changing controls. API clients can send `adaptive_tuning`:
`{"tempo_influence": 1, "tonal_preference": 1}`. Other modes ignore these values.

`song_focus_adaptive` / **Song focus adaptive (test)** applies two bounded
changes: confident tempo can adjust effective spacing by at most 20%, and tonal
chroma concentration can increase an already-credible candidate's strength by
at most 18%. No new melody candidates are added. Weak residue is not boosted.
This is not voice detection: tonal percussion and accompaniment may qualify.
The spacing slider remains the main density control; tempo estimation can
still be wrong. The original stays selectable and remains the comparison.

Try the same spacing in both modes. Listen for missing soft accents, unwanted
extra notes, and whether a slower song becomes too empty. Improvements are a
hypothesis until tested by listening, not guaranteed by synthetic tests.

Select **Song focus (experimental)** in the extension and recalculate, or use
`rhythm-local song.wav --mode song_focus --spacing 0.3`. Restart/rebuild the
backend and reload the extension after updating. Mixed accents remains default.

This mode shares Classic v2's non-neural multiband candidate detector and
deterministic sound-family lanes, but replaces its pattern selector with a
24-state sequence search. It keeps original event timestamps. Two-to-four
second windows provide local contrast; a minimum evidence threshold prevents
quiet residue from automatically becoming notes. Every addition pays a cost.
Similar spectral evidence earns a small continuity preference, which relaxes
after rests; close notes pay a crowding cost. Activity and target spacing bound
the number of notes, never require filling a quota. Existing physical safety
limits still apply. Classic tuning controls apply only to Classic v2.

This is a first selection experiment, not lead-source identification. Whitened
spectral strength is an imperfect prominence proxy; background accompaniment
can still dominate. It does not transcribe lyrics, extract predominant pitch,
or explicitly reuse repeated phrases. The shared detector already includes
frequency maximum filtering inspired by SuperFlux.

Compare the same short passages at the same spacing in Mixed accents, Classic
v2, and Song focus. Include a quiet vocal verse, busy chorus, foreground change,
and a repeated hook. Listen with clicks: count missing must-hit accents and
distracting extra hits, then assess whether lane movements feel predictable.
Also compare a sparser Classic v2 chart to distinguish selection improvements
from merely fewer notes. Synthetic tests establish safety and selection
behavior, not subjective musical quality; real-song listening remains needed.
