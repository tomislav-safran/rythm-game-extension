(() => {
  const start = document.querySelector("#start"), stop = document.querySelector("#stop");
  const status = document.querySelector("#status"), auto = document.querySelector("#autostart");
  const dots = [...document.querySelectorAll("[data-gap]")];
  let tabId, supported = false, busy = false, timer, actionError = null;
  const send = message => chrome.runtime.sendMessage({ ...message, target: "background", tabId });
  function show(text, error = false) { status.textContent = text; status.classList.toggle("error", error); }
  function select(gap) {
    dots.forEach(dot => {
      const selected = Number(dot.dataset.gap) === gap;
      dot.setAttribute("aria-checked", String(selected));
      dot.tabIndex = selected ? 0 : -1;
      if (selected) document.querySelector("#level").textContent = dot.getAttribute("aria-label").split(",")[0];
    });
  }
  function render(state) {
    start.disabled = !supported || state.pending || busy;
    if (!supported) show("Open a YouTube video first.");
    else show(state.status || "Ready", state.error === true);
  }
  async function refresh() {
    try { const state = await send({ type: "STATE" }); if (!busy && !actionError) render(state); }
    catch { show("Reload the extension to reconnect.", true); }
  }
  dots.forEach((dot, index) => {
    dot.addEventListener("click", async () => {
      const gap = Number(dot.dataset.gap);
      try { const result = await send({ type: "PREFERENCES", gap }); if (!result?.ok) throw new Error(result?.error); select(gap); }
      catch { show("Could not save difficulty.", true); }
    });
    dot.addEventListener("keydown", event => {
      const move = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
      if (!move) return;
      event.preventDefault();
      const next = dots[(index + move + dots.length) % dots.length]; next.click(); next.focus();
    });
  });
  auto.addEventListener("change", async () => {
    try {
      const result = await send({ type: "PREFERENCES", autostart: auto.checked });
      if (!result?.ok) throw new Error(result?.error);
    } catch { auto.checked = !auto.checked; show("Could not save autostart.", true); }
  });
  async function action(type) {
    actionError = null;
    busy = true; start.disabled = true;
    show(type === "PLAY" ? "Preparing beatmap..." : "Stopping...");
    try {
      const result = await send({ type });
      if (!result?.ok) throw new Error(result?.error || "Could not control overlay.");
      busy = false;
      render(result);
    } catch (error) { actionError = error.message; show(actionError, true); start.disabled = !supported; }
    finally { busy = false; }
  }
  start.addEventListener("click", () => action("PLAY"));
  stop.addEventListener("click", () => action("STOP"));
  start.disabled = true;
  (async () => {
    // Migrate the previous embedded control's saved difficulty once.
    const saved = await chrome.storage.local.get("gap");
    if (saved.gap === undefined) {
      const legacy = Number(localStorage.getItem("rhythm.difficulty"));
      const gap = legacy === .4 ? .45 : legacy === .05 ? .1 : legacy;
      if ([.1, .25, .45].includes(gap)) await send({ type: "PREFERENCES", gap });
    }
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    tabId = tab?.id;
    supported = Boolean(RhythmTiming.videoIdFromUrl(tab?.url));
    const state = await send({ type: "STATE" });
    select(state.gap); auto.checked = state.autostart;
    render(state);
    timer = setInterval(refresh, 600);
  })().catch(error => show(error.message, true));
  window.addEventListener("pagehide", () => clearInterval(timer));
})();
