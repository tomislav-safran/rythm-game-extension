/* Optional diagnostic clicks, scheduled against the media clock. */
(() => {
  if (globalThis.RhythmNoteAudio) return;
  class NoteAudio {
    constructor(video, notes, { isAd = () => false, onState = () => {}, contextFactory } = {}) {
      this.video = video;
      this.notes = notes;
      this.isAd = isAd;
      this.onState = onState;
      this.contextFactory = contextFactory || (() => new AudioContext({ latencyHint: "interactive" }));
      this.context = null;
      this.enabled = false;
      this.sources = new Set();
      this.index = null;
      this.lastTime = null;
      this.lastWall = null;
      this.buffering = false;
      this.disposed = false;
      this.listeners = new Map();
      for (const event of ["pause", "seeking", "seeked", "ratechange", "waiting", "playing", "ended"]) {
        const listener = () => {
          if (event === "waiting") this.buffering = true;
          if (event === "playing" || event === "seeked") this.buffering = false;
          this.reset();
        };
        this.listeners.set(event, listener);
        video.addEventListener(event, listener);
      }
      this.timer = setInterval(() => this.tick(), 25);
    }

    get ready() { return this.context?.state === "running"; }

    setEnabled(enabled) {
      this.enabled = Boolean(enabled);
      this.reset();
      if (this.enabled) this.unlock();
      this.onState(this.enabled, this.ready);
    }

    unlock() {
      if (!this.enabled || this.disposed) return;
      try {
        if (!this.context) {
          this.context = this.contextFactory();
          this.context.onstatechange = () => {
            this.reset();
            this.onState(this.enabled, this.ready);
          };
        }
        // May remain suspended until the user clicks Enable clicks on the
        // video itself. Never wait for resume before returning a message.
        Promise.resolve(this.context.resume()).then(() => {
          if (!this.disposed) this.onState(this.enabled, this.ready);
        }).catch(() => this.onState(this.enabled, false));
      } catch { this.onState(this.enabled, false); }
    }

    reset() {
      for (const source of this.sources) {
        try { source.stop(); } catch { /* Already ended. */ }
        source.disconnect();
      }
      this.sources.clear();
      this.index = null;
      this.lastTime = null;
      this.lastWall = null;
    }

    tick() {
      if (this.disposed) return;
      const video = this.video;
      if (!this.enabled || !this.ready || video.paused || video.seeking || video.ended || this.buffering || this.isAd()) {
        if (this.index !== null || this.sources.size) this.reset();
        return;
      }
      const now = video.currentTime;
      const rate = video.playbackRate;
      if (!Number.isFinite(now) || !Number.isFinite(rate) || rate <= 0) return;
      const wall = performance.now();
      // Also detect discontinuities when a player changes currentTime without
      // delivering the usual seek events. Never replay a backlog of notes.
      if (this.lastTime !== null && Math.abs((now - this.lastTime) - (wall - this.lastWall) / 1000 * rate) > .12) this.reset();
      this.lastTime = now;
      this.lastWall = wall;
      if (this.index === null) this.index = globalThis.RhythmTiming.lowerBound(this.notes, now);
      while (this.index < this.notes.length && this.notes[this.index].time_seconds <= now + .08 * rate) {
        const note = this.notes[this.index++];
        const delay = (note.time_seconds - now) / rate;
        if (delay < -.025) continue;
        this.click(this.context.currentTime + Math.max(0, delay));
      }
    }

    click(at) {
      const context = this.context;
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(1100, at);
      oscillator.frequency.exponentialRampToValueAtTime(650, at + .025);
      gain.gain.setValueAtTime(.0001, at);
      gain.gain.linearRampToValueAtTime(.07, at + .002);
      gain.gain.exponentialRampToValueAtTime(.0001, at + .03);
      oscillator.connect(gain);
      gain.connect(context.destination);
      this.sources.add(oscillator);
      oscillator.onended = () => {
        this.sources.delete(oscillator);
        oscillator.disconnect();
        gain.disconnect();
      };
      oscillator.start(at);
      oscillator.stop(at + .035);
    }

    dispose() {
      this.disposed = true;
      clearInterval(this.timer);
      this.reset();
      for (const [event, listener] of this.listeners) this.video.removeEventListener(event, listener);
      if (this.context) {
        this.context.onstatechange = null;
        this.context.close().catch(() => {});
      }
    }
  }
  globalThis.RhythmNoteAudio = NoteAudio;
  if (typeof module !== "undefined" && module.exports) module.exports = NoteAudio;
})();
