/* Shared pure timing helpers: no wall-clock integration, so seeks and pauses
   always produce the same visual position for a given video.currentTime. */
(() => {
  const LEAD_SECONDS = 2;
  const TRAIL_SECONDS = 0.16;
  const MAX_HOLD_SECONDS = 2;

  function videoIdFromUrl(value) {
    try {
      const url = new URL(value);
      const id = url.searchParams.get("v");
      return url.protocol === "https:" && url.hostname === "www.youtube.com" &&
        url.pathname === "/watch" && /^[A-Za-z0-9_-]{11}$/.test(id ?? "") ? id : null;
    } catch { return null; }
  }

  function validateBeatmap(data, videoId) {
    if (!data || data.video_id !== videoId || !Number.isFinite(data.duration_seconds) ||
        data.duration_seconds <= 0 || !Array.isArray(data.notes)) {
      throw new Error("The backend returned an invalid beatmap.");
    }
    let previous = -Infinity;
    for (const note of data.notes) {
      if (!note || !Number.isFinite(note.time_seconds) || note.time_seconds < 0 ||
          note.time_seconds >= data.duration_seconds || note.time_seconds < previous ||
          !Number.isInteger(note.lane) || note.lane < 0 || note.lane > 2) {
        throw new Error("The backend returned invalid notes.");
      }
      previous = note.time_seconds;
      if (note.duration_seconds != null && (!Number.isFinite(note.duration_seconds) || note.duration_seconds <= 0 || note.duration_seconds > MAX_HOLD_SECONDS || note.time_seconds + note.duration_seconds > data.duration_seconds + 1e-6)) {
        throw new Error("The backend returned an invalid hold note.");
      }
    }
    return data;
  }

  function lowerBound(notes, time) {
    let low = 0, high = notes.length;
    while (low < high) {
      const middle = (low + high) >>> 1;
      if (notes[middle].time_seconds < time) low = middle + 1;
      else high = middle;
    }
    return low;
  }

  function visibleNotes(notes, currentTime) {
    const first = lowerBound(notes, currentTime - MAX_HOLD_SECONDS - TRAIL_SECONDS);
    const last = lowerBound(notes, currentTime + LEAD_SECONDS);
    return notes.slice(first, last).filter(note => note.time_seconds + (note.duration_seconds || 0) >= currentTime - TRAIL_SECONDS);
  }

  function noteY(noteTime, currentTime, top, target) {
    return target - ((noteTime - currentTime) / LEAD_SECONDS) * (target - top);
  }

  const api = { LEAD_SECONDS, TRAIL_SECONDS, MAX_HOLD_SECONDS, videoIdFromUrl, validateBeatmap, lowerBound, visibleNotes, noteY };
  globalThis.RhythmTiming = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
