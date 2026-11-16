// Optional browser smoke check: npm install --prefix .browser-check --no-save playwright
// Uses installed Chrome and mocked Chrome messaging/YouTube markup, not your tabs.
const { chromium } = require("../../.browser-check/node_modules/playwright");
const assert = require("node:assert/strict");
const path = require("node:path");

(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("https://www.youtube.com/**", route => route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><style>
        body{margin:0;background:#111;color:#ddd;font:16px system-ui}
        #movie_player{position:relative;width:960px;height:540px;margin:60px auto;background:linear-gradient(145deg,#395c66,#3b2f50 55%,#80644b);}
        video{position:absolute;width:100%;height:100%;inset:0}
        p{position:absolute;left:34px;bottom:30px;color:#ffffff88;font-size:22px;letter-spacing:3px}
      </style><div id="movie_player"><p>VIDEO REMAINS VISIBLE</p><video class="html5-main-video"></video></div>`,
    }));
    await page.goto("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    await page.evaluate(() => {
      const listeners = [];
      globalThis.chrome = { runtime: { id: "smoke", onMessage: { addListener: callback => listeners.push(callback) } } };
      globalThis.sendRhythm = message => new Promise(resolve => {
        for (const listener of listeners) listener(message, { id: "smoke" }, resolve);
      });
      document.querySelector("video").currentTime = 9;
    });
    for (const file of ["timing.js", "sound.js", "content.js", "content.js"]) {
      await page.addScriptTag({ path: path.resolve(__dirname, "..", file) });
    }
    const beatmap = {
      video_id: "dQw4w9WgXcQ", duration_seconds: 60,
      notes: [{ time_seconds: 10, lane: 0 }, { time_seconds: 10.7, lane: 1 }, { time_seconds: 11.4, lane: 2 }],
    };
    assert.deepEqual(await page.evaluate(beatmap => sendRhythm({ type: "RHYTHM_START", beatmap }), beatmap), { ok: true });
    await page.waitForTimeout(80);
    assert.equal(await page.locator("#rhythm-overlay").count(), 1);
    await page.screenshot({ path: ".browser-check/overlay-preview.png" });
    const original = await page.locator("#rhythm-overlay").boundingBox();
    assert.equal(original.width, 960);
    await page.evaluate(() => document.querySelector("#movie_player").requestFullscreen());
    await page.waitForTimeout(40);
    assert.equal(await page.locator("#rhythm-overlay").isVisible(), true);
    await page.evaluate(() => document.exitFullscreen());
    await page.waitForTimeout(40);
    // A paused frame is stable. Seeking moves the note to its target without
    // requiring a playback event, wall-clock tick, or a new backend request.
    const centers = () => page.evaluate(() => {
      const canvas = document.querySelector("#rhythm-overlay").shadowRoot.querySelector("canvas");
      // Measure solid note centers; antialiased edge pixels may vary when
      // Chrome moves a repeatedly-read canvas from GPU to software rendering.
      const rgba = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
      const width = canvas.width, height = canvas.height;
      const track = Math.min(width * .56, 360);
      return [0, 1, 2].map(lane => {
        const x = Math.round((width - track) / 2 + track / 3 * (lane + .5));
        let sum = 0, count = 0;
        for (let y = 0; y < height; y++) {
          if (rgba[(y * width + x) * 4 + 3] > 150) { sum += y; count++; }
        }
        return count ? sum / count : null;
      });
    });
    const closeCenters = (actual, expected) => actual.every((value, index) =>
      value === null ? expected[index] === null : expected[index] !== null && Math.abs(value - expected[index]) < 1);
    const paused = await centers();
    await page.waitForTimeout(40);
    assert.ok(closeCenters(await centers(), paused));

    await page.evaluate(() => { document.querySelector("video").currentTime = 10; });
    await page.waitForTimeout(40);
    assert.ok(!closeCenters(await centers(), paused));
    await page.evaluate(() => { document.querySelector("video").currentTime = 9; });
    await page.waitForTimeout(40);
    assert.ok(closeCenters(await centers(), paused));

    await page.evaluate(() => { document.querySelector("#movie_player").style.width = "720px"; });
    await page.waitForTimeout(40);
    assert.equal((await page.locator("#rhythm-overlay").boundingBox()).width, 720);
    await page.evaluate(() => document.querySelector("#movie_player").classList.add("ad-showing"));
    await page.waitForTimeout(40);
    assert.equal(await page.locator("#rhythm-overlay").isVisible(), false);
    await page.evaluate(() => document.querySelector("#movie_player").classList.remove("ad-showing"));
    await page.waitForTimeout(40);
    await page.locator("#rhythm-overlay button[aria-label]").click();
    assert.equal(await page.locator("#rhythm-overlay").count(), 0);
    await page.evaluate(beatmap => sendRhythm({ type: "RHYTHM_START", beatmap }), beatmap);
    await page.evaluate(() => {
      history.pushState({}, "", "/watch?v=aaaaaaaaaaa");
      document.dispatchEvent(new Event("yt-navigate-start"));
    });
    assert.equal(await page.locator("#rhythm-overlay").count(), 0);
    const stale = await page.evaluate(beatmap => sendRhythm({ type: "RHYTHM_START", beatmap }), beatmap);
    assert.equal(stale.ok, false);

    // Exercise the real control page with mocked Chrome tab APIs and HTTP
    // responses, bridging its messages to the browser-rendered content script.
    await page.evaluate(() => history.pushState({}, "", "/watch?v=dQw4w9WgXcQ"));
    const fs = require("node:fs");
    const control = await browser.newPage({ viewport: { width: 340, height: 690 } });
    control.on("pageerror", error => errors.push(error.message));
    await control.exposeFunction("mockTab", () => ({ id: 1, url: page.url() }));
    await control.exposeFunction("mockSend", message => page.evaluate(message => sendRhythm(message), message));
    await control.addInitScript(() => {
      globalThis.chrome = {
        tabs: { get: () => mockTab(), sendMessage: (_tab, message) => mockSend(message) },
        scripting: { executeScript: async () => [] },
      };
    });
    await control.route("http://rhythm.test/**", route => {
      const file = path.basename(new URL(route.request().url()).pathname);
      if (!["control.html", "control.js", "control.css", "timing.js"].includes(file)) return route.abort();
      return route.fulfill({
        contentType: file.endsWith(".html") ? "text/html" : file.endsWith(".css") ? "text/css" : "text/javascript",
        body: fs.readFileSync(path.resolve(__dirname, "..", file)),
      });
    });
    let outcome = "success";
    let expectedGap = 0.3;
    let expectedMode = "mixed";
    let expectedTuning = { melodic_detail: 1, rhythm_consistency: 1, intensity_response: 1, beat_grid_influence: 1, audibility_threshold: 0 };
    const requestedGaps = [];
    await control.route("http://localhost:8080/api/v1/beatmaps", async route => {
      const headers = { "access-control-allow-origin": "*", "access-control-allow-methods": "POST, OPTIONS", "access-control-allow-headers": "Content-Type" };
      if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers });
      assert.deepEqual(route.request().postDataJSON(), { video_id: beatmap.video_id, min_note_gap_seconds: expectedGap, selection_mode: expectedMode,
        ...(expectedMode === "classic" ? { classic_tuning: expectedTuning } : {}) });
      if (expectedMode === "classic") assert.equal(await control.locator("#melodic-detail").isDisabled(), true);
      requestedGaps.push(expectedGap);
      if (outcome === "network") return route.abort();
      if (outcome === "stale") await page.evaluate(() => history.pushState({}, "", "/watch?v=aaaaaaaaaaa"));
      return route.fulfill({
        status: outcome === "busy" ? 503 : 200, headers, contentType: "application/json",
        body: JSON.stringify(outcome === "busy" ? { error: { message: "The server is processing another video. Retry shortly." } } : beatmap),
      });
    });
    await control.goto("http://rhythm.test/control.html?tab=1");
    await control.waitForFunction(() => document.querySelector("#status").textContent.startsWith("Ready to prepare"));
    await control.evaluate(() => localStorage.setItem("rhythm.selectionMode", "musical"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#status").textContent.startsWith("Ready to prepare"));
    assert.equal(await control.locator("#mode").inputValue(), "mixed");
    assert.equal(await control.evaluate(() => localStorage.getItem("rhythm.selectionMode")), "mixed");
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.startsWith("Ready. 3 notes"));
    assert.equal(await page.locator("#rhythm-overlay").count(), 1);
    await control.screenshot({ path: ".browser-check/control-preview.png" });
    assert.equal(await control.locator("#sound").isChecked(), false);
    await control.locator("#sound").check();
    assert.equal((await page.evaluate(() => sendRhythm({ type: "RHYTHM_STATUS" }))).soundEnabled, true);
    await control.locator("#sound").uncheck();
    assert.equal((await page.evaluate(() => sendRhythm({ type: "RHYTHM_STATUS" }))).soundEnabled, false);
    assert.equal(await control.locator("#start").textContent(), "Recalculate overlay");
    expectedGap = 0.15;
    await control.locator("#gap").fill("0.15");
    assert.equal(await control.locator("#gap-value").textContent(), "0.15 s");
    assert.deepEqual(requestedGaps, [0.3]); // Adjusting alone must not fetch.
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.includes("0.15 s target spacing"));
    assert.deepEqual(requestedGaps, [0.3, 0.15]);
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#gap").value === "0.15");
    assert.equal(await control.locator("#gap-value").textContent(), "0.15 s");
    expectedMode = "expressive";
    await control.locator("#mode").selectOption("expressive");
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.includes("0.15 s target spacing"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#mode").value === "expressive");
    expectedMode = "melody";
    await control.locator("#mode").selectOption("melody");
    assert.match(await control.locator("#gap-hint").textContent(), /pitched changes/);
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.includes("0.15 s target spacing"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#mode").value === "melody");
    expectedMode = "melody_only";
    await control.locator("#mode").selectOption("melody_only");
    assert.match(await control.locator("#gap-hint").textContent(), /Pitched changes only/);
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.includes("0.15 s target spacing"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#mode").value === "melody_only");
    expectedMode = "phrases";
    await control.locator("#mode").selectOption("phrases");
    assert.match(await control.locator("#gap-hint").textContent(), /Fixed sound groups/);
    assert.match(await control.locator("#gap-hint").textContent(), /Mixed accents detection and density/);
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.includes("0.15 s target spacing"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#mode").value === "phrases");
    expectedMode = "classic";
    await control.locator("#mode").selectOption("classic");
    assert.match(await control.locator("#gap-hint").textContent(), /recurring rhythms/);
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.includes("0.15 s target spacing"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#mode").value === "classic");
    await control.locator("#classic-tuning summary").click();
    const requestsBeforeTuning = requestedGaps.length;
    await control.locator("#melodic-detail").fill("1.75");
    await control.locator("#rhythm-consistency").fill("0");
    await control.locator("#intensity-response").fill("2");
    await control.locator("#beat-grid-influence").fill("0");
    await control.locator("#audibility-threshold").fill("1");
    assert.equal(await control.locator("#audibility-threshold-value").textContent(), "-40 dB");
    assert.equal(await control.locator("#melodic-detail-value").textContent(), "1.75×");
    assert.equal(requestedGaps.length, requestsBeforeTuning);
    expectedTuning = { melodic_detail: 1.75, rhythm_consistency: 0, intensity_response: 2, beat_grid_influence: 0, audibility_threshold: 1 };
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.startsWith("Ready. 3 notes"));
    await control.reload();
    await control.waitForFunction(() => document.querySelector("#melodic-detail").value === "1.75");
    assert.equal(await control.locator("#rhythm-consistency").inputValue(), "0");
    assert.equal(await control.locator("#intensity-response").inputValue(), "2");
    assert.equal(await control.locator("#beat-grid-influence").inputValue(), "0");
    assert.equal(await control.locator("#audibility-threshold").inputValue(), "1");
    await control.locator("#classic-tuning summary").click();
    await control.locator("#reset-tuning").click();
    assert.equal(await control.locator("#gap").inputValue(), "0.15");
    assert.equal(await control.locator("#melodic-detail").inputValue(), "1");
    assert.equal(await control.locator("#intensity-response").inputValue(), "1");
    assert.equal(await control.locator("#beat-grid-influence").inputValue(), "1");
    assert.equal(await control.locator("#audibility-threshold").inputValue(), "0");
    assert.equal(await control.locator("#audibility-threshold-value").textContent(), "Off");
    expectedTuning = { melodic_detail: 1, rhythm_consistency: 1, intensity_response: 1, beat_grid_influence: 1, audibility_threshold: 0 };
    await control.locator("#start").click();
    await control.waitForFunction(() => document.querySelector("#status").textContent.startsWith("Ready. 3 notes"));
    expectedMode = "spacing";
    await control.locator("#mode").selectOption("spacing");
    assert.equal(await control.locator("#gap-label").textContent(), "Minimum note gap");
    await control.locator("#stop").click();
    await page.waitForFunction(() => !document.querySelector("#rhythm-overlay"));
    for (const [mode, expected] of [["busy", "The server is processing"], ["network", "Cannot reach the backend"], ["stale", "The video changed"]]) {
      outcome = mode;
      await control.locator("#start").click();
      await control.waitForFunction(expected => document.querySelector("#status").textContent.startsWith(expected), expected);
      assert.equal(await control.locator("#start").isEnabled(), true);
      assert.equal(await page.locator("#rhythm-overlay").count(), 0);
    }
    assert.deepEqual(errors, []);
    console.log("Browser overlay and control-flow smoke checks passed; previews in .browser-check/");
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
