// Long requests belong to a dedicated worker, not the popup or MV3 service worker.
const worker = new Worker("generation-worker.js");
const jobs = new Map();
let active = null;
function pump() {
  if (active) return;
  const job = [...jobs.values()].find(job => job.pending && !job.started);
  if (!job) return;
  job.started = true;
  job.status = "Preparing beatmap...";
  active = job;
  worker.postMessage({ type: "START", ...job });
}
function stop(tabId, forget = false) {
  const job = jobs.get(tabId);
  if (active?.tabId === tabId) worker.postMessage({ type: "CANCEL", token: active.token });
  if (forget) jobs.delete(tabId);
  else jobs.set(tabId, { tabId, pending: false, status: "Stopped.", token: null });
}
worker.onmessage = async ({ data }) => {
  const job = active;
  if (!job || job.token !== data.token) return;
  try {
    if (jobs.get(job.tabId) !== job) return;
    if (data.error) throw new Error(data.error);
    const beatmap = RhythmTiming.validateBeatmap(data.beatmap, job.videoId);
    const result = await chrome.runtime.sendMessage({ target: "background", type: "DELIVER", ...job, beatmap });
    if (!result?.ok) throw new Error(result?.error || "Could not display overlay.");
    job.status = `${beatmap.notes.length} notes | A S D to play`;
  } catch (error) {
    job.status = error.message;
    job.error = true;
  } finally {
    job.pending = false;
    active = null;
    pump();
  }
};
worker.onerror = () => {
  for (const job of jobs.values()) if (job.pending) { job.pending = false; job.error = true; job.status = "Preparation worker failed. Reload the extension."; }
  active = null;
};
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || message.target !== "engine") return;
  if (message.type === "START") {
    stop(message.tabId);
    jobs.set(message.tabId, { tabId: message.tabId, videoId: message.videoId, documentId: message.documentId, token: message.token, gap: message.gap, pending: true, started: false, status: "Waiting for beatmap...", error: false });
    pump();
  } else if (message.type === "STOP" || message.type === "FORGET") {
    const job = jobs.get(message.tabId);
    if (!message.documentId || !job?.documentId || message.documentId === job.documentId) stop(message.tabId, message.type === "FORGET");
  }
  const job = jobs.get(message.tabId);
  respond({ ok: true, pending: job?.pending ?? false, status: job?.status ?? "Ready", error: job?.error ?? false });
});
