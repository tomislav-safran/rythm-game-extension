/* Backend requests run in this persistent extension page, never in YouTube's
   page context. Host permissions allow access to the local backend. */
(() => {
  const tabId = Number(new URL(location.href).searchParams.get("tab"));
  const start = document.querySelector("#start");
  const stop = document.querySelector("#stop");
  const status = document.querySelector("#status");
  const gap = document.querySelector("#gap");
  const gapValue = document.querySelector("#gap-value");
  const mode = document.querySelector("#mode");
  const sound = document.querySelector("#sound");
  let pending = null;
  let hasMap = false;
  const tuningFields = document.querySelector("#tuning-fields");
  const tuningInputs = {
    melodic_detail: document.querySelector("#melodic-detail"),
    rhythm_consistency: document.querySelector("#rhythm-consistency"),
    intensity_response: document.querySelector("#intensity-response"),
    beat_grid_influence: document.querySelector("#beat-grid-influence"),
    audibility_threshold: document.querySelector("#audibility-threshold"),
  };
  try {
    const saved = JSON.parse(localStorage.getItem("rhythm.classicTuning") || "{}");
    for (const [key, input] of Object.entries(tuningInputs)) {
      if (typeof saved?.[key] === "number" && Number.isFinite(saved[key]) && saved[key] >= 0 && saved[key] <= 2) input.value = String(saved[key]);
    }
  } catch { /* Keep baseline tuning when storage is unavailable or invalid. */ }
  function readTuning() {
    return Object.fromEntries(Object.entries(tuningInputs).map(([key, input]) => [key, Number(input.value)]));
  }
  function updateTuning() {
    for (const input of Object.values(tuningInputs)) {
      const audibility = input.id === "audibility-threshold";
      const value = Number(input.value);
      const text = audibility ? (value === 0 ? "Off" : `${(-60 + 20 * value).toFixed(0)} dB`) : `${value.toFixed(2)}×`;
      document.querySelector(`#${input.id}-value`).value = text;
      input.setAttribute("aria-valuetext", audibility ? (value === 0 ? "Off" : `${text} relative to typical song level`) : `${value.toFixed(2)} times baseline`);
    }
  }
  function saveTuning() {
    updateTuning();
    try { localStorage.setItem("rhythm.classicTuning", JSON.stringify(readTuning())); } catch { /* Optional persistence. */ }
    if (hasMap) show("Tuning changed. Click Recalculate overlay to apply.");
  }
  for (const input of Object.values(tuningInputs)) input.addEventListener("input", saveTuning);
  document.querySelector("#reset-tuning").addEventListener("click", () => {
    for (const input of Object.values(tuningInputs)) input.value = input.defaultValue;
    saveTuning();
  });
  updateTuning();

  try {
    const saved = Number(localStorage.getItem("rhythm.minNoteGap"));
    if (Number.isFinite(saved) && saved >= 0.1 && saved <= 1) gap.value = String(saved);
    const savedMode = localStorage.getItem("rhythm.selectionMode");
    if (["mixed", "expressive", "melody", "melody_only", "phrases", "classic", "spacing"].includes(savedMode)) mode.value = savedMode;
    else if (savedMode === "musical") localStorage.setItem("rhythm.selectionMode", "mixed");
    sound.checked = localStorage.getItem("rhythm.noteClicks") === "true";
  } catch { /* The slider still works if local storage is unavailable. */ }

  function updateGap() {
    document.querySelector("#classic-tuning").hidden = mode.value !== "classic";
    gapValue.value = `${Number(gap.value).toFixed(2)} s`;
    gap.setAttribute("aria-valuetext", `${Number(gap.value).toFixed(2)} seconds`);
    document.querySelector("#gap-label").textContent = mode.value === "spacing" ? "Minimum note gap" : "Target spacing";
    const hints = {
      spacing: "A hard gap between notes. Recalculate to apply.",
      mixed: "The baseline rhythm with random available lanes.",
      expressive: "The same rhythm, with similar-sound lanes.",
      melody: "Adds pitched changes alongside rhythm, with similar-sound lanes. May take longer.",
      melody_only: "Pitched changes only, with similar-sound lanes. Quiet sections may have no notes.",
      phrases: "Mixed accents detection and density, with coherent runs. Fixed sound groups set the lanes across the song.",
      classic: "Balances sound ranges and reuses recurring rhythms. A fresh generator; recalculate to compare.",
    };
    document.querySelector("#gap-hint").textContent = hints[mode.value];
  }
  updateGap();
  gap.addEventListener("input", () => {
    updateGap();
    try { localStorage.setItem("rhythm.minNoteGap", gap.value); } catch { /* Optional persistence. */ }
    if (hasMap) show("Gap changed. Click Recalculate overlay to apply it.");
  });
  mode.addEventListener("change", () => {
    updateGap();
    try { localStorage.setItem("rhythm.selectionMode", mode.value); } catch { /* Optional persistence. */ }
    if (hasMap) show("Selection changed. Click Recalculate overlay to compare.");
  });
  sound.addEventListener("change", async () => {
    try { localStorage.setItem("rhythm.noteClicks", String(sound.checked)); } catch { /* Optional persistence. */ }
    try {
      const result = await chrome.tabs.sendMessage(tabId, { type: "RHYTHM_SOUND", enabled: sound.checked });
      if (sound.checked && result?.active && !result.soundReady) show("Clicks enabled. If silent, click Enable clicks on the video.");
    } catch { /* The preference is sent when the next overlay starts. */ }
  });

  function show(message, error = false) {
    status.textContent = message;
    status.classList.toggle("error", error);
  }

  async function inject() {
    await chrome.scripting.executeScript({ target: { tabId }, files: ["timing.js", "sound.js", "content.js"] });
  }

  start.addEventListener("click", async () => {
    if (pending) return;
    const controller = new AbortController();
    pending = controller;
    start.disabled = true;
    gap.disabled = true;
    mode.disabled = true;
    tuningFields.disabled = true;
    start.textContent = "Preparing…";
    stop.hidden = false;
    stop.textContent = "Cancel";
    const timeout = setTimeout(() => controller.abort("timeout"), 370_000);
    try {
      const tab = await chrome.tabs.get(tabId);
      const videoId = RhythmTiming.videoIdFromUrl(tab.url);
      if (!videoId) throw new Error("Open a YouTube watch page, then click the extension on that tab.");
      await inject();
      const ready = await chrome.tabs.sendMessage(tabId, { type: "RHYTHM_CHECK", videoId });
      if (!ready?.ok) throw new Error(ready?.error || "The YouTube video is not ready yet.");
      show("Preparing your beatmap. This can take a few minutes. Keep this window open; you can return to the video.");
      const response = await fetch("http://localhost:8080/api/v1/beatmaps", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ video_id: videoId, min_note_gap_seconds: Number(gap.value), selection_mode: mode.value,
          ...(mode.value === "classic" ? { classic_tuning: readTuning() } : {}) }),
        signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error?.message || `The backend returned HTTP ${response.status}.`);
      const beatmap = RhythmTiming.validateBeatmap(data, videoId);
      // YouTube can navigate without reloading the tab while analysis runs.
      const current = await chrome.tabs.get(tabId);
      if (RhythmTiming.videoIdFromUrl(current.url) !== videoId) {
        throw new Error("The video changed while preparing. Start again for the new video.");
      }
      controller.signal.throwIfAborted();
      const result = await chrome.tabs.sendMessage(tabId, { type: "RHYTHM_START", beatmap, soundEnabled: sound.checked });
      if (!result?.ok) throw new Error(result?.error || "Could not display the overlay. Try again.");
      hasMap = true;
      show(beatmap.notes.length ? `Ready. ${beatmap.notes.length} notes · ${Number(gap.value).toFixed(2)} s ${mode.value === "spacing" ? "minimum gap" : "target spacing"}. Seek to the beginning to replay.` : "Ready. This audio has no detected notes.");
      stop.textContent = "Stop overlay";
    } catch (error) {
      if (controller.signal.aborted) {
        show(controller.signal.reason === "timeout" ? "Processing timed out. Try again." : "Preparation cancelled.", controller.signal.reason === "timeout");
      } else {
        show(error instanceof TypeError ? "Cannot reach the backend. Start it on localhost:8080 and try again." : error.message, true);
      }
      stop.hidden = true;
    } finally {
      clearTimeout(timeout);
      pending = null;
      start.disabled = false;
      gap.disabled = false;
      mode.disabled = false;
      tuningFields.disabled = false;
      start.textContent = hasMap ? "Recalculate overlay" : "Start overlay";
    }
  });

  stop.addEventListener("click", async () => {
    pending?.abort("cancelled");
    try { await chrome.tabs.sendMessage(tabId, { type: "RHYTHM_STOP" }); } catch { /* Tab may be closed. */ }
    stop.hidden = true;
    if (!pending) show("Overlay stopped.");
  });

  // Closing after preparation keeps the overlay running. Closing while fetching
  // cancels delivery; the synchronous server may finish its in-flight work.
  window.addEventListener("pagehide", () => pending?.abort("cancelled"));

  chrome.tabs.get(tabId).then(async (tab) => {
    if (!RhythmTiming.videoIdFromUrl(tab.url)) {
      start.disabled = true;
      show("Open a YouTube watch page, then click the extension on that tab.");
      return;
    }
    show("Ready to prepare this video. The video keeps playing while we prepare.");
    try {
      await inject();
      const state = await chrome.tabs.sendMessage(tabId, { type: "RHYTHM_STATUS" });
      stop.hidden = !state?.active;
      hasMap = Boolean(state?.active);
      if (hasMap) sound.checked = Boolean(state.soundEnabled);
      start.textContent = hasMap ? "Recalculate overlay" : "Start overlay";
    } catch { /* Start will report injection errors with context. */ }
  }).catch(() => {
    start.disabled = true;
    show("The video tab is closed. Open the extension from a YouTube video.", true);
  });
})();
