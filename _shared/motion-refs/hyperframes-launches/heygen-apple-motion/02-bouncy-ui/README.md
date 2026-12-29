# HeyGen — bouncy UI launch

A 12-second square launch film built entirely in one HTML file. A prompt is typed and
generated, and the result arrives as UI: a notification card that gets flipped over, a
chat thread, and a closing text selection.

No video, no image sequences, no After Effects. Every pixel is DOM + SVG driven by a
single paused GSAP timeline, so it renders deterministically at any resolution.

```
1080 × 1080 · 12.133 s · 30 fps · silent
```

## What's interesting about it

The thing worth stealing here is not the layout — it's that **the whole film runs on one
motion law**, stated once at the top of `index.html` and reused everywhere.

### One spring, three channels

A damped spring with **ζ = 1/3**, applied to three channels of the same body at three
different frequencies:

| channel | frequency |
|---|---|
| position | 1.45 Hz |
| shape (squash/stretch) | 1.88 Hz |
| rotation | 2.50 Hz |

Lighter channel, faster ring. That is the entire "bouncy" quality — one `spring()`
function called three times, not three hand-tuned eases:

```js
function spring(u, A, f, zeta) {
  const z  = zeta === undefined ? 1 / 3 : zeta;
  const wd = 2 * Math.PI * f * Math.sqrt(1 - z * z);
  return A * Math.exp(-2 * Math.PI * z * f * u) * Math.cos(wd * u);
}
```

Everything that *doesn't* bounce — reflows, growths, entries — uses a plain exponential
relaxation with **τ = 0.131 s**. Nothing is linear and nothing eases *in*.

### Motion blur for free

Because every position is a pure function of `t`, you can differentiate it and get
velocity without authoring anything:

```js
const D1 = (fn, t) => (fn(t + 0.5 / FPS) - fn(t - 0.5 / FPS)) * FPS;
// sigma = |v| / (fps * shutter * sqrt(12))   -> |v| / 200 for a 180° shutter at 30fps
```

That feeds a per-element SVG `feGaussianBlur`. Roughly half of what reads as "fluid"
costs zero keyframes. Use anisotropic SVG blur rather than CSS `filter: blur()` — CSS
blur is isotropic and reads wrong on a horizontal exit.

One catch worth knowing: derived blur faithfully reproduces any kink in the path. A
piecewise waypoint path is only C0, so the derivative spikes at every waypoint and smears
whatever is supposed to be sitting still. Park *through* a boundary.

### Two motions that are deliberately not eases

The CTA button and the escaping dot both carry **stamped per-frame tracks** instead of
analytic curves, because a launch followed by an impact and a rebound has no clean closed
form. The dot's profile is the interesting one — it *accelerates* at ~4700 px/s² to a peak
of −1011 px/s, slams to a stop against the avatar in four frames, and rebounds at
+196 px/s (restitution ≈ 0.19). Build that as an exponential approach and it reads slow and
soft, because a relaxation decelerates *into a target* where this accelerates *into a wall*.

### Everything has a lineage

Nothing appears from nowhere. When the card is clicked it doesn't leave — it deflates and is
disassembled into its own contents: its avatar becomes the chat avatar, and its unread dot
escapes, flies left, bounces, washes from cyan to white and stretches into the typing
bubble. One body, three costumes. That continuity is most of why the piece reads as one
continuous thing rather than a stack of slides.

## Timing and lettering

The paused GSAP timeline calculates each frame from its timestamp. The width of the call-to-action button feeds `PILL_K`, so changing the label width preserves the bounce, squash and rotation.

### The colour

Every value is a CSS constant in the `<style>` block:

| token | value | role |
|---|---|---|
| ground | `#FBFAF9` | page |
| accent | `#00C3FF` | CTA fill, selection, the dot |
| on-accent | `#171717` | **dark text on cyan — never white** |
| ink | `#171717` | body copy |
| secondary | `#99A1AF` | timestamps |
| surface | `#FFFFFF` | cards, bubbles |
| selection | `#C4EEFA` | accent at 22% over the ground |

Radii follow the design system: `12px` controls (scaled to `14px` at this button size),
`33px` feature panels, `40px` chips.

### The type

Ships with **Inter** (SIL Open Font License) in `assets/fonts/`, declared explicitly.

Don't name a system font here. The renderer substitutes bundled faces for `Helvetica Neue`,
`Arial` and friends, so your browser preview and your render disagree — and every baked text
width silently becomes wrong. Name the face you actually want.

> Two axes, not one. If you swap in a face whose cap-height-to-advance ratio differs from
> Inter's, fitting size on width alone lands the width and leaves the glyphs short — which
> reads as *"the type is too light"* even though the weight is correct. Set the size from
> cap height, then use `CAL_SX` to pull the width back.

### The timing

`TF(n)` converts a source frame number to seconds, and every beat is keyed to frame
numbers so the structure is legible. To retime a beat, move its frame constants; to change
the film's length, edit `data-duration` on `#root` and the driving tween.

### The resolution

Geometry is authored on a **720 × 720 design grid** and multiplied by `S` on the way out.
For 4K: set the root `width`/`height` to `2160`, and `S` follows. Nothing else changes.

## Licence notes

- **Inter** — SIL Open Font License 1.1.
- The cursor SVGs are hand-drawn classic hand-cursor shapes.
- No brand fonts are bundled; they're licensed separately and referenced by name only.
