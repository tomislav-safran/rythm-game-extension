const test = require("node:test");
const assert = require("node:assert/strict");
const timing = require("../timing.js");

test("only supported YouTube watch URLs provide IDs", () => {
  assert.equal(timing.videoIdFromUrl("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10"), "dQw4w9WgXcQ");
  for (const url of ["invalid", "https://evil.test/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/shorts/dQw4w9WgXcQ", "https://www.youtube.com/watch?v=bad"]) {
    assert.equal(timing.videoIdFromUrl(url), null);
  }
});

test("a note reaches its receptor exactly at its source timestamp", () => {
  assert.equal(timing.noteY(10, 8, 20, 400), 20);
  assert.equal(timing.noteY(10, 9, 20, 400), 210);
  assert.equal(timing.noteY(10, 10, 20, 400), 400);
  assert.equal(timing.noteY(10, 10, 20, 400), timing.noteY(10, 10, 20, 400));
});

test("visible window handles forward seeks, backward seeks, and passed notes", () => {
  const notes = [1, 2, 10, 10.5, 11, 30].map(time_seconds => ({ time_seconds, lane: 0 }));
  assert.deepEqual(timing.visibleNotes(notes, 10).map(n => n.time_seconds), [10, 10.5, 11]);
  assert.deepEqual(timing.visibleNotes(notes, 30).map(n => n.time_seconds), [30]);
  assert.deepEqual(timing.visibleNotes(notes, 1).map(n => n.time_seconds), [1, 2]);
  assert.deepEqual(timing.visibleNotes(notes, 12), []);
  assert.deepEqual(timing.visibleNotes([], 0), []);
});

test("beatmap validation rejects wrong video, invalid lanes, and unordered notes", () => {
  const valid = { video_id: "dQw4w9WgXcQ", duration_seconds: 5, notes: [{ time_seconds: 1, lane: 2 }] };
  assert.equal(timing.validateBeatmap(valid, valid.video_id), valid);
  assert.throws(() => timing.validateBeatmap(valid, "other"));
  for (const note of [{ time_seconds: -1, lane: 0 }, { time_seconds: 1, lane: 3 }, { time_seconds: Infinity, lane: 0 }, { time_seconds: 5, lane: 0 }]) {
    assert.throws(() => timing.validateBeatmap({ ...valid, notes: [note] }, valid.video_id));
  }
  assert.throws(() => timing.validateBeatmap({ ...valid, notes: [{ time_seconds: 2, lane: 0 }, { time_seconds: 1, lane: 0 }] }, valid.video_id));
});

test("holds stay visible through their release and survive seeks into their middle", () => {
  const notes = [{ time_seconds: 1, lane: 0, duration_seconds: 2 }, { time_seconds: 2, lane: 1 }];
  assert.deepEqual(timing.visibleNotes(notes, 2.5), [notes[0]]);
  assert.deepEqual(timing.visibleNotes(notes, 3.1), [notes[0]]);
  assert.deepEqual(timing.visibleNotes(notes, 3.2), []);
  assert.deepEqual(timing.visibleNotes(notes, 1.5), notes);
});

test("hold validation rejects invalid lengths and release after the video ends", () => {
  const map = { video_id: "dQw4w9WgXcQ", duration_seconds: 3, notes: [] };
  for (const duration of [0, -1, 2.1, Infinity, NaN]) {
    assert.throws(() => timing.validateBeatmap({ ...map, notes: [{ time_seconds: 1, lane: 0, duration_seconds: duration }] }, map.video_id));
  }
  assert.throws(() => timing.validateBeatmap({ ...map, notes: [{ time_seconds: 2, lane: 0, duration_seconds: 2 }] }, map.video_id));
});
