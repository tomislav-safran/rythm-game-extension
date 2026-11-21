/* Shared pure timing helpers: no wall-clock integration, so seeks and pauses
   always produce the same visual position for a given video.currentTime. */
(() => {
  const LEAD_SECONDS = 2;
  const TRAIL_SECONDS = 0.16;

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
    const first = lowerBound(notes, currentTime - TRAIL_SECONDS);
    const last = lowerBound(notes, currentTime + LEAD_SECONDS);
    return notes.slice(first, last);
  }

  function noteY(noteTime, currentTime, top, target) {
    return target - ((noteTime - currentTime) / LEAD_SECONDS) * (target - top);
  }

  function hitWindow(value) {
    return Number.isFinite(value) ? Math.max(30, Math.min(300, value)) : 150;
  }

  function createGameplay(notes, windowMs) {
    const judged = new Map();
    let tolerance = hitWindow(windowMs) / 1000;
    function reset(now) {
      judged.clear();
      for (let i = 0; i < lowerBound(notes, now - tolerance); i++) judged.set(i, "skipped");
    }
    function advance(now) {
      for (let i = lowerBound(notes, now - tolerance - TRAIL_SECONDS); i < notes.length && notes[i].time_seconds < now - tolerance - 1e-9; i++) {
        if (!judged.has(i)) judged.set(i, "miss");
      }
    }
    function hit(lane, now) {
      advance(now);
      let best = -1, distance = Infinity;
      for (let i = lowerBound(notes, now - tolerance - 1e-9); i < notes.length && notes[i].time_seconds <= now + tolerance + 1e-9; i++) {
        const delta = Math.abs(notes[i].time_seconds - now);
        if (notes[i].lane === lane && !judged.has(i) && delta < distance) { best = i; distance = delta; }
      }
      if (best >= 0) judged.set(best, "hit");
      return best;
    }
    return { judged, reset, advance, hit, get tolerance() { return tolerance; },
      setWindow(value) { tolerance = hitWindow(value) / 1000; } };
  }

  const api = { LEAD_SECONDS, TRAIL_SECONDS, videoIdFromUrl, validateBeatmap, lowerBound, visibleNotes, noteY, hitWindow, createGameplay };
  globalThis.RhythmTiming = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
