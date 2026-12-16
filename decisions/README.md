# Decisions

Cayleb's rulings on the art, one file each. Every agent doing art for an Open-Ro game reads these before it starts: they are his judgment, and the skills and checks follow from them. A file changes only when he changes his mind, and the new file says which one it replaces.

| Id | Decision |
|----|----------|
| [ART-001](ART-001-no-paid-pixellab.md) | No paid PixelLab plan: the free route has to match PixelLab, at one consistent quality across the cast |
| [ART-002](ART-002-sprite-size.md) | Characters at about twice the old pixel density: 128 px canvases, bosses 192 |
| [ART-003](ART-003-drawn-poses.md) | 8 to 12 drawn poses per action at 24 fps, with holds |
| [ART-004](ART-004-no-chatgpt-frames.md) | No ChatGPT image generation for animation frames |
| [ART-005](ART-005-real-ip-show-outfits.md) | Real anime characters only, in covered outfits from the show, never invented ones |
| [ART-006](ART-006-clean-frames.md) | No green fringe, no ghosted or overlaid frames |
| [ART-007](ART-007-no-clipping.md) | Nothing clips out of frame, neither the character nor any effect |
| [ART-008](ART-008-keypose-sheet-omni.md) | A start/end pose sheet from his image tool, Omni 1.2 Flash in Flow draws the motion between |
| [ART-009](ART-009-whole-action-omni-clips.md) | One Omni clip per whole action from its start key; the end pose is a note, not a reject (changes part of ART-008) |
| [ART-010](ART-010-locked-camera.md) | Convert locks the camera: each pose keeps the start key's body size (within 1.1x) and planted feet stay within 2 px |
| [ART-014](ART-014-frame-by-frame-pixel-default.md) | ACL and pixel art only: characters animated frame by frame from his 4x4 reference sheet (`pixel-keyframe`), replacing the Omni route as the default there |
| [ART-015](ART-015-effect-layer-and-cover-check.md) | Attack effects are their own layer at the sprite's pixel size and palette; bodies that read as uncovered are flagged and redrawn with a robe or the show outfit |
| [ART-016](ART-016-cinematic-one-shot-frames.md) | Team-ups, ultimates and cutscenes play as a clip in a pop-up panel (or frame by frame in game); every cinematic starts from reference images and one image holding both its start and end frames, checked before it runs |
| [ART-017](ART-017-code-drawn-characters-option.md) | Proposed, not accepted: code-drawn pixel characters (`code-sprites`) as a route with no image generation |
| [ART-018](ART-018-real-ip-always.md) | Real IP characters in every game and asset; zero IP refusals; no agent narrows it (owner, 16 Dec) |

- [ART-011](ART-011-prompt-and-pass-rules.md): Omni prompt rules (own-move effects on attack/skill/ultimate, wide padded framing, hit recoil-only) and the pass rule (start match + clearly same character + nothing cut off; size/foot drift reported, Cayleb's eye final).
- [ART-012](ART-012-padded-framing-parallel-seeds.md): padded framing (`prep --roomy`: key small and low on a larger canvas), `edgeTouch` flag with rerun-only-those, parallel Flow generations, one seed per move unless framing/prompt rules break, timeouts everywhere.
- [ART-013](ART-013-ingredients-route.md): Ingredients route — start and end poses as padded ingredients, prompt from first pose to second, wide locked shot; Finger Bearer attack test first, roster switch after Cayleb's look.

Format: id, the decision as the title, date, who accepted it, why, what it rules out, and where it is enforced.
