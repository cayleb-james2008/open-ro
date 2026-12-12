---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-014: Pixel-art characters are animated frame by frame from the owner's 4x4 reference sheet (ACL and pixel art only)

- Date: 2026-12-11
- Accepted by Cayleb. His words: "You have a lot more control if you're just making every single character frame yourself and thinking like a sprite sheet artist"; "switching Open Code over to that and switching the workflow over to that"; on sheets, "make them 4x4, bro. I just try to fit everything in for that character with the thought that it's just a reference sheet now". After the side-by-side GIFs of Grade 4 Curse (Omni clip left, frame by frame right): "Make it the default". Scope, his words: "frame by frame is only the default for acl/making pixel art".
- Scope: Anime Card Legends and pixel-art character animation in any Open-Ro game. Other art styles, other games' illustrated or card workflows, voxel/3D models, VFX models and environment loops keep their own routes.
- What it is: his image tool draws a 4x4 reference sheet (`python3 scripts/pixel_keyframe.py layout` prints the prompt), `pixel_frames.py keysheet` slices it, and `pixel_keyframe.py animate` re-poses his own key drawings per frame (squash, stretch, lean, lunge, shake, blink, flash) and draws the character's own effects in code, always inside the frame. 8 to 12 drawn poses per action at 24 fps with holds. Free, a few seconds per action. Skill: `pixel-keyframe`.
- Why: Omni clips zoomed, clipped effects off screen, borrowed moves the character never uses, sent projectiles into hit reactions and ignored end frames. Graded on Grade 4 Curse by fresh graders: attack 8 vs Omni 3, hit 7 vs Omni 2, idle 6.5 vs Omni 6.
- Replaces, for pixel-art characters: the Omni route of ART-008/ART-009 as the default (Omni in Flow stays a fallback for an action the sheet can't cover), the 4x3 sheet (old 4x3 sheets still slice and animate), and ART-003's "rig tweens shipped as frames" line for this route only (re-posed drawings of his own keys are the frames; crossfades and morphs stay ruled out, and `check` still fails copied frames).
- Keeps: ART-002 (128 px, bosses 192), ART-003's 8 to 12 drawn poses with holds, ART-005 (real characters in show outfits, never invented ones), ART-006 (clean frames), ART-007 (nothing clips), ART-011's effect rules (own moves only; hit = the character reacting, nothing flying in).
- Enforced by: `pixel_keyframe.py animate` (exit 1 on palette, fringe, feet, height, edge gap or repeated drawing), a fresh grader per action, `pixel_keyframe.py compare` GIFs for his look.
