# ART-003: 8 to 12 drawn poses per action at 24 fps, with holds

- Date: 2026-12-11
- Accepted by Cayleb as part of handing over the art method ("coherent animation", recorded with his Dec 11 handover). The PixelLab goblin he picked has 16 drawn poses, so 16 sits inside this ruling: more real drawings, never copies.
- Why: earlier kits had too few drawings and the attacks read as a still image thrown at an enemy.
- Rules out: padding an action with copied frames (`check` fails "same drawing as frame N; use a hold"), code-made in-betweens (crossfades, morphs, rig tweens shipped as frames), fewer than 8 drawings for an attack.
- Enforced by: `pixel_frames.py check` (`repeatOfPrevious`), `pixel_frames.py play` (holds in the timeline), `--poses` in `pixel_from_video.py convert`.
