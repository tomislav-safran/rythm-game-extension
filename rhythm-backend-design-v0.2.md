# Rhythm Game — Backend Design (MVP)

**Status:** Early design, subject to iteration  
**Scope:** Backend service, with brief context for its future Chrome extension client

## Overview

The product is a Chrome extension that lets users start a simple, transparent three-lane rhythm game over a YouTube video. Gameplay will follow the video's playback timeline.

The backend's responsibility is to turn a YouTube video into a beatmap that the extension can use. Initially, every request is processed on demand; there is no persistent cache or database.

## Goals

- Accept a YouTube video identifier and return a playable **three-lane** beatmap.
- Retrieve audio with **yt-dlp**, analyze musical timing, and generate note events.
- Keep the backend independent of the extension's rendering and input handling.
- Develop and test locally, then deploy the same application to **Google Cloud Run**.
- Keep the MVP small and leave room to improve beatmap quality through experimentation.

## Initial technology choices

| Area | Choice |
|---|---|
| Language | Python |
| HTTP API | FastAPI |
| Audio retrieval | yt-dlp |
| Audio decoding | FFmpeg |
| Musical analysis | librosa / NumPy (initial candidates) |
| Packaging | Docker |
| Cloud hosting | Google Cloud Run |

These are starting choices, not requirements to preserve if experiments suggest better alternatives.

## High-level flow

```text
Chrome extension (future)
        |
        | YouTube video ID
        v
Backend API
        |
        v
Audio retrieval (yt-dlp)
        |
        v
Audio decoding and analysis
        |
        v
Three-lane beatmap generation
        |
        v
Beatmap JSON -> Chrome extension
```

The backend should keep audio retrieval, analysis, and gameplay mapping conceptually separate. This lets us experiment with beatmap generation using local audio files without repeatedly fetching YouTube videos.

## API direction

Initially, a simple synchronous endpoint is sufficient:

`POST /api/v1/beatmaps`

Example request:

```json
{ "video_id": "dQw4w9WgXcQ" }
```

Illustrative response shape:

```json
{
  "video_id": "dQw4w9WgXcQ",
  "duration_seconds": 212.5,
  "notes": [
    { "time_seconds": 1.25, "lane": 0 },
    { "time_seconds": 1.78, "lane": 2 },
    { "time_seconds": 2.31, "lane": 1 }
  ]
}
```

Lanes are numbered **0, 1, 2**. Note times refer to the source video's playback timeline. This response is only an initial contract sketch; metadata, versioning, diagnostics, and error shapes can be decided during implementation.

A lightweight health endpoint should also be available.

## Beatmap generation — open design

The first version should generate basic tap notes across three lanes. Musical analysis might use tempo, beats, onsets, or other audio features, but **the specific detection, filtering, lane assignment, and difficulty algorithms are intentionally undecided**.

We should judge early versions by whether they feel synchronized and fun across different kinds of music, then refine the algorithm based on testing. More advanced note types and difficulty settings are outside the initial scope.

## Local development and deployment

- Build a standard Python service that runs directly on a developer machine.
- Package it in Docker so the same application can be tested locally and deployed to Cloud Run.
- Keep configuration environment-based and avoid reliance on persistent local files.
- Use temporary audio files only during processing, with cleanup afterward.
- Start with synchronous requests; reconsider background jobs if actual processing times warrant them.

No cloud account or deployment is required to begin development.

## MVP boundaries

**Included:** API, audio retrieval, audio analysis, basic three-lane beatmap output, local testing, and Docker packaging.

**Not included yet:** Chrome extension implementation, caching, database, user accounts, leaderboards, multiple difficulties, complex note types, or distributed job processing.

Before public release, revisit request limits, abuse prevention, operating costs, and YouTube's terms and content permissions. Cloud-hosted audio extraction may also behave differently from local extraction.

## Development phases

1. **Backend foundation:** Create a minimal FastAPI project and Docker setup; confirm it runs locally.
2. **Audio retrieval:** Retrieve and decode test audio; validate the process and cleanup.
3. **Audio analysis:** Explore beat/onset extraction using local test tracks.
4. **Beatmap prototype:** Produce simple three-lane note maps and evaluate them by playing along with songs.
5. **Cloud validation:** Deploy the same container to Cloud Run and measure performance and reliability.
6. **Extension integration (later):** Connect the API to the YouTube overlay and synchronize notes to playback.

## Decisions to revisit later

- Which audio features and mapping rules make the most enjoyable levels?
- What preparation time is acceptable for an uncached song?
- Do we need async processing, caching, or difficulty options?
- How should timing calibration and unusual YouTube videos be handled?

The intent of this document is to align on the product, stack, boundaries, and development direction — **not** to prescribe implementation details before we've tested the core idea.
