# Rhythm Overlay — Chrome extension MVP

1. Start the backend on `http://localhost:8080` using the project's Docker instructions.
2. Open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**,
   and select this `extension` directory.
3. Open a normal YouTube watch page (`https://www.youtube.com/watch?v=...`).
4. Click Rhythm Overlay in Chrome's extensions menu (pin it for convenience).
5. Click **Start overlay** in the small control window. Keep this window open while
   the backend prepares the beatmap. You can focus the video during preparation.
6. Once ready, three translucent lanes appear over the video. Circles reach the
   larger bottom circles at their source timestamps. Seek to the beginning if
   you'd like to watch the whole chart.

Use **Note selection** to compare **Mixed accents (baseline)** (default),
**Tone lanes (test)**, **Rhythm + melody (test)**, **Melody only (test)**,
**Mixed accents + flow (test)**, **Classic v2 (new)**, and **Strict spacing**. The rejected frequency-stream
mode is removed; a saved selection of that mode migrates to Mixed accents.

**Classic v2 (new)** is a separate deterministic generator built from research
into existing audio-to-chart tools. It balances spectral regions before detecting
events, estimates tempo and phase only when supported, compares playable rhythmic
patterns, and reuses rhythms in similar passages. Every note still needs audio
evidence; silence is not filled with grid notes. It keeps the fixed sound-family
lanes and taps only. Target spacing changes activity-based density rather than
imposing a gap. Start with the same slider setting for comparison, then adjust.
The previous modes remain available; Classic v2 does not run their selectors.
See the [research report](../docs/deterministic-generator-research.md).

Mixed accents preserves the preferred full-band rhythm with random available lanes.
Tone lanes keeps exactly the same note starts, grouping similar sounds
into the same lane when safely available and favoring a different lane for a
different sound. Sound similarity is approximate in a full musical mix.

Rhythm + melody adds a detector for pitched changes after reducing percussion.
It gives those candidates a chance alongside the existing attacks, with a shared
density budget and the same tone lanes and safety limits. It may recover softer
guitar or vocal changes, but does not isolate the lead instrument or transcribe
a solo. It takes longer to process. Compare at the same target spacing first;
Mixed accents and Tone lanes remain available unchanged.

Melody only uses the same pitched-change detector, without adding drum attacks
or preferring their beat grid. Target spacing controls the density of pitched
candidates only. It keeps tone lanes and tap safety limits, but may leave gaps
when no pitched changes are detected. It follows harmonic activity in the mix,
including accompaniment; it does not isolate the lead guitar or voice.

Mixed accents + flow builds on the original Mixed accents detection, salience
ranking, beat preference, and density budget. It does not use the experimental
harmonic detector. It adds sequence planning for coherent playable runs and a
soft preference for following the same sound family across passages, while
keeping stronger accents from other families eligible. Its planning windows
are the same approximate passages used by the baseline. Saved Phrase flow
selections automatically use this revised mode and label.

This mode assigns lanes using up to three sound groups fitted across the whole
song, ordered from darker to brighter sounds. Similar recurring sounds prefer
the same lane throughout the song, even when you change target spacing. This
uses pitch and timbre together, not instrument recognition or exact low/mid/high
pitch bands. Fast repeats can use another lane to respect the safety cooldown.

All notes are taps. There is still no keyboard input or scoring; these are
synchronized visual previews.
Both modes allow close runs and use beat/subdivision alignment as a gentle preference.
**Target spacing** adjusts the overall density
reference, not a minimum interval. Strict spacing restores the old hard-gap rule
for an A/B comparison at a similar total note count. These heuristics do not understand
instrument identity or complete musical phrases yet. Both modes now enforce a
120 ms tap safety floor and a limit of four notes within any interval shorter
than 750 ms. Lane assignment avoids repeating the same lane within
250 ms. This preserves small runs while removing excessively tight stacks;
some charts may have fewer notes when the safety limits apply.

The slider ranges from 0.10 to 1.00 seconds and starts at 0.30. Lower values permit
more notes; higher values leave more breathing room. The selection mode and
slider value are remembered locally across control windows.
After adjusting it, click **Recalculate overlay** to generate a fresh map; moving
the slider alone leaves the current chart playing. The result shows the note count
and target spacing or strict gap used. Each recalculation downloads and analyzes the audio again, so keep
the control window open until it finishes. Update the backend image too: older
versions reject the new request field.

**Note clicks** adds a quiet synthesized click as each circle reaches its target.
It starts off and can be toggled during playback without recalculating. The
choice is remembered, and clicks keep working after closing the control window.
If Chrome blocks audio, an **Enable clicks** button appears on the video; click
it to unlock audio. Pausing, buffering, seeking, ads, and stopping the overlay
cancel scheduled clicks; playback speed changes update their timing. This is
an automatic timing preview, not feedback for keyboard hits or scoring.

The video stays in your control throughout preparation and playback. Pause,
seek, change playback speed, resize, switch to theater mode, or use YouTube's
fullscreen button; animation reads the video's current playback time each frame.
The overlay hides during YouTube ads and closes when navigating to another video.
The overlay does not intercept the video's controls or add scoring/key handling.
Click **×** on the overlay or **Stop overlay** in the control window to remove it.
Closing the control window after preparation leaves the overlay running.

No build step, npm packages, accounts, or external assets are required. This MVP
supports normal desktop YouTube watch pages, not Shorts or embedded players.
An existing container must use the current backend image. No backend CORS
configuration is needed: requests originate from the extension page and the
manifest grants access to localhost. Chrome may ask you to allow local-network
access; allow it for the local backend if prompted.

The control window intentionally survives clicking back on the video. A regular
toolbar popup closes on loss of focus, and [Manifest V3 workers can terminate
when fetch responses take over 30 seconds](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle/).
Extension-page requests use Chrome's [host permission support](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests).

**Cancel** prevents installing the result. Closing the window while preparing
also cancels delivery, although the synchronous backend may finish the current
request before accepting another. Requests time out after 370 seconds. If you
change videos while preparing, the old result is discarded; start again.

After editing extension files, click **Reload** on `chrome://extensions` and
refresh the YouTube tab before reopening the extension.

Run timing and contract checks from the repository root:

```sh
node --test extension/tests/*.test.cjs
```

Optional headless Chrome smoke check (uses simulated YouTube markup, Chrome
messaging, and backend responses; does not touch your real tabs):

```sh
npm install --prefix .browser-check --no-save --package-lock=false playwright
node extension/tests/browser-smoke.cjs
```

This requires installed Google Chrome. It checks rendering, pause/seek,
fullscreen, resize, ad hiding, stop/navigation cleanup, and the control window's
success, busy-server, offline, and changed-video flows, plus the sound toggle.
Unit tests also exercise click scheduling and cancellation. Preview screenshots go
into the ignored `.browser-check/` directory.

Manual Chrome check: prepare a song; pause and resume; seek forward and backward;
change playback speed; resize; enter/leave fullscreen; navigate to a different
video; stop/restart the overlay. Also try with the backend stopped to see the
connection error. Timing tests do not replace listening and checking the overlay
against real YouTube playback.
