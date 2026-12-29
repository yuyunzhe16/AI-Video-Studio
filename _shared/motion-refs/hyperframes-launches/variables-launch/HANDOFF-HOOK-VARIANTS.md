# Intro variants for a vertical talking-head shot

The hook lasts three seconds of a ten-second shot. A masked subject passes in front of the headline. Once the type clears, the speaker continues in the same frame.

The layering order (bottom to top):
1. **Background video** (z-index: 1) — original source or bg plate
2. **Behind-text layer** (z-index: 10) — large hook text positioned at face/torso level
3. **Subject video** (z-index: 20) — transparent WebM from remove-background
4. **Front-text layer** (z-index: 30) — optional smaller captions in front

Key CSS structure from the reference:
```css
#bg-video       { position: absolute; inset: 0; z-index: 1; object-fit: cover; }
.behind-caption { position: absolute; inset: 0; z-index: 10; pointer-events: none; }
#subject-video  { position: absolute; inset: 0; z-index: 20; object-fit: cover; }
.front-caption  { position: absolute; inset: 0; z-index: 30; pointer-events: none; }
```

## Three copy options

- "Stop scrolling..."
- "POV: you found it"
- "I used to think..."

## Typography

- Inter (400) for body text
- Playfair (800) for editorial emphasis
- Instrument Serif (400) for elegant italic
