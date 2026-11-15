# Deterministic chart generation: research and implementation

Research date: 2026-11-15. New engine: `classic-v2.0`; API mode: `classic`;
extension label: **Classic v2 (new)**.

The objective is a CPU-only generator that requires no trained weights, training
corpus, GPU, or per-song presets. Existing modes remain available as references.
This is a new audio-analysis and chart-selection pipeline, not another ranking
variant over the old Mixed accents detector. Retrieval, decoding, note format,
the proven physical safety constraints, sound-family lanes, and overlay are reused.

## Sources inspected and their actual relevance

### Cascade: a direct audio-to-chart implementation

Inspected the Rust generator and timing regression tests at commit
[`c67c9b23c255c7fa39a57d22de6b3bea310ca536`](https://github.com/glebmatz/cascade/tree/c67c9b23c255c7fa39a57d22de6b3bea310ca536).
Its relevant ideas are logarithmic bands, spectral whitening, median/MAD peak
thresholds, fractional tempo refinement, phase alignment, conservative 12 ms
snapping, intensity-sensitive difficulty, and deterministic layout. Its tests
check synthetic clicks and kick/hat mixtures. Those are useful timing evidence,
not independent evidence of chart quality across genres. Its five-lane chords,
holds, seeded lane variations, and hard difficulty gaps do not fit this MVP.
The MIT notice is preserved in `rhythm_backend/CASCADE-LICENSE-MIT.txt` and is
included in the installed package and Docker image.

### Dancing Monkeys: structure belongs in chart generation

Read Karl O'Keeffe's [2003 project report](https://monket.net/dancing-monkeys/DancingMonkeys.pdf),
especially sections 6.4 and 6.5. It separates timing, structural analysis, and
step layout; uses energy to allocate difficulty; and gives similar passages
recognizable repeating patterns. We adopt supported motif reuse and independent
density control. We do not reproduce its MATLAB implementation, exhaustive tempo
search, random patterns, freeze arrows, or a rule that fills quiet passages.
Constant-tempo assumptions and subjective evaluation limit what its results prove.

### SuperFlux: avoid interpreting vibrato as fresh notes

Read Böck and Widmer's [DAFx-13 paper](https://phenicx.upf.edu/system/files/publications/Boeck_DAFx-13.pdf).
A frequency-axis maximum filter tolerates small spectral trajectories before
positive spectral differences are calculated. This motivates our frequency filter;
we do not claim to reproduce the complete published SuperFlux configuration or its
reported accuracy. We add explicit audibility gating because spectral whitening
can amplify low-level leakage. Fast and slower changes are both considered.

### ArrowVortex and timing tools: tempo estimation is a separate task

Reviewed [ArrowVortex](https://github.com/uvcat7/ArrowVortex) and the documentation
of [Let'sMap](https://github.com/MiguelAngGar/Let-sMap-). They provide timing/editing
or map-preparation capabilities, not evidence that tempo detection alone creates
satisfying charts. Lessons: distinguish tempo from phase, resolve fractional BPM,
and verify drift against audio. No ArrowVortex source is incorporated. Our grid
uses FFT autocorrelation, a broad tempo prior, long-lag interpolation, weighted
onset phase voting, and robust onset-supported linear refinement.

### GrooveAuthor: layout constraints are separate from audio interpretation

Read [Autogen Configs](https://github.com/PerryAsleep/GrooveAuthor/blob/main/StepManiaEditor/docs/AutogenConfigs.md).
Its pattern and chart conversion tools work with known step timing. They are not
raw-audio note detectors. The useful architectural lesson is to keep playable
layout constraints separate from musical evidence. We retain three lanes, a
250 ms lane cooldown, and taps only. No GrooveAuthor source is incorporated.

### AudioLabs/FMP: similarity and confidence

Reviewed [self-similarity](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C4/C4S2_SSM.html)
and [beat tracking](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C6/C6S3_BeatTracking.html).
Similarity depends on the features being compared; periodicity is an assumption
to validate, not a universal musical fact. We compare compact rhythmic/timbral
profiles and refuse to impose a confident grid on weakly periodic material. This
is a small motif matcher, not a full verse/chorus or downbeat detector.

BeatForge-AI was also reviewed as a contrasting procedural design. Repository
claims about instrument labels, structure, and precision are not independently
validated here. No code is copied from that project, and its complexity is not
used as evidence of musical quality.

## Implemented pipeline

1. **Decode without trimming.** Existing FFmpeg conversion supplies mono 22050 Hz
   PCM. Leading silence and original media timestamps remain intact.
2. **Independent multiband novelty.** Centered 2048-sample Hann FFTs with 256-sample
   hops, eight logarithmic regions, concentrated-partial weighting, positive fast/slow spectral changes, frequency
   maximum filtering, local band-energy whitening, percentile scaling, and an
   audibility floor. FFT processing uses 30-second cores and two seconds of context.
3. **Robust local events.** Per-band and combined novelty peaks use median + 1.5 MAD
   thresholds. Coincident detections merge. Clear energy rises refine sharp attack
   times; legato changes retain their spectral timing. Releases and silence are gated.
4. **Optional rhythm grid.** Estimate tempo and phase with fractional refinement.
   Confidence combines periodicity with actual event support. It is a heuristic
   score, not a calibrated probability. Below 0.30, no grid-based patterns are used;
   below 0.65, no timestamp is moved. Already-close events can move by at most
   12 ms with high confidence. Estimated BPM is diagnostic when confidence is low.
5. **Evidence-supported patterns.** Four-beat planning cells compare supported
   rhythmic skeletons and observed rhythms. Unmetered fallback uses two-second
   cells. Every emitted note needs an actual detected event. Density depends on
   the spacing target and local activity, with a cost for excessive density.
6. **Recurring motifs.** Similar slot-support and band profiles can reuse a selected
   rhythm. Reuse requires current audio support at every note; it cannot manufacture
   events in a rest. This avoids copying a pattern into a superficially similar
   passage with missing attacks. Four-beat cells do not imply inferred 4/4 meter.
7. **Physical safety and deterministic lanes.** Check final timestamps after any
   correction: at least 120 ms between taps, at most four in spans shorter than
   750 ms, and 250 ms per lane. Fit sound-family lanes on all new-engine candidates,
   independent of density. There are no holds, chords, random layouts, or learned models.

The spacing slider is an average density target. It does not impose a minimum
gap; short musically supported runs can survive. This engine deliberately does
not reuse the old greedy reference count, old beam-search selector, harmonic
separation experiment, or full-mix RMS multiplier for event ranking.

## Validation and reproducibility

`tests/test_classic.py` checks fractional tempos, phase drift, real attack timing,
soft pitched changes under drums, connected pitch changes without fresh volume
attacks, steady vibrato, silence, chunk boundaries, optional-grid behavior,
bounded corrections, motif reuse, rest preservation, density, physical safety,
determinism, and the actual FFmpeg/subprocess path. A test forbids the old detector
and selector to ensure the new entry point is independent.

Try local audio with `rhythm-local song.wav --mode classic --spacing 0.3`, or use
the extension's **Classic v2 (new)** option. The standalone analysis worker accepts
`--classic --target-spacing 0.3` on PCM and includes generator version, event count,
tempo/phase confidence, and motif counters in its diagnostic output. HTTP responses
keep the existing small note schema.

Synthetic fixtures establish timing and invariants, not enjoyment. Public musical
examples and long-track measurements are recorded separately in
`docs/classic-validation.md`. Human listening across different songs remains the
acceptance test; no universal-quality or accurate-transcription claim is made.
