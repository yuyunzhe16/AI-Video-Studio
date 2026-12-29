# HyperFrames launch — early beat schedule

These timings document a 51.60-second cut. The [release notes](README.md) describe a shorter edit.

| Beat | Composition | Start → End | Master dur | VO |
|---|---|---|---|---|
| Intro | `intro.html` | 0.00 → 6.95 | 6.95s | "Imagine you could make videos like this." + 1s silent gap + "Your agent already can — just give it HyperFrames." |
| Proposition | `proposition.html` | 6.95 → 10.59 | 3.64s | "Open source. HTML in, video out." |
| Flex CSS | `flex-css.html` | 10.59 → 12.30 | 1.71s | "CSS animations." |
| Flex GSAP | `flex-gsap.html` | 12.30 → 12.97 | 0.67s | "G-Sap." |
| Flex Lottie | `flex-lottie.html` | 12.97 → 14.09 *(visible to 14.10)* | 1.12s | "Lottie." |
| Flex Shader | `flex-shader.html` | 14.10 → 15.30 | 1.20s | "Shaders." |
| Flex Three.js | `flex-threejs.html` | 15.30 → 16.51 | 1.21s | "Three.js." |
| Anatomy | `anatomy.html` | 16.51 → 25.05 | 8.54s | "A div is a keyframe… JavaScript is your animation engine." |
| Thesis | `thesis.html` | 25.05 → 28.87 | 3.82s | "Anything a browser can render can be a frame in your video." |
| Flex drop | `flex-drop.html` | 28.87 → 29.23 | 0.36s | "Drop in" |
| Flex music | `flex-music.html` | 29.23 → 29.81 | 0.58s | "music," |
| Flex sfx | `flex-sfx.html` | 29.81 → 30.74 | 0.93s | "sound effects," (SFX: twinkle-glock at 29.87) |
| Flex footage | `flex-footage.html` | 30.74 → 31.57 | 0.83s | "footage" (videos: Frame 1.mp4, option2.mp4, Frame 3.mp4) |
| Flex "it" | `flex-it.html` | 31.57 → 31.72 | 0.15s | "— it" |
| Flex "all" | `flex-all.html` | 31.72 → 32.05 | 0.33s | "all" |
| Flex compose | `flex-compose.html` | 32.05 → 34.27 | 2.22s | "composes together." (A-roll: pill.mp4) |
| Engine | `engine.html` | 34.27 → 43.31 | 9.04s | "Your agent writes code… pixel-perfect, every time." |
| CTA | `cta.html` | 43.31 → 47.85 | 4.54s | "Give your agent the skill. Tell it what to make. Watch it build." |
| Close | `canvas-close.html` | 47.85 → 51.60 | 3.75s | "HyperFrames. Go make something." |

## Audio layers

| Element | Asset | Range | Vol | Notes |
|---|---|---|---|---|
| `#voiceover` | `voiceover_v3_gap.mp3` | 0.00–49.76 | 1.0 | v3 VO with 1s silent gap at ~3s for intro montage |
| `#underscore` | `musicfix.mp3` | 0.00–51.60 | 0.15 | Warm ambient pad under the whole video |
| `#sfx-click` | `twinkle-glock.mp3` | 29.87–31.40 | 0.2 | Tonal sparkle at "sound effects" beat, tail bleeds into footage |
| `#footage-frame-1` | `Frame 1.mp4` | 30.74–31.57 | — | Muted, B-roll |
| `#footage-frame-2` | `option2.mp4` | 30.74–31.57 | — | Muted, B-roll |
| `#footage-frame-3` | `Frame 3.mp4` | 30.74–31.57 | — | Muted, B-roll |
| `#compose-aroll` | `pill.mp4` | 32.05–34.27 | — | Muted, composed A-roll for flex-compose |

## Visual techniques

- **CTA beat** (`cta.html`) is a terminal workspace: `❯` zsh prompt + block cursor → types `npx hyperframes init` → scaffold output → types prompt. Preview panel slides in with mini composition assembly. Zoom-out exit.
- **Close beat** (`canvas-close.html`) is repurposed from the `ascii-lightning` project — full canvas-rendered ASCII art with procedural lightning, BFS crawl maps, 3-layer depth noise. Single `<canvas>` driven by a GSAP proxy. Canvas 2D only, no WebGL → safe for headless Chrome rendering.
- **Shader beat** (`flex-shader.html`) has a Canvas 2D fallback for headless Chrome. Renderer logs `GPU stall due to ReadPixels` during the shader segment, but output is fine — swap to 2D fallback only if that region looks stuttery in the final MP4.
- **Flex section ordering.** In v3 the flex compositions (CSS / GSAP / Lottie / Shader / Three.js) play BEFORE anatomy, not after. Anatomy copy was updated so "GSAP" became "JavaScript" — see `SCRIPT.md` v2→v3 table.
