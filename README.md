# Rhythm backend

The minimal Chrome extension is in [`extension/`](extension/README.md). Load it
unpacked in Chrome, start the backend, and use **Start overlay** on a YouTube
video to show three translucent lanes with synchronized falling circles.

An on-demand FastAPI backend implementing [the MVP design](rhythm-backend-design-v0.2.md).
Retrieves YouTube audio with yt-dlp, decodes it with FFmpeg, detects onsets with
librosa, and maps tap notes into lanes 0–2. No database or persistent cache.

## Run in Docker

```sh
docker build -t rhythm-backend:mvp .
docker run --rm -p 8080:8080 rhythm-backend:mvp
```

Open http://localhost:8080/docs for the interactive API. `GET /health` is a liveness check.

```sh
curl -X POST http://localhost:8080/api/v1/beatmaps \
  -H 'Content-Type: application/json' \
  -d '{"video_id":"dQw4w9WgXcQ","min_note_gap_seconds":0.3,"selection_mode":"mixed"}'
```

Response: `video_id`, decoded `duration_seconds`, and `notes` containing
`time_seconds` and `lane`. Times are relative to the source timeline; leading
silence is preserved. Silent audio produces an empty map. Notes are sorted.
Baseline notes pick random available lanes (0, 1, or 2). A lane cannot repeat within
250 ms; regenerating a map can produce a different lane sequence.

For the new independent generator, choose `selection_mode: "classic"` or
**Classic v2 (new)** in the extension. It starts fresh with multiband spectral
whitening, robust local peaks, optional fractional-tempo/phase estimation,
audio-supported rhythmic patterns, and repetition matching. It uses CPU-only
signal processing with no downloaded models. The spacing slider controls a
local activity-based density target, not a hard gap. Only confident, already-close
events may move to the grid, by at most 12 ms. All notes remain taps, with the
same safety limits and deterministic sound-family lanes. Older modes remain
available unchanged. Read the [research and provenance](docs/deterministic-generator-research.md)
and [validation results](docs/classic-validation.md) for the design and its limits.

Local audio: `rhythm-local song.wav --mode classic --spacing 0.3`.

The following describes the legacy baseline modes:
Generation detects actual attacks using spectral flux and local RMS energy.
The default **Mixed accents (baseline)** selector ranks full-band attacks by local
strength within short passages. Local scoring preserves quieter sections instead
of comparing every hit against the chorus.
When a credible pulse is found, alignment with beats and subdivisions provides
a small scoring bonus. Strong syncopation is still allowed, timestamps are never
snapped, and no notes are invented from the beat grid. The rejected frequency-stream
experiment has been removed.

Choose `selection_mode: "expressive"` for **Tone lanes (test)**. It uses
exactly the same selected note starts as Mixed accents, then assigns sound-family lanes:

- **Sound-family lanes:** short, background-subtracted audio windows provide
  normalized pitch-class and spectral-shape signatures. Similar signatures prefer
  the same lane; different signatures prefer another lane. Safety and availability
  take priority, so fast repeats may alternate lanes. This is a heuristic for sound
  similarity, not instrument identification or accurate polyphonic transcription.

All notes are taps, represented by `time_seconds` and `lane`.
Extra descriptor analysis runs only for the test mode, using bounded local windows.
It does not use transcripts, source separation, or song-specific rules.

Choose `selection_mode: "melody"` for **Rhythm + melody (test)**. It keeps the
existing attack detector and adds harmonic spectral changes after percussion
suppression (HPSS). Prominent partials, harmonic energy checks, and frequency
max filtering reduce drum residue and vibrato detections. New partials must persist
roughly 50–100 ms to reject brief separation artifacts. This is an experimental
way to find softer pitched changes, not lead-instrument isolation or transcription.

Rhythm and melodic candidates are normalized separately in local windows so loud
drums cannot automatically outrank quieter pitched events. The combined chart
shares the larger of the two individual density budgets, rather than adding both
charts together. Detections within 60 ms merge at the existing attack timestamp;
other candidates keep their detected timing. The same playability limits and
tone-based lane grouping apply. All notes remain taps. Analysis takes longer;
HPSS runs in 30-second cores with one second of context to bound memory. No model
downloads or new dependencies are required. Mixed accents remains the default.

