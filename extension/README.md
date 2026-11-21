# Rhythm Overlay

1. Start the [compact backend](../compact/README.md) on localhost:8080.
2. Load this directory unpacked in chrome://extensions, or reload the extension
   and refresh existing YouTube tabs after updating.
3. Pin Rhythm Overlay and click its toolbar icon to open the standard popup.
   Clicking elsewhere closes it. Preparation continues after the popup closes;
   reopening it shows the current progress or result.
4. Choose one of three difficulty dots: Normal (0.1 s, default), Easy (0.25 s),
   Very easy (0.45 s). Play prepares/recalculates; Stop cancels and removes the
   overlay. Difficulty changes apply to the next preparation.
5. Enable **Autostart on new video** to prepare newly loaded YouTube watch videos,
   including next-video navigation, without opening the popup. It defaults off
   and remembers your choice. It applies to the next video load, not retroactively.
   Stop remains stopped for the current load; the next video can autostart again.

A/S/D hit the notes. Timing is fixed at +/-150 ms and audibility at -40 dB.
Difficulty controls selection during generation, not filtering of a finished
beatmap. The 120 ms minimum note interval and 250 ms lane cooldown remain; the
burst cap is removed. Previous Hard settings migrate to Normal; previous Very
easy settings migrate to 0.45 s.
Play/Stop control the overlay, not YouTube playback. Ads do not advance gameplay.

Generation runs in a dedicated worker hosted by an offscreen extension document
(Chrome 116+), independent of the popup and service-worker lifetime. Requests
across tabs are queued; temporary server-busy responses retry until the preparation
timeout. Navigation cancels stale delivery. If cancellation leaves a backend
calculation finishing, the next request waits for the server to become available.
The added storage permission remembers preferences; offscreen hosts the worker.
No backend or detector changes are required for this popup update.
