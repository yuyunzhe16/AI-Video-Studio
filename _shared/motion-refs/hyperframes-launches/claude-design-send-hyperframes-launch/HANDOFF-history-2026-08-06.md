# Claude Design — original motion study

These measurements describe the source animation. [The five-scene edit](HANDOFF.md) uses different timings.

All values **native 3840×2160**; divide by 2 for a 1920×1080 build.

### 3a. Opening (ref 0–10s)
- page `rgb(243,244,237)`; world flip target `rgb(8,13,18)`, flip 4.45→4.67 (0.22s)
- lockup ink 1356×325 · palette 275sq · gap 125 · wordmark 956×305 · **cap 220**
- hover pill 1896×668 r138 `rgb(229,230,218)`; appears ~0.42
- prompt box **3214×1035 r116, dead-centre, aspect 3.11** — padding L153 R160 T191 B145
- placeholder `rgb(120,120,117)`; Send enabled `rgb(216,119,86)`, disabled `rgb(236,187,171)`
- **the morph does not ease** — f39 (1.625) has no box, f40 (1.667) is already at 64% of
  the pill→box range, then ~0.9s `power2.out` settle
- letters cascade OUT from 1.50, gone by ~1.72 — i.e. *before* the box lands
- **the interior wipes in left-to-right** at ~4250 px/s (1.764→2.142). The "Send fill pops
  in one frame at 2.125" falls out of this for free — it's the rightmost element.
- gap from last text line to the button row = **143px** (at 1920 scale)
- box grows **downward** on a wrap (top −13, bottom +63) — do NOT grow it symmetrically
- box scales to **0.645** over 6.17→7.50; file chips land 7.12

### 3b. Plan sequence (ref 18–21s)
- "Soldering…" status 18.0–18.6 (coral dotted ring + serif italic)
- settled layout at 1920×1080: column x345 w1176 · Claude y54 · Plan y160 · write_file y294
  · Progress y428 · items from y557, **pitch 95**, item font ~49, checkbox 40
- **check-offs: 18.83 / ~19.40 / ~19.42 / 19.54 / 20.50** — burst of three, long hold, one alone
- **the accordion**: the stack lands over-spaced and compresses. Both the global scroll and
  the per-gap spacing decay exponentially (~0.72/frame):

  | ref t | scroll | spacing/gap |
  |---|---|---|
  | 18.833 | 459 | 49 |
  | 18.917 | 206 | 34 |
  | 19.000 | 92 | 17 |
  | 19.125 | 18 | 6.5 |
  | 19.250 | 0 | 0 |

  Implement as ONE analytic offset per section: `y = scroll(t) + S(t) × index`, `expo.out`.
- camera push: scale 1 → **1.484** (19.42→20.25), plateau, then a second push to 1.633 that
  is still accelerating when the cut lands at 21.0 (a zoom-through).

### Typography

Locked **Helvetica Neue Medium** by dual constraint against the wordmark — ink extent
945 vs 957 (−1.3%), **ink COUNT 88011 vs 88526 (0.6%)**. Extracted from `HelveticaNeue.ttc`
face 10 and renamed **"RefSans"** so the renderer's `helvetica neue → Inter` aliasing
cannot fire. Lives at `assets/fonts/refsans-medium.ttf` in both projects.
Body text needed weight 600 at 74px to match ink; the wordmark is 500.
