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
  -d '{"video_id":"dQw4w9WgXcQ","min_note_gap_seconds":0.3,"selection_mode":"musical"}'
```

Response: `video_id`, decoded `duration_seconds`, and `notes` containing
`time_seconds` and `lane`. Times are relative to the source timeline; leading
silence is preserved. Silent audio produces an empty map. Notes are sorted.
Notes pick random available lanes (0, 1, or 2). A lane cannot repeat within
250 ms; regenerating a map can produce a different lane sequence.
Generation detects actual attacks using spectral flux and local RMS energy.
The default **Musical flow** selector detects attacks independently in low
(below 250 Hz), mid (250–2200 Hz), and high (above 2200 Hz) mel-frequency bands.
These are frequency ranges, not isolated instruments or a vocal transcript.
Band energy uses A-weighting as a salience heuristic so raw bass power does not
automatically win. Max-filtered spectral flux reduces vibrato-triggered candidates.
Each passage scores audible streams for attack contrast, activity, and regularity;
a continuity penalty discourages changing streams for small score differences.
An articulated part can outrank a constant repeating layer, while a steady pulse
remains valid when it is the only clear stream. Sparse or inaudible band evidence
falls back to the previous mixed-accent selector. Local scoring preserves quieter
sections instead of comparing every hit against the chorus.
When a credible pulse is found, alignment with beats and subdivisions provides
a small scoring bonus. Strong syncopation is still allowed, timestamps are never
snapped, and no notes are invented from the beat grid. Exceptionally prominent
full-band accents can still compete even when outside the chosen stream.

Choose `selection_mode: "mixed"` for **Mixed accents (previous)**, the earlier
musical-flow version. It ranks full-band attacks without tracking frequency parts,
allowing an A/B comparison at roughly the same density. All modes share the
playability safeguards and random available-lane assignment.

The previous strict-gap selector supplies a reference note count for the chosen
slider value. Musical flow redistributes that count across passages in proportion
to their candidate attacks, keeping the most salient notes within each passage.
This lets strong close pairs and short bursts survive while holding overall
density roughly comparable. Duplicate detections within 35 ms are merged before
ranking. A final playability guard in both modes requires at least 120 ms
between taps and permits at most four notes in any interval shorter than 750 ms.
Musical flow tries the next-ranked candidate when a hit is unsafe, but may return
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
which defaults to 0.30. In musical mode this controls the density reference,
not a hard lower bound on every interval; in spacing mode it is a hard gap.
`selection_mode` accepts `musical` (default), `mixed`, or `spacing`. Each request applies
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
