---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-006: No green fringe, no ghosted or overlaid frames

- Date: 2026-12-10 to 2026-12-11
- Accepted by Cayleb. His words: "animations are still choppy/there are overlayed frames + green outlines". The rest of the list (soft or blurry pixels, lost colours, feet sliding, size drift) comes from his other corrections, relayed by the coordinator on Dec 11.
- Why: they show at a glance in game and make the cast look unfinished.
- Rules out: a key colour near the character's palette, key-colour edge pixels, smooth resizing of the art, overlaid or blended poses, frames that change size or slide.
- Enforced by: `pixel_frames.py check` (`keyResidue`, `softAlpha`, `ghost`, palette loss, speckle, `--planted` slide, scale drift), `pick_key` (never a key close to the palette).
