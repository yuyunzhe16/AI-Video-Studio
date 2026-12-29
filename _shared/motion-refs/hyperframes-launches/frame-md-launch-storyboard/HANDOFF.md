# frame.md — translating a design system into motion

A workflow on **hyperframes.dev** where people upload their `design.md` and we convert
it into a **`frame.md`**. The conversion keeps what design.md is *good* at (defining a
brand language through color, typography, approach) but **reframes it for video output**
— which is NOT supposed to look like screens / UI / decks.

## 10-Beat Arc (from storyboard draft)

| # | Beat | VO (short) |
|---|------|-----------|
| 1 | Hook | "When you ask an agent to make motion graphics from a web design spec, it often builds a presentation." → full-frame `Why do AI videos look like slides?` |
| 2 | **Diagnosis** | "That's not random. Most design specs were written for websites and products. They describe buttons, cards, navs, grids, spacing." |
| 3 | The Missing Layer | "But a video agent needs different instructions… 16:9 frame, how long a message lives, what moves, what needs scale, what deserves silence." |
| 4 | Product Reveal | "So we built `frame.md`." |
| 5 | Definition | "It takes the brand language from `design.md` and translates it into video-native direction." |
| 6 | UI Flow | "Paste a design spec. HyperFrames reads it, interprets it, generates a frame language your agent can direct from." |
| 7 | Text Becomes Motion | "A paragraph like 'hero band with spotlight and terminal' stops being documentation. It becomes a scene plan." |
| 8 | Contrast | "Without it, agents arrange the brand like an interface. With it, they compose the brand like a film." |
| 9 | Ownership Moment | "This is not a prettier design file. It's a new format for video agents." |
| 10 | Close | "design.md tells us what the brand is. frame.md tells us how it moves." |

## Scene 02

**Architecture (per agreed plan):** ONE composition, one continuous timeline. The doc in 2A–2C is the SAME element as 2D — a `#cam` wrapper zooms ~6× into the top-left headings, then zooms OUT to reveal the full doc. The doc became ONE consistent markdown file (DESIGN.md = H1 46px, ## Style Prompt = H2 38px) so the zoom is seamless (differs slightly from the static sheet's separately-tuned 2A-2C vs 2D — expected).

**Morph chain:** modal build (0–2.5) → camera zoom-out + pills pop (2.5–4) → 2D hold (4–5) → 3D tilt + terms travel to depths + frags emerge (5–6.2) → resolve to web UI (6.35–7.5) → 2F hold → reflow: `#win` grows to full-bleed + `#hero`/`#brand` reposition into slide + kicker/sub/pagenum fade in (8.7–10) → 2G hold. Shared persistent elements: `#doc` (2A–2E), `.term` words (2D→2F), `#hero`+`#brand` (2F→2G).

**Camera zoom constants** (tune to match 2A-2C framing): in script, `ZOOM = {x:-2861, y:-506, scale:6}`.

The vertical word *Written* occupies about a third of the frame. The three letters in *for* follow the corner in a tight arc. The same document stays on screen through the move from a flat view to a tilted one.
