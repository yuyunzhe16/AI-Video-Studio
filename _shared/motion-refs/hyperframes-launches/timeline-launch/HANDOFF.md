# Timeline Editor — 33.8-second edit

1. **Act 0** (0 – 6.7s) — intro VO, word conveyor ending on "timing is 🔔 tricky", bell Lottie + SFX.
2. **Act 2a** (6.7 – 9.6s) — first Claude chat ask ("move the sound effect 0.1s earlier"). Claude "Done." now snaps in (no cursor, no typing).
3. **Act 0b** (9.6 – 12.1s) — reprise of "timing is tricky" + tighter bell.
4. **Act 2b** (12.1 – 15.75s) — 29-prompt spiral with blur ramp; last 0.45s is a cut-the-curve EXIT (content accelerates UP + 10px blur) that pairs with Act 3's entry.
5. **Act 3** (15.75 – 23.2s) — scene-B decelerates UP from matched 10px blur → mask-reveal "Not Anymore" (hold 0.9s) → exit left → "Just use the timeline" slides in → orange pill grows symmetrically → pill compacts into timeline bar → cursor slides up from bottom-left, clicks, drags pill across screen (click fires click-sfx at 20.78s; drag triggers Act 4).
6. **Act 4** (21.0 – 26.7s) — studio screen recording (`Fixedsfx.mp4` → `final-video.mp4`) with zoom-through entry (scale 1.45→1, blur 14→0 via custom `entryEase = -0.806t² + 1.806t`).
7. **Act 5** (26.7 – 31.1s) — "Save some time / Save some credits / Just click & [drag]" three-row reveal. Each row slides up from a per-row mask, staggered. On VO end-words: "time" 3D-flips to reveal the clock PNG, "credits" gold-shimmer gradient wipe, cursor clicks the orange pill and drags it off-screen left (pill widens to ~2200px). Last 0.45s: cut-the-curve EXIT (scene slides left + 10px blur).
8. **Act 6** (31.1 – 33.8s) — Hyperframes / HeyGen logo reveal. Cut-the-curve LEFT entry (stage decelerates from x:+280, blur 10px). VO "Hyperframes" cue fades in `logo-a` (clipped to show the big bottom wordmark only via `clip-path: inset(53% 0 0 0)`). VO "HeyGen" cue fades in `logo-b` (full SVG overlays — mark + top "Hyperframes by HeyGen" lockup text appear).

Root duration: **33.8s**. Body bg is `#f5f5f7` so any inter-act gaps read as warm white, not black.

## Motion details

- **Bell Lottie load pattern** (lines 150-170 of `act0-intro-bell.html` and matching block in `act0b-reprise.html`). Uses `fetch('assets/bell.json')` — this path works in both studio preview AND render (both return raw JSON). Earlier we used `../files/assets/bell.json` which 404'd during render; don't revert to that. The `goToAndStop` stub + GSAP-driven frame tween is fragile; leave it.
- **Act 4 video at root of `index.html`.** HF won't drive `<video>.currentTime` unless the element is a direct child of the root composition (confirmed experimentally — wrapping the video inside `act4-video.html` caused it to freeze on frame 0). The sub-comp only owns the entry animation, which targets `#act4-final-video` by ID in the parent document.
- **Cut-the-curve seams** at Act 2b→3 (upward) and Act 5→6 (leftward). Both rely on **matched 10px blur at the boundary** and opposite-direction offsets (one side off at `-280`, other entering from `+280`). Don't adjust one side without adjusting the other.
- **`#f5f5f7` body bg** in `index.html`. This is what kills the black-flash at cut-the-curve boundaries — if you see `background: #000` come back, something reverted.
- **Pill centering via `xPercent: -50 / yPercent: -50`** set at time 0 in `act3-not-anymore.html`. Without it, the pill grows asymmetrically from its flex-layout position (left edge stays pinned, right edge grows) and creates a "pause then explode" leftward reveal. Jake specifically flagged and fixed this — don't revert.

## Assets inventory

- `assets/vo-intro.mp3` — full intro VO (5.44s).
- `assets/bell.json` / `bell.lottie` — Lottie bell (patched with empty `fonts`/`chars`/`meta` for lottie-web compat).
- `assets/bell.mp3` — notification-bell SFX (swapped in for the earlier alex_jauk bell ring).
- `assets/click-sfx.mp3` — cursor click, used in both Act 3 drag and Act 5 drag.
- `assets/final-video.mp4` — Fixedsfx (studio screen recording, 5.7s).
- `assets/bgmusic.wav` — Detroit Jam (MA_EchoVerse, trimmed to 34s at 44.1kHz stereo PCM). Don't re-encode to mp3 — earlier attempts played choppy.
- `assets/clock.png` — the clock PNG for the Act 5 "time" transform (currently 320×320 in the scene).
- `assets/vo-not-anymore.mp3` — trimmed "Not Anymore" (1s of silence cut out of the gap between "Not" and "Anymore" to match shortened hold). Likely goes away with change #3.
- `assets/vo-save-time.mp3` — "Save some time / Save some credits / Just click & drag" (3.58s).
- `assets/vo-last3.mp3` — "Hyperframes / HeyGen" (1.91s).
- `assets/hyperframes-logo.svg` — full "Hyperframes by HeyGen" lockup. Act 6 uses two copies: one clipped to the bottom HyperFrames wordmark, one unclipped for the HeyGen reveal.
