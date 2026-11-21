importScripts("timing.js");
let creating;
async function engine(message) {
  if (!creating) creating = (async () => {
    const contexts = await chrome.runtime.getContexts({ contextTypes: ["OFFSCREEN_DOCUMENT"] });
    if (!contexts.length) await chrome.offscreen.createDocument({ url: "offscreen.html", reasons: ["WORKERS"], justification: "Run the beatmap request worker independently of the dismissible popup." });
  })().finally(() => { creating = null; });
  await creating;
  return chrome.runtime.sendMessage({ ...message, target: "engine" });
}
async function preferences() {
  const value = await chrome.storage.local.get({ gap: .1, autostart: false });
  const gap = value.gap === .4 ? .45 : [.1, .25, .45].includes(value.gap) ? value.gap : .1;
  if (gap !== value.gap) await chrome.storage.local.set({ gap });
  return { gap, autostart: value.autostart === true };
}
async function start(tabId, documentId) {
  const tab = await chrome.tabs.get(tabId);
  const videoId = RhythmTiming.videoIdFromUrl(tab.url);
  if (!videoId) throw new Error("Open a YouTube video first.");
  if (!documentId) await chrome.scripting.executeScript({ target: { tabId }, files: ["timing.js", "sound.js", "content.js"] });
  const token = crypto.randomUUID();
  const ready = await chrome.tabs.sendMessage(tabId, { type: "RHYTHM_PREPARE", videoId, token }, documentId ? { documentId } : {});
  if (!ready?.ok) throw new Error(ready?.error || "Video not ready.");
  const { gap } = await preferences();
  return engine({ type: "START", tabId, documentId, videoId, token, gap });
}
async function handle(message, sender) {
  if (message.type === "VIDEO_READY") {
    if (!sender.tab || sender.frameId !== 0) return;
    if ((await preferences()).autostart) return start(sender.tab.id, sender.documentId);
    return { ok: true };
  }
  if (message.type === "VIDEO_LEFT") {
    if (sender.tab && sender.frameId === 0) return engine({ type: "STOP", tabId: sender.tab.id, documentId: sender.documentId });
    return;
  }
  // Only extension pages may control other tabs or deliver generated maps.
  if (sender.tab || !sender.url?.startsWith(chrome.runtime.getURL(""))) return;
  if (message.type === "DELIVER") {
    const tab = await chrome.tabs.get(message.tabId);
    if (RhythmTiming.videoIdFromUrl(tab.url) !== message.videoId) throw new Error("Video changed.");
    return chrome.tabs.sendMessage(message.tabId, { type: "RHYTHM_START", beatmap: message.beatmap, requestToken: message.token, soundEnabled: false, hitWindowMs: 150 }, message.documentId ? { documentId: message.documentId } : {});
  }
  if (message.type === "PREFERENCES") {
    const patch = {};
    if ([.1, .25, .45].includes(message.gap)) patch.gap = message.gap;
    if (typeof message.autostart === "boolean") patch.autostart = message.autostart;
    await chrome.storage.local.set(patch);
    return { ok: true, ...await preferences() };
  }
  if (message.type === "STATE") return { ...await preferences(), ...await engine({ type: "STATE", tabId: message.tabId }) };
  if (message.type === "PLAY") return start(message.tabId);
  if (message.type === "STOP") {
    await engine({ type: "STOP", tabId: message.tabId });
    try { await chrome.tabs.sendMessage(message.tabId, { type: "RHYTHM_STOP" }); } catch { /* No overlay installed. */ }
    return { ok: true };
  }
}
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || message.target !== "background") return;
  handle(message, sender).then(value => respond(value ?? { ok: true }), error => respond({ ok: false, error: error.message }));
  return true;
});
chrome.tabs.onRemoved.addListener(tabId => { engine({ type: "FORGET", tabId }).catch(() => {}); });
