---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-003: 8 to 12 drawn poses per action at 24 fps, with holds

- Date: 2026-12-11
- Accepted by Cayleb. Offered 8 to 12 drawn poses played at 24 fps with holds, or 24 fully drawn frames, he answered "well go with that then" and "the 8-12".
- Open: he then picked the PixelLab goblin, which has 16 drawn poses. Whether 8 to 12 is a hard cap is being asked; until he answers, 16 real drawings (never copies) is treated as within this ruling.
- Why: earlier kits had too few drawings and the attacks read as a still image thrown at an enemy.
- Rules out: padding an action with copied frames (`check` fails "same drawing as frame N; use a hold"), code-made in-betweens (crossfades, morphs, rig tweens shipped as frames), fewer than 8 drawings for an attack.
- Enforced by: `pixel_frames.py check` (`repeatOfPrevious`), `pixel_frames.py play` (holds in the timeline), `--poses` in `pixel_from_video.py convert`.
