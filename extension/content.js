(() => {
  if (globalThis.__rhythmOverlayInstalled) return;
  globalThis.__rhythmOverlayInstalled = true;
  const timing = globalThis.RhythmTiming;
  let session = null;
  let requestToken = null;
  let announcedVideo = null;
  const notify = type => {
    try { chrome.runtime.sendMessage({ target: "background", type }).catch(() => {}); } catch { /* Extension reloaded. */ }
  };
  function announceVideo() {
    const id = timing.videoIdFromUrl(location.href);
    if (!id || id === announcedVideo || !document.querySelector("#movie_player video.html5-main-video")) return;
    announcedVideo = id;
    notify("VIDEO_READY");
  }
  document.addEventListener("yt-navigate-finish", announceVideo);
  document.addEventListener("loadedmetadata", announceVideo, true);
  announceVideo();

  function getVideo(videoId) {
    if (timing.videoIdFromUrl(location.href) !== videoId) throw new Error("This beatmap belongs to another video.");
    const player = document.querySelector("#movie_player");
    const video = player?.querySelector("video.html5-main-video");
    if (!player || !video) throw new Error("Wait for the YouTube video to load, then try again.");
    return { player, video };
  }

  function stop() {
    requestToken = null;
    if (!session) return;
    cancelAnimationFrame(session.frame);
    session.cleanup();
    session.audio.dispose();
    session.host.remove();
    session = null;
  }

  function start(beatmap, soundEnabled = false, windowMs = 150) {
    const { player, video } = getVideo(beatmap.video_id);
    stop();
    const host = document.createElement("div");
    host.id = "rhythm-overlay";
    // Inside the YouTube player so native fullscreen includes the overlay.
    host.style.cssText = "position:absolute;inset:0;z-index:20;pointer-events:none;overflow:hidden;";
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        :host { all: initial; }
        .surface { position:absolute; inset:0; background:rgba(6,13,18,.22); }
        canvas { position:absolute; inset:0; width:100%; height:100%; }
        .label { position:absolute; top:20px; left:22px; color:rgba(227,246,239,.65); font:10px system-ui,sans-serif; letter-spacing:.22em; }
        button { position:absolute; top:12px; right:12px; pointer-events:auto; width:30px; height:30px; padding:0; border:1px solid rgba(225,246,238,.2); border-radius:50%; color:rgba(240,255,248,.8); background:rgba(10,20,24,.35); cursor:pointer; font:20px system-ui,sans-serif; }
        button:hover, button:focus-visible { background:rgba(70,110,100,.7); outline:1px solid white; }
        .unlock { right:52px; width:auto; border-radius:15px; padding:0 12px; font-size:11px; }
        [hidden] { display:none !important; }
      </style>
      <div class="surface"></div>
      <canvas aria-hidden="true"></canvas>
      <span class="label">RHYTHM</span>
      <button class="unlock" type="button" hidden>Enable clicks</button>
      <button type="button" aria-label="Close rhythm overlay" title="Close overlay">×</button>
    `;
    const canvas = shadow.querySelector("canvas");
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Canvas rendering is unavailable in this browser.");
    shadow.querySelector("button[aria-label]").addEventListener("click", (event) => { event.stopPropagation(); stop(); });
    player.append(host);
    const isAd = () => player.classList.contains("ad-showing") || player.classList.contains("ad-interrupting");
    const unlock = shadow.querySelector(".unlock");
    const audio = new globalThis.RhythmNoteAudio(video, beatmap.notes, {
      isAd,
      onState: (enabled, ready) => { unlock.hidden = !enabled || ready; },
    });
    unlock.addEventListener("click", event => { event.stopPropagation(); audio.unlock(); });
    const game = timing.createGameplay(beatmap.notes, windowMs);
    game.reset(video.currentTime);
    const presses = [-Infinity, -Infinity, -Infinity];
    const hits = [-Infinity, -Infinity, -Infinity];
    const held = new Set();
    const abort = new AbortController();
    const listen = (target, name, fn, capture = false) => target.addEventListener(name, fn, { capture, signal: abort.signal });
    const reset = () => { game.reset(video.currentTime); held.clear(); presses.fill(-Infinity); hits.fill(-Infinity); };
    const editable = event => event.composedPath().some(node => node instanceof Element &&
      (node.matches("input,textarea,select,[role=textbox]") || node.isContentEditable));
    listen(window, "keydown", event => {
      const lane = ["KeyA", "KeyS", "KeyD"].indexOf(event.code);
      if (lane < 0 || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey || editable(event) || isAd()) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if (event.repeat || held.has(event.code)) return;
      held.add(event.code);
      presses[lane] = performance.now();
      if (!video.paused && !video.ended && !video.seeking && game.hit(lane, video.currentTime) >= 0) hits[lane] = performance.now();
    }, true);
    listen(window, "keyup", event => { held.delete(event.code); }, true);
    listen(window, "blur", () => held.clear());
    listen(video, "seeking", reset);
    listen(video, "seeked", reset);
    session = { host, frame: 0, audio, game, cleanup: () => abort.abort() };
    audio.setEnabled(soundEnabled);
    const active = session;

    function circle(x, y, radius, fill, stroke, lineWidth = 1) {
      context.beginPath();
      context.arc(x, y, radius, 0, Math.PI * 2);
      context.fillStyle = fill;
      context.fill();
      context.strokeStyle = stroke;
      context.lineWidth = lineWidth;
      context.stroke();
    }

    function draw() {
      if (session !== active) return;
      if (!host.isConnected || !video.isConnected || timing.videoIdFromUrl(location.href) !== beatmap.video_id) {
        stop();
        return;
      }
      // Ads have their own playback timeline; never animate against ad time.
      const isAd = player.classList.contains("ad-showing") || player.classList.contains("ad-interrupting");
      host.style.visibility = isAd ? "hidden" : "visible";
      if (!isAd) {
        // Match the actual displayed video rectangle (including theater mode).
        const bounds = video.getBoundingClientRect();
        const parent = player.getBoundingClientRect();
        host.style.left = `${bounds.left - parent.left}px`;
        host.style.top = `${bounds.top - parent.top}px`;
        host.style.width = `${bounds.width}px`;
        host.style.height = `${bounds.height}px`;
        host.style.right = "auto";
        host.style.bottom = "auto";
        const width = bounds.width, height = bounds.height;
        const ratio = Math.min(devicePixelRatio || 1, 2);
        const pixelWidth = Math.max(1, Math.round(width * ratio));
        const pixelHeight = Math.max(1, Math.round(height * ratio));
        if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
          canvas.width = pixelWidth;
          canvas.height = pixelHeight;
        }
        context.setTransform(ratio, 0, 0, ratio, 0, 0);
        context.clearRect(0, 0, width, height);
        const trackWidth = Math.min(width * .56, 360);
        const laneWidth = trackWidth / 3;
        const left = (width - trackWidth) / 2;
        const top = height * .05;
        const target = height * .80;
        const radius = Math.max(5, Math.min(12, laneWidth * .12));
        const now = video.currentTime;
        game.advance(now);
        const first = timing.lowerBound(beatmap.notes, now - game.tolerance - timing.TRAIL_SECONDS);
        const last = timing.lowerBound(beatmap.notes, now + timing.LEAD_SECONDS);
        const effectNow = performance.now();

        for (let lane = 0; lane < 3; lane++) {
          const x = left + laneWidth * (lane + .5);
          const gradient = context.createLinearGradient(0, top, 0, target);
          gradient.addColorStop(0, "rgba(190,235,220,0)");
          gradient.addColorStop(1, "rgba(190,235,220,.25)");
          context.strokeStyle = gradient;
          context.lineWidth = 1;
          context.beginPath();
          context.moveTo(x, top);
          context.lineTo(x, target);
          context.stroke();
          const press = Math.max(0, 1 - (effectNow - presses[lane]) / 160);
          const hit = Math.max(0, 1 - (effectNow - hits[lane]) / 420);
          context.shadowColor = "rgba(115,239,166,.8)";
          context.shadowBlur = hit * 22;
          circle(x, target, radius * 1.7, `rgba(170,240,218,${.05 + press * .17 + hit * .12})`, hit ? `rgba(135,247,177,${.5 + hit * .5})` : "rgba(210,248,236,.5)", 1.5);
          context.shadowBlur = 0;
          if (hit > 0) circle(x, target, radius * 1.7 * (1 + (1 - hit) * .85), "transparent", `rgba(135,247,177,${hit * .7})`, 1.5);
          context.font = "10px system-ui, sans-serif";
          context.textAlign = "center";
          context.fillStyle = "rgba(210,248,236,.45)";
          context.fillText(["A", "S", "D"][lane], x, target + radius * 1.7 + 19);
        }

        for (let i = first; i < last; i++) {
          const note = beatmap.notes[i];
          const state = game.judged.get(i);
          if (state === "hit" || state === "skipped") continue;
          const x = left + laneWidth * (note.lane + .5);
          const y = timing.noteY(note.time_seconds, now, top, target);
          const fade = now > note.time_seconds + game.tolerance ? Math.max(0, 1 - (now - note.time_seconds - game.tolerance) / timing.TRAIL_SECONDS) : Math.min(1, (timing.LEAD_SECONDS - (note.time_seconds - now)) / .2);
          context.globalAlpha = fade;
          circle(x, y, radius, state === "miss" ? "rgba(239,125,127,.7)" : "rgba(177,237,217,.65)", state === "miss" ? "rgba(255,181,181,.9)" : "rgba(231,255,246,.85)");
        }
        context.globalAlpha = 1;
      }
      active.frame = requestAnimationFrame(draw);
    }
    draw();
  }

  document.addEventListener("yt-navigate-start", () => { stop(); announcedVideo = null; notify("VIDEO_LEFT"); });
  window.addEventListener("pagehide", () => { stop(); notify("VIDEO_LEFT"); });
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (sender.id !== chrome.runtime.id) return;
    try {
      if (message.type === "RHYTHM_PREPARE") { getVideo(message.videoId); requestToken = message.token; sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_CHECK") { getVideo(message.videoId); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_START") { if (message.requestToken && message.requestToken !== requestToken) throw new Error("Preparation cancelled or video changed."); start(timing.validateBeatmap(message.beatmap, message.beatmap?.video_id), message.soundEnabled, message.hitWindowMs); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_TIMING") { session?.game.setWindow(message.hitWindowMs); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_STOP") { stop(); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_SOUND") {
        session?.audio.setEnabled(message.enabled);
        sendResponse({ ok: true, active: Boolean(session), soundReady: session?.audio.ready ?? false });
      }
      else if (message.type === "RHYTHM_STATUS") sendResponse({ active: Boolean(session), soundEnabled: session?.audio.enabled ?? false, hitWindowMs: session ? session.game.tolerance * 1000 : undefined });
    } catch (error) { sendResponse({ ok: false, error: error.message }); }
  });
})();
