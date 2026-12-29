# HeyGen launch-video templates

Four HTML examples explore how interface elements carry motion across scene changes. The `hero/` sequence joins them with title cards.

## The templates

| | template | what it is | canvas |
|---|---|---|---|
| 01 | [`01-ui-sting`](01-ui-sting) | Sign-in card → a counter → a nav → a click → a menu → an endcard. The most structured of the four, and the easiest to map onto any product. | 720² · 10.8s |
| 02 | [`02-bouncy-ui`](02-bouncy-ui) | A prompt is typed and generated; the result arrives as UI that flips, threads and closes on a text selection. Springy, 3D, drop shadows. | 1080² · 12.1s |
| 03 | [`03-message-sting`](03-message-sting) | Tiles flip into a chat, a request is sent, a card is grabbed and docked, a store listing grows, status rows conveyor past. | 720² · 12.8s |
| 04 | [`04-generate-reel`](04-generate-reel) | A phrase is selected like text and submitted; a glass panel fills with progress; results arrive as a folder that gets pulled out and whipped off frame. | 720×1280 · 11.8s |

## What makes them feel expensive

Two decisions, applied everywhere, and both are worth stealing even if you never use these
files:

**One ease family.** Everything arriving uses the same curve; everything leaving uses its
mirror. Nothing overshoots, nothing is linear, nothing bounces on a stock `elastic`. Because
it is one family, moves that were never individually tuned still look like they belong.

**Matched vectors at every cut.** No scene settles before its cut and none starts from rest
after one. The outgoing element is still travelling when the frame changes, and the incoming
one enters already in flight on the same axis, in the same direction. That single rule is why
these read as one continuous camera move instead of a stack of scenes.

## Examples

Two variations of template 01 keep the timing and change the brand layer.

- [`examples/instagram`](examples/instagram) — light, `#0095F6`, Reels-shaped content, and
  Instagram's own outlined **+** button in place of the labelled pill.
- [`examples/spotify`](examples/spotify) — dark, `#1DB954`, listening minutes, a library nav.

## Before you publish anything from here

- **Fonts.** `01`, `04` and `hero` ship **TT Norms Pro**, a commercially licensed face. A
  licence to use it does not automatically cover redistributing the files. Confirm yours
  covers it, or delete `assets/fonts/` and the `@font-face` blocks — the stack falls back
  cleanly and the layout holds, because nothing measures text at runtime. `02`, `03` and both
  examples use open faces (Inter / Figtree, SIL OFL).
- **Footage.** `04` uses product demo clips featuring identifiable people. Swap them for your
  own before publishing.
- **Trademarks.** The marks in `examples/` are simplified redraws, not official assets, and
  those examples aren't affiliated with or endorsed by the brands they depict.

The source templates are silent.