Choose `selection_mode: "melody_only"` for **Melody only (test)**. It uses the
same harmonic-change candidates as Rhythm + melody, but excludes the original
attack candidates and beat-grid preference. The spacing slider controls density
using only melodic candidates; there is no drum fallback when none are detected.
Tone lanes, tap notes, and the existing safety limits still apply. This may make
solos easier to follow, but can leave sparse or empty passages. Harmonic separation
is approximate: chords, accompaniment, or ringing percussion can still contribute
candidates, so this is not an isolated lead melody.

Choose `selection_mode: "phrases"` for **Mixed accents + flow (test)**. This is
Mixed accents' original full-mix attack detection, 35 ms deduplication, local
salience scoring, credible beat bonus, and per-passage density budget. The
harmonic-change detector is not run or consulted in this mode. Candidate times
and their rankings come from exactly the same preparation as Mixed accents.

A bounded beam search compares playable note sequences within that budget,
rewarding related timing gaps and coherent runs. It softly favors staying with
one sound family across passages; other families remain eligible so a clearly
stronger accent can still be represented. This focus is a heuristic for sound
similarity, not an instrument stem. Tap and burst safety applies during selection,
including across planning boundaries. No event is invented or snapped. Note
choices can differ from the greedy baseline, but the density reference and
passage quotas are shared. Planning windows are the same approximate eight-beat
windows (2–6 seconds) or four-second fallback used by Mixed accents.

Mixed accents + flow also fits up to three fixed sound families using candidate descriptors
from the entire song. Deterministic spherical clustering combines pitch-class
and spectral-shape similarity; families are ordered from darker to brighter
spectral character, left to right. This is not three instrument stems or an exact
low/middle/high pitch split. Recurring sounds prefer their fixed family lane,
with a different available lane only when the 250 ms cooldown requires it.
The family fit uses all candidate descriptors, so changing density does not
reassign the families. Missing descriptors use a deterministic fallback.
The previous `phrases` selection now uses this baseline; saved choices keep
working under the new label. Other modes and the default remain unchanged.

The previous strict-gap selector supplies a reference note count for the chosen
slider value. Mixed accents redistributes that count across passages in proportion
to their candidate attacks, keeping the most salient notes within each passage.
This lets strong close pairs and short bursts survive while holding overall
density roughly comparable. Duplicate detections within 35 ms are merged before
ranking. A final playability guard in both modes requires at least 120 ms
between taps and permits at most four notes in any interval shorter than 750 ms.
The selector tries the next-ranked candidate when a hit is unsafe, but may return
fewer notes when the quota cannot be filled safely. Attack times are never moved.
These are conservative prototype limits, not a guarantee of comfort for every player.
Passages span eight estimated beats (clamped to 2–6 seconds), or four seconds
when pulse confidence is low. This is an experimental heuristic, not a trained
human-mapping model; its count and timing tests do not prove musical satisfaction.

Choose `selection_mode: "spacing"` for the previous **Strict spacing** comparison:
attacks below 50% of median strength or 10% of the strongest attack are discarded,
then stronger attacks win within the requested minimum gap.
A short-window RMS refinement can move a detected onset up to 45 ms earlier
toward its attack's beginning, without trimming silence or applying a global offset.

The optional request field `min_note_gap_seconds` accepts 0.10–1.00 seconds.
Omitting it (or passing null) uses the server's `MIN_NOTE_GAP_SECONDS` setting,
which defaults to 0.30. In mixed and expressive modes this controls the density reference,
not a hard lower bound on every interval; in spacing mode it is a hard gap.
`selection_mode` accepts `mixed` (default), `expressive`, or `spacing`. Each request applies
its own settings without changing the server default. The extension remembers
your choices and sends them when
you click **Start overlay** or **Recalculate overlay**. Recalculation performs a
fresh download and analysis; this MVP still has no cache. Musical quality and
timing still need listening tests across different songs.

