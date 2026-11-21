# Compact audibility backend

Standalone runtime for Song focus + audibility, fixed at -40 dB relative to the
typical active song level. The original backend and snapshots remain available
for comparisons. Audio detection, candidate timestamps and lane assignment are preserved.
The compact selector removes the original four-notes-per-750-ms burst cap.

Build from the repository root:

```sh
docker build -f compact/Dockerfile -t rhythm-backend:compact .
docker run --rm -p 8080:8080 rhythm-backend:compact
```

POST `/api/v1/beatmaps` with `video_id` and `min_note_gap_seconds` (default 0.1).
The compact API exposes only this detector. Normal/Easy/Very easy use
0.1/0.25/0.45 seconds as **target spacing**, retaining the existing 120 ms
minimum attack interval and 250 ms same-lane cooldown, with no burst cap.
Target spacing changes passage capacity and crowding scores during selection;
it is not a hard gap or a filter applied to a shared finished beatmap.
Every request reruns analysis, although candidate detection itself does not
depend on difficulty. Different difficulties need not produce nested note sets.

The image includes only runtime code, its license, Python dependencies and
FFmpeg. No comparison generators, CLI, tests, snapshots, docs UI or development
dependencies are shipped. Librosa/NumPy/SciPy remain necessary to preserve the
audio calculations. Download, duration, subprocess timeout and concurrency
limits remain in place.
