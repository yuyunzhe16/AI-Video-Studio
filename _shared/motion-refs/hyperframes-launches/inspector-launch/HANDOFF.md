# Inspector — motion of the background

The first visible movement starts within 0.2 seconds. The halftone field moves throughout the sequence and leads each transition by about 0.1 seconds. The outgoing scene accelerates into blur and the new scene slows in the same direction.

## Current Implementation State

`index.html` currently has:

- A global halftone canvas behind every scene.
- The halftone canvas was changed to an oversized plate (`4320x3300` CSS size, painted from a larger canvas) so large background shifts do not reveal blank frame edges.
- Scene content is wrapped dynamically in `.stage` wrappers for cut-the-curve stage motion.
- 14 current scenes:
  1. Creating video should be easy.
  2. AI gets you moving.
  3. Close isn't final.
  4. Claude-style prompt.
  5. Prompt firehose.
  6. Move this left 20px.
  7. Slow the curve by 20%.
  8. Change caption to "Ship it."
  9. Screen Studio placeholder.
  10. Edit the video directly.
  11. Inspector map.
  12. Change what you SEE.
  13. Prompt less. Shape more.
  14. HyperFrames Inspector placeholder lockup.
