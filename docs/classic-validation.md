# Classic v2 validation

Measured 2026-11-15 in the project's Linux Docker container on the local machine,
Python 3.15, librosa 0.11, CPU processing only. Generator: `classic-v2.0`;
target spacing: 0.30 seconds. These are observations, not hardware-independent
performance promises or scores of musical quality.

## Processing measurements

| Input | Audio length | Processing | Detected events | Notes | Grid score | Reused patterns |
|---|---:|---:|---:|---:|---:|---:|
| Synthetic drums + soft tones | 600 s | 11.558 s | 1797 | 1651 | 0.7067 | 297 |
| Same audio through FFmpeg + fresh subprocess | 600 s | 4.703 s | — | 1651 | — | — |
| Trumpet | 5.333 s | 0.029 s | 24 | 13 | 0.3864 | 0 |
| Drum and bass (Choice) | 25.026 s | 0.142 s | 163 | 70 | 0.3644 | 1 |
| Orchestral strings (Brahms) | 45 s | 0.321 s | 406 | 139 | 0.2850 | 0 |
| Folk/pop with vocals (Fishin) | 45 s | 0.300 s | 348 | 137 | 0.3138 | 2 |
| Synthesized 3/4 waltz | 45 s | 0.266 s | 297 | 110 | 0.7932 | 6 |

The first in-process run includes lazy numerical-library initialization. The
fresh subprocess ran afterward and could reuse filesystem compilation caches;
it is **not** a measurement of a completely cold machine/container. Its output
was identical to direct generation, verified by SHA-256. Musical-example timings
are warm function calls. Network retrieval, example download, audio loading,
and external YouTube availability are excluded from those function timings.
The subprocess measurement includes FFmpeg decoding, process startup, analysis,
JSON serialization and validation, but starts from an already downloaded WAV.

Peak resident memory of the benchmark process was 834000 KiB (about 0.80 GiB).
That is an individual process high-water mark, not a sum of API and worker
memory. A practical starting allocation is about 2 GiB per active generation
worker, with concurrency limited and then measured on the deployment host.

The public music comes from [librosa's example collection](https://librosa.org/doc/0.11.0/recordings.html).
Only the first 45 seconds are analyzed when a recording is longer. The recordings
are not stored in Git. Their names, raw measurements and output fingerprints
are in [classic-benchmark.json](classic-benchmark.json).

## What the checks establish

- Fractional 92, 128.4 and 174 BPM fixtures: attack timing, tempo error and grid
  phase/drift must stay within explicit bounds against known sample timestamps.
- Softer pitched attacks under stronger drums and connected pitch changes
  without new volume attacks must be recovered.
- Steady vibrato must not produce a stream of false note attacks.
- Silence, leading silence, first-sample attacks, very short clips and processing
  boundaries must preserve the source timeline and avoid phantom events.
- Repeated supported motifs retain a familiar rhythm; rests remain rests.
- Activity and spacing change density; final timestamps still satisfy tap/burst
  limits, including after bounded grid correction.
- Repeated runs and a separate worker produce consistent results; sound lanes
  retain their cooldown, and the old detector/selector is not called.

Grid score is a heuristic measure, not a calibrated probability. Below 0.30 the
engine does not use grid-pattern hypotheses. Below 0.65 it never adjusts note
timestamps. This is why the variable-tempo orchestral sample uses the unmetered
fallback, while the waltz can reuse supported rhythmic patterns. Four-beat
planning cells do not establish that the music has a 4/4 time signature.

## Limits of the evidence

The public examples have no human-authored target charts in this evaluation.
The table therefore establishes successful processing and diagnostics, **not**
that the selected notes are enjoyable or match a human mapper. There has been
no claim of independent listening approval, lead-guitar transcription, or
universally good charts. In particular, correct timing and a large event count
cannot establish that the generator chose the musical part a listener expects.

The extension comparison remains the acceptance step. Compare different genres,
quiet and busy sections, and recurring riffs at the same spacing before tuning
density. Difficulties can differ in total note count from the older modes.

## Reproduce

Run the packaged backend tests with the project's Docker instructions. To repeat
the optional benchmarks, mount `tools/` at `/app/tools` and an output directory at
`/validation` in the test image, then run:

```sh
python tools/benchmark_classic.py --seconds 600 --worker --examples --output /validation/classic-validation.json
```

`--examples` downloads the public recordings on first use. Set
`LIBROSA_DATA_DIR=/validation/librosa-data` to retain that cache outside Git.
Without `--examples`, the benchmark is entirely synthetic and needs no network.
