---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-002: Characters at about twice the old pixel density: 128 px canvases, bosses 192

- Date: 2026-12-11
- Accepted by Cayleb. His words: "definitely like 2x the amount of pixels and generation effort. this is way too pixelated by default". The exact sizes (sprites about 112 to 120 px tall on 128, bosses about 168 to 180 on 192) are how that was applied; the game's `art/pixel_rules.json` holds the numbers.
- Why: the old 56 to 64 px kits read as too blocky next to the rest of the game.
- Rules out: drawing at 64 px and scaling up 2x (`pixel_frames.py check` fails "drawn on a 2x grid"); shrinking the sprite to make room for a swing (see ART-007: add canvas instead).
- Enforced by: `pixel_frames.py check` (`doubledShare`, `--min-height`), `pixel-animate-from-chatgpt` step 1.
