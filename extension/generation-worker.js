let current;
self.onmessage = async ({ data }) => {
  if (data.type === "CANCEL") { if (current?.token === data.token) current.controller.abort("cancelled"); return; }
  if (data.type !== "START") return;
  const controller = new AbortController();
  current = { token: data.token, controller };
  const timeout = setTimeout(() => controller.abort("timeout"), 370000);
  try {
    let response;
    // A cancelled server request can still occupy its single processing slot.
    do {
      response = await fetch("http://localhost:8080/api/v1/beatmaps", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ video_id: data.videoId, min_note_gap_seconds: data.gap }), signal: controller.signal,
      });
      if (response.status === 503) {
        await response.text();
        await new Promise(resolve => setTimeout(resolve, 2000));
        controller.signal.throwIfAborted();
      }
    } while (response.status === 503);
    const beatmap = await response.json();
    if (!response.ok) throw new Error(beatmap.error?.message || `Backend returned HTTP ${response.status}.`);
    controller.signal.throwIfAborted();
    self.postMessage({ token: data.token, beatmap });
  } catch (error) {
    self.postMessage({ token: data.token, error: controller.signal.aborted ? (controller.signal.reason === "timeout" ? "Preparation timed out." : "Stopped.") : error instanceof TypeError ? "Start the compact backend on localhost:8080." : error.message });
  } finally { clearTimeout(timeout); current = null; }
};
