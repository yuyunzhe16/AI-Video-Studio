# Instagram UI sting

A 10.8-second square (720×720) product sting built in [HyperFrames](https://hyperframes.heygen.com):
a log-in card, a follower counter, a nav, a click, a create menu, an endcard — cut
together so it reads as one continuous camera move rather than seven scenes in a row.

Everything is one `index.html`. No build step, no framework, no sub-compositions.

## The two rules that make it feel fluid

Almost all of the "polish" in this piece comes from two decisions, applied everywhere.

### 1. One ease family

Every decelerating move uses the same curve, and every accelerating move uses its
mirror:

```js
const EO = (p) => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * p));   // arriving
const EI = (p) => (p <= 0 ? 0 : Math.pow(2, 10 * (p - 1)));  // leaving
```

Nothing overshoots, nothing is linear, nothing bounces. Arrivals decay toward their
target with a time constant around 0.13 s; exits accelerate away. Because it is one
family, moves that were never individually tuned still look like they belong.

> **Do not swap these for `ease: "expo.out"` / `"expo.in"`.** GSAP's built-ins of
> that name are a different polynomial and will shift every exit by 5–14 px.

### 2. Matched vectors at every cut

No scene settles before its cut, and none starts from rest after one. The outgoing
element is still travelling when the frame changes, and the incoming element enters
already moving on the **same axis, in the same direction, at a similar speed**.

`ledger.json` is that plan written down — one row per cut, with the axis and sign
each side must satisfy:

| cut | frame | out | in |
|---|---|---|---|
| logo → sign-in | 36 | rising | rising |
| sign-in → zoomed | 73 | leftward | leftward |
| zoomed → counter | 114 | rising | rising |
| counter → nav | 155 | rightward | rightward |
| nav → create | 210 | pulling back (scale ↓) | pulling back (scale ↓) |
| menu → endcard | 305 | pulling back (scale ↓) | pulling back (scale ↓) |

If you re-time a scene, fix its neighbours' vectors too — that is the whole trick.

---

## Scene map

| # | frames | what happens |
|---|---|---|
| A | 1–35 | Lockup fades up and grows. Mark and wordmark **counter-bounce** in antiphase, then the whole thing rises out of frame, accelerating. |
| B | 36–72 | Sign-in card enters from below, a gloss sweeps the primary button, the card exits left. |
| C | 73–113 | The same card at 1.53×, entering from the right still moving left. The email types in. Rises out. |
| D | 114–154 | Follower card rises in, the number runs 0 → 5,278 on an odometer, exits right. |
| E | 155–209 | Nav rows waterfall in from the left, staggered. A cyan highlight makes one continuous move from the first row to the third. |
| F | 210–304 | The outlined **+** button arrives oversized and contracts, its plus rotating a quarter turn as it lands. A cursor walks in and clicks; the click opens the menu; the group nudges aside to give the menu the frame. |
| G | 305–325 | "Made with" + lockup lands. The landing kicks the pair apart and they settle back; a shimmer runs through the mark. |

---

## Techniques worth stealing

**The counter-bounce (scenes A and G).** A two-part mark reads as alive if the parts
move against each other instead of together. Both scenes drive a damped spring and
give one part `+A` and the other `−A`:

```js
const A = 19 * Math.exp(-t / 0.279) * Math.sin((2 * Math.PI * t) / 0.5);
```

On the endcard, "Made" and "with" are separate spans on a 2-frame stagger of that
same spring, so the label has life instead of sliding as one block.

**Stamp choreography, ease physics.** Anything that is a *curve* is a tween. Anything
that is a *decision* — the typing rhythm, the odometer values, the highlight's path
through the nav — is stamped frame by frame with `tl.set(...)`, which keeps it exact
and seek-safe under the renderer.

**Uneven on purpose.** The nav rows are not evenly spaced and the typing is not evenly
timed (three characters land on double frames). Perfect regularity reads mechanical.

**Derived blur.** Fast moves carry a blur that ramps with the same ease as the motion,
so it peaks exactly when the element is fastest.

**No idle motion.** Nothing floats, breathes, or pulses to fill time. Pause on any
frame and something is mid-flight.

---

## Making it yours

Most edits are data, not code.

- **Copy** — the strings in `NAV`, `MENU`, `MAIL`, and the card markup.
- **Nav labels** — `NAV[].w` is the row's rendered text width (its off-screen start)
  and `NAV[].pw` is where the highlight rests on it (text width + 46). Change a label,
  render once, measure, paste the two numbers back. The highlight's stamped track is
  re-anchored onto them, so relabelling never disturbs the timing.
- **The counter** — replace the `AMT` array. The last digit carries a permanent
  vertical smear (an SVG `feGaussianBlur` with `stdDeviation="0 2.1"` — a CSS blur is
  isotropic and reads wrong for a rolling digit).
- **Colour** — `#0095f6` accent, `#262626` ink, `#fafafa` ground, `#dbdbdb` hairlines.
- **The create affordance** — this example uses an icon-only outlined squircle rather
  than a labelled pill, so three numbers move together: the button's own box, the
  menu's `left`/`top` (it has to open off the button's corner instead of over it), and
  the group nudge that re-centres the menu afterwards. Change one, change all three.
- **Entry scale** — `#f-btn` enters from `scale: 3` rather than the ~1.56 a wide pill
  uses. A small icon needs a bigger multiple or the cut from the full-frame nav reads as
  a drop in mass. Raising it trades velocity match at that seam for presence; the
  direction of travel (both sides shrinking) is what actually has to hold.
- **Length** — the whole film is keyed off `F(n)`. Retiming means moving frame numbers,
  and re-checking the seams either side of anything you move.

Nothing measures text at runtime, on purpose: `measureText` in the browser races font
loading and hands back fallback metrics. Measure from a render, bake the number.

---

## Fonts

`assets/fonts/` ships **Inter** (SIL OFL). It is an open licence, so this example
is redistributable as-is — swap in your own face by replacing the file and the single
`@font-face` block at the top of `index.html`.

The face is registered under a private family name rather than its real one. That is
deliberate: the renderer silently aliases system font names and hands you a substituted
face with no error.

## Trademarks

The mark in `assets/` is a simplified geometric redraw, and the wordmark is set in the
open face above rather than traced from the real logotype. This is a motion-technique
demo, not an official Instagram asset, and it is not affiliated with or endorsed by Instagram.
Swap `assets/instagram-mark.svg` and the strings in `index.html` for your own brand before shipping
anything real.

## Notes

- Timings assume 30 fps. `F(n) = (n - 1) / 30`; clip boundaries sit just *below* their
  frame time (`1.166`, not `1.1667`) so the incoming scene owns that frame.
