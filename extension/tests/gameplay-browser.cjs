const { chromium } = require("../../.browser-check/node_modules/playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("https://www.youtube.com/**", route => route.fulfill({ contentType: "text/html", body: '<div id="movie_player" style="position:relative;width:960px;height:540px"><video class="html5-main-video" style="width:100%;height:100%"></video></div><input>' }));
    await page.goto("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    await page.evaluate(() => {
      globalThis.chrome = { runtime: { id: "test", onMessage: { addListener: fn => globalThis.send = message => fn(message, { id: "test" }, () => {}) } } };
      const video = document.querySelector("video");
      globalThis.now = 1;
      globalThis.paused = false;
      Object.defineProperties(video, { currentTime: { get: () => now }, paused: { get: () => paused } });
    });
    for (const file of ["timing.js", "sound.js"]) await page.addScriptTag({ path: path.resolve(__dirname, "..", file) });
    await page.evaluate(() => {
      const create = RhythmTiming.createGameplay;
      RhythmTiming.createGameplay = (...args) => globalThis.game = create(...args);
    });
    await page.addScriptTag({ path: path.resolve(__dirname, "../content.js") });
    await page.evaluate(() => send({ type: "RHYTHM_START", beatmap: { video_id: "dQw4w9WgXcQ", duration_seconds: 10, notes: [{ time_seconds: 1, lane: 0 }, { time_seconds: 1.05, lane: 0 }, { time_seconds: 2, lane: 1 }] } }));
    await page.keyboard.down("a");
    await page.keyboard.down("a");
    assert.deepEqual(await page.evaluate(() => [...game.judged]), [[0, "hit"]]);
    await page.keyboard.up("a");
    await page.keyboard.press("a");
    assert.equal(await page.evaluate(() => game.judged.get(1)), "hit");
    await page.evaluate(() => { now = 2; });
    await page.locator("input").focus();
    await page.keyboard.type("sad");
    assert.equal(await page.locator("input").inputValue(), "sad");
    assert.equal(await page.evaluate(() => game.judged.has(2)), false);
    await page.locator("input").evaluate(el => el.blur());
    await page.evaluate(() => { paused = true; });
    await page.keyboard.press("s");
    assert.equal(await page.evaluate(() => game.judged.has(2)), false);
    await page.evaluate(() => { paused = false; now = 2.15; send({ type: "RHYTHM_TIMING", hitWindowMs: 200 }); });
    await page.keyboard.press("s");
    assert.equal(await page.evaluate(() => game.judged.get(2)), "hit");
    await page.evaluate(() => { now = 0; document.querySelector("video").dispatchEvent(new Event("seeked")); });
    assert.equal(await page.evaluate(() => game.judged.size), 0);
    await page.evaluate(() => { now = 1.25; });
    await page.waitForFunction(() => game.judged.get(0) === "miss");
    assert.equal(await page.evaluate(() => game.judged.get(0)), "miss");
    await page.evaluate(() => send({ type: "RHYTHM_STOP" }));
    assert.equal(await page.evaluate(() => window.dispatchEvent(new KeyboardEvent("keydown", { code: "KeyA", cancelable: true }))), true);
    assert.deepEqual(errors, []);
    console.log("Gameplay keyboard, repeats, editable fields, pause, live buffer, seek, miss, and cleanup checks passed.");
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
