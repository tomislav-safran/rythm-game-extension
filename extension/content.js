(() => {
  if (globalThis.__rhythmOverlayInstalled) return;
  globalThis.__rhythmOverlayInstalled = true;
  const timing = globalThis.RhythmTiming;
  let session = null;

  function getVideo(videoId) {
    if (timing.videoIdFromUrl(location.href) !== videoId) throw new Error("This beatmap belongs to another video.");
    const player = document.querySelector("#movie_player");
    const video = player?.querySelector("video.html5-main-video");
    if (!player || !video) throw new Error("Wait for the YouTube video to load, then try again.");
    return { player, video };
  }

  function stop() {
    if (!session) return;
    cancelAnimationFrame(session.frame);
    session.audio.dispose();
    session.host.remove();
    session = null;
  }

  function start(beatmap, soundEnabled = false) {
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
    session = { host, frame: 0, audio };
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
        const visible = timing.visibleNotes(beatmap.notes, now);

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
          const recent = visible.find(note => note.lane === lane && note.time_seconds <= now && now - note.time_seconds < .12);
          const held = visible.find(note => note.lane === lane && note.duration_seconds > 0 && note.time_seconds <= now && note.time_seconds + note.duration_seconds > now);
          circle(x, target, radius * 1.7, held || recent ? "rgba(170,240,218,.22)" : "rgba(190,230,218,.05)", "rgba(210,248,236,.5)", 1.5);
          if (held) {
            const remaining = (held.time_seconds + held.duration_seconds - now) / held.duration_seconds;
            context.beginPath();
            context.arc(x, target, radius * 2.1, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * remaining);
            context.strokeStyle = "rgba(190,255,229,.85)";
            context.lineWidth = 2;
            context.stroke();
          }
        }

        for (const note of visible) {
          const x = left + laneWidth * (note.lane + .5);
          const end = note.time_seconds + (note.duration_seconds || 0);
          const headTime = note.duration_seconds > 0 && note.time_seconds <= now ? Math.min(now, end) : note.time_seconds;
          const y = timing.noteY(headTime, now, top, target);
          const fade = end < now ? Math.max(0, 1 - (now - end) / timing.TRAIL_SECONDS) : Math.min(1, (timing.LEAD_SECONDS - (note.time_seconds - now)) / .2);
          context.globalAlpha = fade;
          if (note.duration_seconds > 0) {
            const tail = Math.max(top, timing.noteY(end, now, top, target));
            context.beginPath();
            context.moveTo(x, y);
            context.lineTo(x, tail);
            context.strokeStyle = "rgba(177,237,217,.4)";
            context.lineWidth = radius * 1.15;
            context.lineCap = "round";
            context.stroke();
            context.lineCap = "butt";
          }
          circle(x, y, radius, "rgba(177,237,217,.65)", "rgba(231,255,246,.85)");
        }
        context.globalAlpha = 1;
      }
      active.frame = requestAnimationFrame(draw);
    }
    draw();
  }

  document.addEventListener("yt-navigate-start", stop);
  window.addEventListener("pagehide", stop);
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (sender.id !== chrome.runtime.id) return;
    try {
      if (message.type === "RHYTHM_CHECK") { getVideo(message.videoId); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_START") { start(timing.validateBeatmap(message.beatmap, message.beatmap?.video_id), message.soundEnabled); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_STOP") { stop(); sendResponse({ ok: true }); }
      else if (message.type === "RHYTHM_SOUND") {
        session?.audio.setEnabled(message.enabled);
        sendResponse({ ok: true, active: Boolean(session), soundReady: session?.audio.ready ?? false });
      }
      else if (message.type === "RHYTHM_STATUS") sendResponse({ active: Boolean(session), soundEnabled: session?.audio.enabled ?? false });
    } catch (error) { sendResponse({ ok: false, error: error.message }); }
  });
})();
