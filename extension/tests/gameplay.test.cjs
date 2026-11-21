const test = require("node:test");
const assert = require("node:assert/strict");
const { createGameplay, hitWindow } = require("../timing.js");
const notes = [{ time_seconds: 1, lane: 0 }, { time_seconds: 1.1, lane: 0 }, { time_seconds: 1, lane: 1 }].sort((a, b) => a.time_seconds - b.time_seconds);
test("inclusive early and late windows, wrong lane, and no double hits", () => {
  for (const now of [.88, 1.12]) {
    const game = createGameplay([notes[0]], 120);
    assert.equal(game.hit(1, now), -1);
    assert.equal(game.hit(0, now), 0);
    assert.equal(game.hit(0, now), -1);
  }
  assert.equal(createGameplay(notes, 120).hit(0, .879), -1);
});
test("one press picks only the closest unjudged note in its lane", () => {
  const game = createGameplay(notes, 120);
  assert.equal(game.hit(0, 1.08), 2);
  assert.equal(game.judged.size, 1);
  assert.equal(game.hit(1, 1.08), 1);
});
test("misses are final; seek reset restores future notes and skips past ones", () => {
  const game = createGameplay(notes, 120);
  game.advance(1.13);
  assert.equal(game.judged.get(0), "miss");
  game.setWindow(300);
  assert.equal(game.hit(0, 1.13), 2);
  game.reset(0);
  assert.equal(game.hit(0, 1), 0);
  game.reset(2);
  assert.equal(game.judged.get(0), "skipped");
});
test("live tolerance clamps invalid settings and supports larger late windows", () => {
  assert.equal(hitWindow(undefined), 150);
  assert.equal(hitWindow(NaN), 150);
  assert.equal(hitWindow(0), 30);
  assert.equal(hitWindow(900), 300);
  const game = createGameplay(notes, 30);
  game.setWindow(300);
  assert.equal(game.hit(1, 1.25), 1);
});
