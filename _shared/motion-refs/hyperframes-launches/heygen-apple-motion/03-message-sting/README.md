# HeyGen — message sting

A 12.8-second square sting built entirely in one HTML file. A stack of video
tiles flips into a chat: the agent thinks, a message asks *"Can we add these
assets?"*, a plus button answers, a b-roll card gets grabbed and docked, the
HeyGen app grows a store listing, agent status cards conveyor through, and the
film closes on a text selection: **Keep creating**.

No video, no image sequences. Every pixel is DOM + SVG driven by a single
paused GSAP timeline, so it renders deterministically at any resolution.

```
720 × 720 · 12.83 s · 30 fps · silent
```

## What's interesting about it

**Every scene change is a shared-element morph.** There are no cuts and no
crossfades between scenes — one object always carries the eye across:

- the card stack collapses edge-on (`scaleX → 0`) and the chat bubble unfolds
  from the same axis;
- the camera **zooms through the middle typing dot**, which becomes a circle of
  scrambled glyphs (nine long strips sliding continuously in alternating
  directions);
- the glyph circle condenses into a dot that inflates into the send bubble;
- the bubble does a diagonal edge-on flip and unrolls as the plus icon;
- the grabbed b-roll card shrinks into the exact rect where the app icon lands.

**One easing law.** Entries are exponential-out with long tails, exits are
exponential-in, stated once as explicit functions at the top of `index.html`
(GSAP's built-in `"expo"` is a different polynomial — the explicit form keeps
entry and exit velocity mirror-symmetric across each seam).

**Velocity-matched motion blur.** Blur ramps in with acceleration
(`power2.in`, peaking exactly at each seam) and clears with deceleration.
One subtlety: CSS `blur()` scales with the element's transform, so the zooming
wrapper carries a raw 2.2px that reads as ~18px at ×8 scale.

**The status-card conveyor.** Each card surfaces near the frame bottom and
rides up to its slot on a long deceleration; the "rise" of the whole stack is
actually a scale about a bottom-right origin, followed by a linear drift while
cards accelerate off the top — three cheap transforms that read as one
organic crane move.

## Make it yours

- **Brand color** — search `#00c3ff` (accent) and `#10121a` (ink).
- **The message** — `#d-msg` in the markup.
- **The tiles and cards** — swap the JPEGs in `assets/` (the opening tiles,
  the draggable card, and the two status-card thumbnails), and edit the
  `CARDS` / `HROWS` arrays at the top of the script for copy and layout.
- **The closer** — the `#i-keep` / `#i-listen` spans ("Keep creating").
- **Fonts** — ships with Inter; drop any variable font into `assets/fonts/`
  and update the single `@font-face`.

The archival photographs are public-domain expedition images (M. A. Stein,
1900s) used as placeholder content — replace them with your own footage stills.
