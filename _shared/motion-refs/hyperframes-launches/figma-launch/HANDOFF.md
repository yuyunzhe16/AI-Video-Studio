# Figma launch — motion and sound

Launch film for the `/figma` skill (Figma → HyperFrames). Square 1080×1080, silent,
HeyGen-for-Developers brand (ABC Solar Display / TT Norms Pro/Mono, green #5ef17c, glass
cards, dark pattern bg). Docs for the feature: https://hyperframes.heygen.com/guides/figma

## Edit timeline

| t | comp | beat |
|---|------|------|
| 0–11.8 | act1 | cold open ("…great" mask-reveal → "but" letters → line DOCKS into tweet 1) → 3 glass x-post cards, each: land → dimensional pop (scale expo.out + rotY −7/rotX 6 + shimmer) → green highlight sweep on key phrase → swap left. Card 2 is a TWO-STAGE sweep: `#act1-hl2a` "couldn't get it to" (7.7) then `#act1-hl2` "match what we built in Figma" (8.35) |
| 11.8–14.7 | act2 | one-way zoom ladder: 9 hard cuts, zoom ONLY climbs 1.32→4.4, cadence .8/.5/.4/.3/.2/.15/.12/.1; "Couldn't capture" highlight dead-center every cut; enters via INVERSE ZOOM (answers card 3's receding exit) |
| 14.7–15.8 | act3 | "Until now" — 0.3s beat, leftward in/out |
| 15.8–18.0 | act4 | "Introducing" (0.3 hold → slides up/scales down, STAYS) → giant green mono "/figma" (0.3 hold) → both exit LEFT |
| 18.0–35.95 | act5 | Claude Code terminal (sfx-launch grammar): big prompt box types Jake's exact copy w/ blue inline link → cursor taps ↵ → composer morphs to dock, window shrinks → findings stream (real seedance hexes) → closer line → window **ZOOM-THROUGHS off** (scale 1→1.22 power3.in + linear fade, gone at cut 25.95) → **output card** (`assets/first-output.mp4`) picks up growing (.75→1 expo.out on the master), ALREADY PLAYING — no poster beat |
| 35.95–41.15 | act6 | lightweight FIGMA UI rebuild: select `app-flow` frame title → Share → Copy link → toast; enters via inverse zoom; cursor exits off the TOP; stage exits UPWARD; 5.2s |
| 41.15–44.15 | act7 | "Making videos / from your designs / has never been easier." — UPWARD MASK REVEALS (answers act6's upward exit) |
| 44.15–46.15 | act8 | "And yes," (100px, first) → 0.3s later "figma motion works" (84px); ONLY "motion" is green, with a bg-clip-text gradient shimmer sweep at 0.95 |
| 46.15–55.85 | act9 | motion prompt in docked composer → Claude REPLIES → window ZOOM-THROUGHS off (cut 52.95) → tail card (`assets/motion-output.mp4`) grows in ALREADY PLAYING → card exits LEFT mid-motion (master tween @55.5) |
| 55.85–59.15 | act10 | install beat: "Try it yourself" (ABC Solar 72px white) + `npx hyperframes@latest skills` (TT Norms Mono 50px green) — leftward in AND out (cut-the-curve into the outro). |
| 59.15–64.05 | act11 | Dark square logo outro, riding the SAME bg pattern as act10 (transparent root + own shade — NOT opaque black): act10's lines exit LEFT and the wings answer from the right on the same vector (cut-the-curve over the shared surface) → cursor click → flight + liquid fill → mark lands PIXEL-EXACT in the lockup slot (lockup y −62; Δ(+329.4,−131.0), scale 0.5194) → **GitHub star beat**: dark pill (outline star · "Star" · chip 34.1k) snaps up @2.05, cursor CLICKS @2.85–2.95 → star fills GOLD, label odometers Star→Starred, count 34.1k→34.2k → hold. CURSOR NEVER MASK-EXITS: after click 1 it steps down-right and PARKS at (640,780) through the flight, comes UP to the pill, and finally exits fully off the bottom (y→1160, no fade). CustomEase CDN in MASTER head |

Click SFX: 7 master-level `<audio>` clips (`assets/sfx-click.mp3`, 0.648s, vol .4,
tracks 15–19 + 22–23) at 21.42 / 37.30 / 38.75 / 39.75 / 49.65 / 59.85 / 62.04 — every
cursor click in the film.

## Assets of note

- `assets/first-output.mp4`, `assets/motion-output.mp4` — Jake's hand-cleaned CapCut
  clips (the two card payloads). `output-poster.png` = frame 0 of first-output —
  RETIRED from the wiring (cards now enter already playing), kept for reference.
- `assets/fig-f1..f4.png` — stills from the seedance render, used as the Figma frames.

The glass cards in the opening combine `scale 1.045`, `rotationY -7` and `rotationX 6`. The zoom ladder accelerates through nine cuts. The terminal typing rate changes with the duration of the character tween.
