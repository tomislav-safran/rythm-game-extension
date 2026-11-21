# Preserve the approved Song focus baseline

The user explicitly requested that the original `song_focus` mode remain
unchanged. New selection experiments must use separate mode identifiers.

- Preserve `rhythm_backend/song_focus.py` and original-mode behavior, including
  shared candidate detection, default tuning, timestamps, and lane assignment.
- Baseline source: `snapshots/song-focus-v1.0.zip`; checksums:
  `snapshots/song-focus-v1.0.sha256.json`. Never overwrite these backups.
- The local Docker baseline is tagged `rhythm-backend:song-focus-v1-preserved`.
- If shared code must change, isolate the baseline dependencies first. Keep
  original-versus-snapshot regression tests passing; do not update the expected
  baseline to accommodate changed behavior.
- Adaptive experiments are not established improvements until listening tests
  confirm them. Keep the original mode available for comparisons.
