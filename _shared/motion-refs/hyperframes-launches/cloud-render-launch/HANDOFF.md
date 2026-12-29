# Cloud Render — visual structure

No-VO, text + visuals. Story (Before-After-Bridge), told through a **persistent Claude Code chat
window**: user kicks off a podcast render → asks to also render 5 projects from yesterday → Claude
**checks** (Lottie) → reads the **local render crawling at 1%** → reports back → *"Don't get blocked
by your machine."* → connect HeyGen → **fleet renders all 6 in parallel** → "all finished" → payoff
grid + logo.

- Storyboard: `STORYBOARD.md` · Design law: `design-system/frame.md` · Static mockups: `contact-sheet.html`
- **Two brands on screen, kept apart:** Claude Code = the interface (clay `#D97757`, the terminal
  window, the pixel-pet); HyperFrames/HeyGen = the product (mint→cyan `#3CE6AC`→`#00E3FF`).
- Everything sits on warm paper `#F0EFE9`.

## Ten scenes on a continuous surface

- **`index.html`** = the root. A `#cloud-render-launch` div (`data-composition-id`, `data-duration`)
  containing one section `<div data-composition-id data-composition-src data-start data-duration
  data-track-index>` per scene. A **master timeline** (`window.__timelines["cloud-render-launch"]`,
  paused) drives **only the seam transitions** (opacity/scale/position of the section wrappers).
- **`compositions/*.html`** = 10 scenes, each a `<template>` with a root `data-composition-id` div,
  scoped `<style>` (`#root-id .x`), and a `<script>` that builds a **paused** GSAP timeline and
  registers it on `window.__timelines["<id>"]`. 1cqw = 19.2px (container-type:size on a 1920×1080 root).
- Scenes: `opener, ask, checks, worker, responds, textbeat, connect, fleet, finished, payoff`.
- Seams in `index.html`: zoom-through (checks→worker, finished→payoff), cut-the-curve
  (responds→textbeat), hard cuts for chat continuity.

## Motion cues

The clay-accented chat window stays on warm paper. After the local job stalls at 1%, a zoom through the console reveals six projects rendering together. The center tiles move aside to leave a clear space for the closing logo.

- Fonts: local `@font-face` with **literal family names** (Hanken Grotesk, Spline Sans Mono, Galaxie
  Copernicus) pointing to `fonts/`. cqw units; root is `container-type:size`.

- Assets in `assets/`: `pet-typing.mp4` (Claude pixel-pet), `hyperframes-dark.svg` (HeyGen·HyperFrames
  lockup), `claude-thinking.json`/`.lottie`, fonts in `fonts/`.
