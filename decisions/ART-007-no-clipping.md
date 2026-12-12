---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-007: Nothing clips out of frame, neither the character nor any effect

- Date: 2026-12-11
- Accepted by Cayleb. His words: "Also I wanna ensure no clipping of any effects outta frame/characters".
- Why: a weapon, slash or spark cut off by the canvas edge shows a hard straight line in game. The earlier LTX attack ran off the top, and the PixelLab goblin attack cuts the club off at the left edge in frames 10 to 13.
- Rules out: any frame whose art or effect comes within 2 px of its canvas edge; shrinking the art to fit (give it canvas instead, ART-002).
- Enforced by: `pixel_frames.py check` (`edgeGap`), `pixel_puppet.py canvas` and `render`, `pixel_from_video.py convert` (outside-canvas limit), `ui_motion_forge.py build` (`edgeClip`), `pixel_loop_forge.py pixelfx render`.
