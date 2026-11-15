const test = require("node:test");
const assert = require("node:assert/strict");
require("../timing.js");
const NoteAudio = require("../sound.js");

function fixture() {
  const video = Object.assign(new EventTarget(), { currentTime: .96, paused: false, seeking: false, ended: false, playbackRate: 1 });
  const starts = [], stops = [];
  const parameter = () => ({ setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {} });
  const context = {
    state: "running", currentTime: 10, destination: {},
    resume: async () => {}, close: async () => { context.state = "closed"; },
    createGain: () => ({ gain: parameter(), connect() {}, disconnect() {} }),
    createOscillator: () => ({ frequency: parameter(), connect() {}, disconnect() {}, start: at => starts.push(at), stop: at => stops.push(at) }),
  };
  let ad = false;
  const sound = new NoteAudio(video, [{ time_seconds: 1, lane: 0 }, { time_seconds: 1.04, lane: 1 }, { time_seconds: 5, lane: 2 }], { contextFactory: () => context, isAd: () => ad });
  return { video, context, starts, stops, sound, ad: value => { ad = value; } };
}

test("clicks default off, schedule against the audio clock, and do not repeat", () => {
  const f = fixture();
  try {
    f.sound.tick();
    assert.equal(f.starts.length, 0);
    f.sound.setEnabled(true);
    f.sound.tick();
    assert.deepEqual(f.starts.map(at => Number(at.toFixed(2))), [10.04, 10.08]);
    f.sound.tick();
    assert.equal(f.starts.length, 2);
    f.sound.setEnabled(false);
    assert.ok(f.stops.some(at => at === undefined)); // Scheduled audio cancelled immediately.
    f.sound.tick();
    assert.equal(f.starts.length, 2);
  } finally { f.sound.dispose(); }
});

test("pause, ads, buffering, and seeks never create a backlog of clicks", () => {
  const f = fixture();
  try {
    f.sound.setEnabled(true);
    f.video.paused = true;
    f.sound.tick();
    assert.equal(f.starts.length, 0);
    f.video.paused = false;
    f.ad(true);
    f.sound.tick();
    assert.equal(f.starts.length, 0);
    f.ad(false);
    f.video.dispatchEvent(new Event("waiting"));
    f.sound.tick();
    assert.equal(f.starts.length, 0);
    f.video.dispatchEvent(new Event("playing"));
    f.video.currentTime = 20;
    f.video.dispatchEvent(new Event("seeked"));
    f.sound.tick();
    assert.equal(f.starts.length, 0);
    f.video.currentTime = .96;
    f.video.dispatchEvent(new Event("seeked"));
    f.sound.tick();
    assert.equal(f.starts.length, 2);
  } finally { f.sound.dispose(); }
  assert.equal(f.context.state, "closed");
});

test("click scheduling follows playback speed and cancels on pause", () => {
  const f = fixture();
  try {
    f.video.currentTime = .9;
    f.video.playbackRate = 2;
    f.sound.setEnabled(true);
    f.sound.tick();
    assert.deepEqual(f.starts.map(at => Number(at.toFixed(2))), [10.05, 10.07]);
    f.video.paused = true;
    f.video.dispatchEvent(new Event("pause"));
    assert.ok(f.stops.some(at => at === undefined));
  } finally { f.sound.dispose(); }
});

test("hold release does not create an extra click", () => {
  const f = fixture();
  try {
    f.sound.notes[0].duration_seconds = 1;
    f.sound.setEnabled(true);
    f.sound.tick();
    const count = f.starts.length;
    f.video.currentTime = 1.98;
    f.video.dispatchEvent(new Event("seeked"));
    f.sound.tick();
    assert.equal(f.starts.length, count);
  } finally { f.sound.dispose(); }
});
