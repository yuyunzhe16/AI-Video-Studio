# HeyGen × Stripe — 38.7-second sequence

| Scene (comp) | data-start | dur | What | VO it covers |
|---|---|---|---|---|
| open-aroll | 0 | 5.4 | **James in the green window** (our treatment), swipe off ~4.95 | S1 "Video generation provisioned from the CLI" + S2 "It's never been easier to build a product" |
| lockup | 5.0 | 3.9 | "Introducing HeyGen + stripe" — slower-in, **slowly grows**, **speed-ramp explode** | S3a/b "With Stripe Projects and the HeyGen CLI, an agent can create its own account" |
| commands | 8.8 | 4.6 | **"Three commands"** + green orb; orb rests on the "s", **clicks on "video" (~12.85)**, swipes | S3c/d "get a capped budget… and create a finished launch video" |
| terminal | 13.3 | 13.7 | **3 step-cards interleaved w/ typed terminal**: card→term ×3, slow bar, big "rendering…done", morph→swipe up | (music-only middle — no VO) |
| rotary | 27.0 | 5.25 | "The agent **discovers / provisions / generates / pays**" — verbs **roll onto each spoken word** | S4 "The agent discovers, provisions, generates, and pays through Stripe projects" |
| close (aroll-rise) | 32.25 | 3.3 | **James window slides up** into final position by 32.7, delivers line, **last frame freezes** | S5 "Now agents can build with video autonomously" |
| endcard | 35.0 | 3.7 | **white screen** (crossfades in over the frozen avatar window = fade-to-white together). *User will add the logo.* | — |

## Transition timing

- open→lockup: window swipe reveals lockup (both dev bg).
- lockup→commands: **crossfade @ 8.5** (dev→sunburst colorway change; this one IS a crossfade).
- commands→terminal: continuous sunburst; terminal slides in after the orb click.

Hard cuts at 27.0 and 32.25 seconds join matching background frames. At 35 seconds a white layer fades over the frozen presenter.

**The 3 step-card labels** (in `terminal.html`): Step 1 "Add agent from Stripe project" · Step 2 "Install the agent"
· Step 3 "Generate videos". Step pill + big bold dark headline on sunburst, slide in/out (V12 style).
Terminal prompt text = V12's `--prompt "HeyGen <> Stripe Product Launch"`.

## Narration and background

- **39s `narration-v7.mp3`** = the new A-roll VO **re-spaced into two blocks** to match V12's pacing:
  Block A (S1+S2+S3) at 0–13.3 · **silent middle 13.3–27** (music carries the terminal) · S4 at **27.0** · S5 at **32.7** ·
  padded to 38.7. Built with `ffmpeg` `atrim`+`adelay`+`amix`, **with `afade` edge-fades on each chunk** (kills the
  click/pop at "The agent discovers" — do NOT drop the fades).
- **24s `narration-v7c.mp3`** = JR's full continuous audio (`apad` to length).
- **VO word timings (block A = raw JR times):** S1 0.06–3.08 · S2 3.15–4.96 · S3a "With Stripe…CLI," 5.04–7.08 ·
  S3b "an agent…account," 7.13–8.74 · S3c "get a capped budget…over," 8.79–11.24 · S3d "and create a finished launch
  video." 11.29–13.30 (**"video" ≈ 12.8**). S4 raw 13.36–18.55 (→ placed at 27.0; discovers 27.55 / provisions 28.47 /
  generates 29.22 / pays 30.14). S5 raw 18.85–21.0 (→ placed at 32.7).

**A-roll segments (in `assets/`, cut from JR_Final — same source as the audio so lip-sync is exact):**
- `aroll-v7-open.mp4` = `JR[0:5.5]` (open window, S1+S2; James held through "build a product").
- `aroll-v7-close.mp4` = `JR[18.4:21.0]` **+ 0.7s frozen tail baked in** (`ffmpeg … tpad=stop_mode=clone:stop_duration=0.7`).
  The 0.45s pre-speech lead-in lets the window slide up *before* he says "Now"; placement keeps lip-sync exact.

**Backgrounds:**
- `bg-dev-loop.mp4` — moving dev plate (transcoded from the ProRes `greem BG.mov`; ProRes won't decode headless).
- `bg-stripe.png` — sunburst (animated with a slow GSAP scale/drift in commands + terminal).
- **Continuity rule:** every dev-bg video's `data-media-start` = its scene's film `data-start`, so the loop position maps
  to film time → adjacent dev scenes show the identical frame at a cut → **hard cuts are seamless**.
