# iPhone and prompt panel — motion study

## Current Composition

The composition is currently `7.5s`.

It has two major sections:

1. A 3D iPhone over the supplied video background.
2. A zoomed prompt-box scene that types the HyperFrames update command and clicks the real orange send button.

The iPhone section uses:

- `models/iphone.glb`
- `assets/bg.mp4`
- `assets/pointing-finger-clean.png`
- `captures/heygen-mobile/screen-strip.png`

The phone screen uses the captured HeyGen mobile page strip. The scroll is driven by `S.scroll` and currently goes near the bottom of the captured page:

```js
tl.to(S, { scroll: 0.9, duration: 2.45, ease: "power1.out" }, 2.05);
```

## Current Animation Beats

Phone / hand sequence:

- Phone starts below frame and slides up.
- Large angled finger enters from the lower right.
- Finger swipes up.
- Phone begins spinning during the swipe.
- Phone scroll continues through the spin.
- Phone push-in/rotate happens after the spin.
- Phone exits left into the prompt scene.

Prompt transition:

- Phone exit starts around `4.04s`.
- Prompt scene starts around `4.08s`.
- Phone opacity fades quickly now so it does not show through the prompt box:

```js
tl.to("#theater", { opacity: 0, duration: 0.18, ease: "power2.out" }, "phoneExit");
```

Prompt scene:

- Prompt app starts zoomed in:

```js
gsap.set("#prompt-app", { scale: 3.15, x: 560, y: -120 });
```

The on-screen command is `npx hyperframes upgrade`.

- The camera pan now uses one continuous accelerating move:

```js
tl.to("#prompt-app", {
  x: -1260,
  duration: 1.6,
  ease: "power1.in"
}, 4.13);
```

- The surrounding prompt UI fades/blurs away around `5.41s`.
- The real `.prompt-send` button scales and moves while the cursor approaches.
- The cursor clicks the actual `.prompt-send` button. There is no fake button clone anymore.

Current send button/cursor cluster:

```js
tl.to(".prompt-send", {
  x: 0,
  y: -95,
  duration: 0.22,
  ease: "power2.out"
}, 5.51);

tl.to(".prompt-send", {
  scale: 3,
  boxShadow: "0 12px 34px rgba(217, 119, 87, 0.42)",
  duration: 0.22,
  ease: "power3.out"
}, 5.51);
```

## Camera transitions

- Cut-the-curve transitions should feel like matched fast position/blur handoffs.
- Avoid opacity popping: opacity often needs to be separated from position/blur.
- Avoid mechanical linear camera motion. The prompt camera pan should feel like it starts with typing and ramps into the send-button action.
- The prompt send button must be the real `.prompt-send` element, not a clone.
- When scaling the send button, clear the surrounding prompt UI rather than masking the button with a fake overlay.
