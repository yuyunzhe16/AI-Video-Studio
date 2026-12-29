# HeyGen — generate reel

An 11.8-second square film built entirely in one HTML file. A phrase is selected like text,
submitted, and the work happens in front of you: a glass panel fills with progress, then the
results arrive as a folder of cards that gets pulled out and whipped off frame.

No video editor, no image sequences. Every pixel is DOM + SVG driven by a single paused GSAP
timeline, so it renders deterministically at any resolution.

```
720 × 720 · 11.8 s · 30 fps · silent
```

## What's interesting about it

**The liquid fill.** The progress bar isn't a scaling rect — it's an SVG path whose leading
edge is a travelling wave, computed as a pure function of progress so it's identical on
every render. The meniscus is concave, and the fill's leading edge wobbles the way a liquid
front actually does.

**Reaction overlaps cause.** The pill pulse and the card pop start *before* the fill
finishes, and the full-charge swell crests directly into the exit rather than settling first.
Nothing in the film comes to rest and then starts again.

**The cursor is one continuous arc.** It enters blurred from off-frame, rotates upright as it
travels, grabs a card by a computed corner, and stays glued to that corner through the pull —
it's a child of the card and counter-rotated, not an independently animated sprite.

**The folder is a real pocket.** Cards sit in fixed slots at their own angles and slide along
their own axes, so their bottoms never clear the flap. The flap sits above the slots in z, and
individual slots z-bump only at the moment they escape.

## Cursor timing

The cursor uses explicit `fromTo` tweens with `immediateRender: false`. This keeps it anchored to the card when frames are requested out of order.

## Making it yours

- **Copy** — the selected phrase, the card title, the folder label, the card captions.
- **Colour** — `#00c3ff` accent, `#7559ff` secondary, `#10121a` ink. The panel is a glass
  material: backdrop-blur plus inset highlights plus a sheen sweep.
- **The card faces** — three `<video>` elements in `assets/`. Point them at your own footage,
  or swap them for static art; the slots don't care what's inside.
- **Resolution** — the canvas is 720², declared on `#root`. Change it there and the layout
  scales with it.

## Licence notes — read before publishing

`assets/fonts/` contains **TT Norms Pro**, a commercially licensed face. A licence to use it
in your own work does not automatically cover redistributing the files in a public
repository. Confirm your licence covers it, or delete the folder and the `@font-face` blocks
— the stack falls back cleanly, and the layout holds because no width is measured at runtime.

`assets/card-*.mp4` are product demo clips featuring identifiable people. Replace them with
your own footage before publishing anything real.