Input validation returns FastAPI's standard 422 `detail` response. Processing
errors return `{"error":{"code":"...","message":"..."}}`: 422 for rejected
media/limits, 502 for retrieval/decoding/analysis failure, 503 when busy, and 504
for stage timeouts. yt-dlp can report inaccessible media as a retrieval failure.
Detailed exception context stays in server logs.

## Local Python development

Use Python 3.15 (the container runtime) and install FFmpeg on PATH.

```sh
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e '.[dev]'
uvicorn rhythm_backend.main:app --reload --port 8080
pytest -q
rhythm-local /absolute/path/to/song.wav
```

The local CLI accepts any FFmpeg-supported audio file and prints duration and
notes as JSON. It bypasses YouTube, using the same analysis and mapping pipeline.
Tests use synthetic audio, FFmpeg, and real librosa analysis, without network access.

To run tests with the container's runtime and FFmpeg:

```sh
docker build --target test -t rhythm-backend:test .
docker run --rm rhythm-backend:test
```

## Configuration

For Classic v2, expand **Advanced testing controls** in the extension:

- **Melodic detail** (0–2): shifts detection from broad attacks toward concentrated pitched changes. It does not separate instruments, and a higher value need not produce more notes.
- **Rhythm consistency** (0–2): changes the reward for reusing a supported rhythm when a similar passage returns. Zero disables reuse.
- **Intensity response** (0–2): controls density contrast between quiet and loud passages. Zero uses a steady target; higher values increase contrast.
- **Beat-grid influence** (0–2): favors detected events near estimated beat subdivisions. Zero disables grid planning and timestamp correction. Higher values keep the existing confidence thresholds and 12 ms correction limit.

The first four default to **1**. **Audibility threshold** defaults to **Off**,
preserving the current generator. Move it right to reject very faint events
relative to the song's typical active RMS level, with a gradual 6 dB transition.
Try the midpoint (**−40 dB**); the active range is −59 to −20 dB. This is a
relative signal-level filter, not a measurement of listening volume. Settings persist locally;
click **Recalculate overlay** after adjusting them. **Reset tuning to baseline**
resets all five controls while keeping your target spacing. Other selection modes
ignore these controls. Timing corrections and physical playability limits stay fixed.
API callers can supply `"classic_tuning": {"melodic_detail": 1.5, "rhythm_consistency": 0.5}`
alongside `"selection_mode": "classic"`.

| Environment variable | Default | Meaning |
|---|---|---|
| `PORT` | `8080` | Container HTTP port |
| `MAX_DURATION_SECONDS` | `600` | Maximum accepted audio/video length |
| `MAX_DOWNLOAD_BYTES` | `50000000` | yt-dlp size guard and post-download validation |
| `DOWNLOAD_TIMEOUT_SECONDS` | `120` | Retrieval subprocess deadline |
| `ANALYSIS_TIMEOUT_SECONDS` | `120` | Deadline for each of decoding and analysis |
| `MIN_NOTE_GAP_SECONDS` | `0.3` | Default target spacing (or strict gap in spacing mode) |
| `CORS_ORIGINS` | empty | Comma-separated allowed origins, e.g. `chrome-extension://YOUR_ID` |

One request is processed per worker; additional requests receive 503. Retrieval,
decoding, and analysis run in bounded subprocesses. Audio and PCM files use
temporary directories removed on success and failure. The download size setting
is not a hard network quota: yt-dlp may not know a stream's size ahead of time.
The duration check after decoding also covers missing or inaccurate metadata.

## Cloud Run

Deploy this Dockerfile with a 1 GiB or larger memory allocation, one CPU,
concurrency 1, and a request timeout of at least 420 seconds for the default
processing deadlines. Keep one Uvicorn worker. `PORT` is read at startup and the
service binds to `0.0.0.0`; no persistent filesystem is required. No cloud
deployment is performed by this project setup.

Before public exposure, follow the design document's review of access controls,
abuse prevention, cost limits, and content permissions. YouTube retrieval can
require authentication or fail from cloud IP addresses. Browser-based playback
is still required to evaluate how synchronized and enjoyable maps feel.
