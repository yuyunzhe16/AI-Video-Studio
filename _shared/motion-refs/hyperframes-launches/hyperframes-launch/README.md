# HyperFrames Launch Video

The example combines a glass opening, a fast montage of animation techniques and a vertical view of the rendering pipeline.

- **Duration:** 49.77s
- **Resolution:** 1920×1080 @ 30fps
- **Structure:** 1 root composition (`index.html`) + 17 sub-compositions wired together
- **Techniques on display:** CSS animations, GSAP, Lottie, shaders, Three.js, footage compositing, captions, SFX

## Project layout

```
index.html            Root composition — timeline, audio tracks, sub-composition slots
compositions/         Sub-compositions referenced from index.html
  glass-intro.html    Opening sequence (figma-glass-frame, ~15s)
  flex-*.html         The "drop in X" montage — CSS, GSAP, Lottie, shaders, Three.js…
  thesis.html, cta.html, engine.html, …
assets/               Video, audio, and image media
meta.json             Duration, resolution, fps
HANDOFF.md            Production notes — what was changed, why, what's still open
SCRIPT.md             Voiceover script
STORYBOARD.md         Scene-by-scene direction
```

## Notes on this project

- The soundtrack is the voiceover, the spoken intro clip (`beat4-clip.mp4`, unmuted) and `assets/music.mp3`, the music bed with its two sound effects, recovered from the published render because its source file was never committed.

## License

The HyperFrames framework is [Apache 2.0](https://github.com/heygen-com/hyperframes/blob/main/LICENSE). This repository's composition source and media are published for reference use.
