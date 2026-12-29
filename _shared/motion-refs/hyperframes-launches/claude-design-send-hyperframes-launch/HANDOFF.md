# Send to HyperFrames — five-scene edit

The composition runs 49.2763 seconds at 24 fps on a 1080 × 1080 canvas. [Storyboard](STORYBOARD.md) describes the original concept. The table below follows the five scenes in `index.html`.

| slot | comp | master range | dur | what |
|---|---|---|---|---|
| `sq` | `compositions/s1-square.html` | 0 – 15.6413 | 15.6413 | K1–K4: the Design button → prompt box → typing → the plan |
| `s2` | `compositions/s2-ui.html` | 15.6413 – 27.8413 | 12.20 | K5–K7: chat rail + player, morph-out, Share → Send to HyperFrames |
| `s3` | `compositions/s3-flyover.html` | 27.8413 – 36.2163 | 8.375 | K8–K10: import card, dock, the wall, the push into project B, Share click |
| `s4` | `compositions/s4-thesis.html` | 36.2163 – 44.3763 | 8.16 | the thesis, the scramble, the world flip, the preview + value-prop video |
| `s5` | `compositions/s5-outro.html` | 44.3763 – 49.2763 | 4.90 | the HyperFrames logo outro |

## Interface geometry

Measurements use the 3840 × 2160 design reference. Scale by 0.5625 for the 904-pixel-wide surface.

- page `rgb(243,244,237)`; world flip target `rgb(8,13,18)`
- lockup ink 1356×325 · palette 275sq · gap 125 · wordmark 956×305 · cap 220
- hover pill 1896×668 r138 `rgb(229,230,218)`
- prompt box **3214×1035 r116, dead-centre, aspect 3.11** — padding L153 R160 T191 B145
- placeholder `rgb(120,120,117)`; Send enabled `rgb(216,119,86)`, disabled `rgb(236,187,171)`
- **the morph does not ease** — one frame from nothing to 64% of the pill→box range, then a
  ~0.9s `power2.out` settle. Letters cascade OUT *before* the box lands.
- **the interior wipes in left-to-right** at ~4250 px/s
- box grows **downward** on a wrap (top −13, bottom +63) — never symmetrically
- **the accordion**: the plan stack lands over-spaced and compresses; scroll and per-gap
  spacing both decay exponentially ~0.72/frame. One analytic offset per index, `expo.out`.

The text wraps at 4.708 and 5.875 seconds. These events drive the two downward expansions of the box.

## Motion across cuts

Solve a cut-the-curve entry **on the frame, not the derivative**. `4X/D` is the instantaneous
v0 and overstates what a 24fps frame shows. Mean velocity across frame 0 is
`X·(1−(1−1/(24·D))⁴)·24`. For D=0.46 that is `7.584·X`, so matching a −1058 px/s exit needs
**X = 139**, not the 122 the derivative suggests (that was only 87.5%).

A continuous camera pull carries the morph from S1 to S2. S2 and S3 match on a shared object. The words accelerate left into S4. S5 begins on the same cream field at 44.3763 seconds while the puck is still moving.

### 6e. Key geometry constants
- cursor tip (pointing hand): **(0.386, 0.25)** of a 140px art box = (54.0, 35.0). The old
  arrow's was (6.1, 2.0) — base offsets carry the delta so measured landings still hold.
- S2 plan morph: scale **0.42325** (386/912), `tx = 22 − s·84`, `ty = 280 − s·70`
- S2 player morph: scale **2.07692** (1080/520), x −495, y −300
- S4 player slot: 392 at (292.5, 261); full-frame zoom scale **2.75510**, x −292.5, y −261

## Typeface references

| face | file | used for |
|---|---|---|
| RefSans (Helvetica Neue Medium) | `assets/fonts/refsans-medium.ttf` | all UI chrome, the ref-matched S1/S2 type |
| ABC Solar Display Bold | `assets/fonts/ABCSolarDisplay-Bold.woff2` | the HyperFrames brand type after the scramble |
| **Galaxie Copernicus Book** | `assets/fonts/GalaxieCopernicus-Book.woff2` | ALL serif display: the thesis, MERIDIAN, the "HyperFrames adds" plate heads, the S1 "Done.", the S3 dock + card thumbs |

## Clicks and typing in the original audio sketch

| t (master) | cue |
|---|---|
| 2.0913 | S1 — the Design button |
| 4.3113 | S1 — click into the field |
| 10.6513 | S1 — pick Animation |
| 11.7913 | S1 — Send |
| 25.7613 | S2 — Share |
| 27.0013 | S2 — Send to HyperFrames |
| 35.3830 | S3 — Share in project B |
| 4.5913 (3.0s) | the prompt typing run |
