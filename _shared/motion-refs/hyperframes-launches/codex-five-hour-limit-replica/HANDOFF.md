# Codex five-hour-limit replica — animation notes

The silent 10.15-second sequence runs at 60 fps on a 3840 × 2160 canvas. The original uses GSAP 3.12.5 from jsDelivr.

## Layout

```
index.html                 root timeline and figure entrance
compositions/lockup.html   f0–212 flower morph, split-flap wordmark and zoom
compositions/chat.html     f211–608 chat box, typing, send and camera pan
compositions/headline.html f453–608 curved headline with a pop on each glyph
```

Element ids you will meet in Studio: `#flower`, `#blob` (`#blob-s` spring scale, `#blob-k` silhouette
breath, `#glyph` spin, `#chev` blink, `#under`), `#wm-a-*` / `#wm-b-*` / `#wm-c-*` (wordmark glyphs
for ChatGPT / Tibo Please / Codex), `#zoomg` (the dive), `#box` (+ `#placeholder`, `#caret`,
`#icons`, `#mic`, `#send`), `#typed` and `#ty-0…69`, `#hl-0…29` (headline glyphs), `#fig`.

`tools/gen.py` builds the composition from `tools/tables.json` and `tools/cal.json`. The first contains frame data and the second gives placement offsets.

## Timing and type

- All timing is `frame / 60` on paused timelines; no clocks, no randomness, no `tl.play()`.
- Zero-duration `tl.set()` placed later on a timeline renders immediately in GSAP — pass
  `immediateRender: false` (this bit us once: the flower vanished).
- SVG layers use `overflow: visible`; the typed layer extends past 3840 px before the camera pan.
- Colours are pre-compensated for the renderer's shift (−3/−3/−4 saturated, −3/−1/−1 greys);
  `rgb()` in `gen.py` applies it. If you author a colour by hand, add the same offsets.
- Wordmark glyph squashes use `svgOrigin` at (glyph x0, cap top) for exits and (x0, baseline) for
  entries; the static per-glyph fit (`scale(sx sy)`) lives on the inner `<text>`, the animation on
  the outer `<g>`.

## Provenance

- Performer: generated still (Vertex `gemini-2.5-flash-image`) → Veo 3.1 image-to-video → HyperFrames
  `remove-background` → dilated outline + chest lockup → VP9 alpha WebM. No frame of the source
  person is used.
- OpenAI flower: svgl `openai.svg`. Codex blob: silhouette traced from the source at f110, glyph
  authored from measured geometry.
- Fonts: Inter (OFL), Heebo 900 (OFL, Google Fonts). Heebo was chosen by per-glyph IoU fit against
  the source headline (0.891; Rubik 900 scored 0.821).
- Audio: none. The source clip's AAC track is a third party's and is not redistributed; the composition
  and the rendered MP4 are silent. (Internal QC cuts with the reference audio muxed in stay internal.)
- Marks: the OpenAI flower and the Codex mark are third-party marks rendered from vector geometry in
  `compositions/lockup.html` and `tools/logos/`; we do not license them. Publishing is a deliberate call.
