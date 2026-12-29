# Inspector — 12.75-second logo study

A spring-driven logo entrance becomes an interface demo. The cursor that selects the lettering also carries it off screen. The halftone field spans the entire movement.

| Track | Element | data-start | data-duration | What it is |
|---|---|---|---|---|
| 0 | `#halftone-bg` | 0 | 12.75 | Oversized halftone plate (same shader) |
| 1 | `#green-flash` | 0 | 1.33 | Dark-green overlay that fades to reveal the halftone |
| 2 | `#logo-container` | 0.42 | 5.00 | HyperFrames wordmark fly-through (spring-physics) |
| 3 | `#inspector-text` | 1.42 | 10.83 | "Inspector" letters stagger in beside the logo |
| 4 | `#mag-glass` | 2.75 | 2.00 | Magnifying-glass lens scan over "Inspector" |
| 5 | `#selection-highlight` | 5.58 | 6.67 | Cyan text-selection rect drawn by the cursor |
| 6 | `#cursor` | 5.58 | 6.67 | macOS-style pointer that selects + interacts |
| 7 | `#inspector-panel` | 6.92 | 5.33 | Inspector property panel slides in from the right |
| 8 | `#color-picker` | 7.92 | 1.33 | Color swatch opens, picks coral |

## Beat sheet

1. **0.00–0.25s** Background warp — flat green → halftone field
2. **0.25–0.85s** Logo flies through camera, spring-settles
3. **0.85–1.65s** Logo slides left, "Inspector" assembles from the right
4. **1.65–2.85s** Magnifying glass scans across "Inspector"
5. **2.85–3.35s** Camera zooms into "Inspector"
6. **3.35–4.15s** Cursor enters, drags-selects the letter `t`
7. **4.15–8.x** Inspector panel opens, color/font controls demonstrate
8. **~8.x–12.75** Hand-off: cursor drags the text off-screen leftward to exit
