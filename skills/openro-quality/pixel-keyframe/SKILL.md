---
name: pixel-keyframe
description: Use when animating a pixel-art character, goon or boss for an Open-Ro game frame by frame from the owner's own 4x4 (or older 4x3) reference sheet, with no video model: slice the sheet into key drawings, re-pose them per frame like a sprite artist (squash, stretch, lean, lunge, shake, blink, hit flash), and draw the character's own effects in code, always inside the frame. Free, a few seconds per action, repeatable. Also when a Flow/Omni clip zooms, clips, borrows moves or ignores its end frame.
---

# Frame-by-frame pixel animation from the owner's reference sheet

Status: **the default for Anime Card Legends and for pixel-art character animation** (ART-014). owner(2026-12-11), after the side-by-side GIFs on Grade 4 Curse: "Make it the default"; scope: "frame by frame is only the default for acl/making pixel art". Other styles, card illustration, voxel/3D and VFX keep their own routes. The Omni route in `pixel-animate-local` is now a fallback for an action the sheet can't cover.

owner(2026-12-11): "You have a lot more control if you're just making every single character frame yourself and thinking like a sprite sheet artist." "I just try to fit everything in for that character with the thought that it's just a reference sheet now" (4x4 sheets). His Omni corrections this route answers by construction: effects only from the character's own moves, effects fully on screen, a hit is the character reacting with nothing flying in, the end pose is always reached.

What this route is and is not:
- The owner's image tool draws the character (his 4x4 reference sheet). Code never draws the character from scratch: every frame is one of his key drawings, re-posed (inverse-mapped nearest-neighbour warp with the feet rows locked), re-outlined in the sheet's own outline colour and kept on the sheet's palette.
- Effects (cursed energy aura, bite jaws, energy knocked out on a hit, claw sweeps, speed lines, dust) are drawn in code as outlined pixel art in a small effect palette, matched to the character's own moves from its cast-map entry.
- ART-014 replaces ART-003's "rig tweens shipped as frames" line for this route only: re-posed drawings of his own keys are the frames. Crossfades and morphs stay ruled out.

## Steps

1. **Sheet.** Ask the desktop (his image tool) for a 4x4 sheet with the layout in `keypose_layout_4x4.json`. Print the prompt with `python3 scripts/pixel_keyframe.py layout`. The layout keeps chains of poses one step apart (wind-up, launch, strike, follow; hit, recover): the animator only nudges between neighbouring drawings, so the smaller each jump between cells, the less the animation snaps. Old 4x3 sheets still work (the 4x3 layout is in `pixel-animate-local/keypose_layout_4x3.json`; recipes find the right pose under either name).
2. **Keys.** `python3 scripts/pixel_frames.py keysheet sheet.png --layout skills/openro-quality/pixel-keyframe/keypose_layout_4x4.json --rules <game>/art/pixel_rules.json --class goon|hero|boss -o art/<name>/keys`, then `python3 scripts/pixel_keyframe.py defringe art/<name>/keys` (removes the magenta-tinted edge pixels the image tool leaves and drops them from the palette).
3. **Recipe per action.** Start from `recipes/` (`idle_breathe`, `attack_lunge_bite`, `hit_recoil`). A recipe is a list of drawn poses: which key, how many 24 fps ticks to hold it, and how to re-pose it: `sy`/`sx` squash and stretch, `lean` (% of height, toward the head), `chest`, `head` (px), `fwd` (% of height toward the facing side), `up`, `shake`, `blink` (0..1), `flash`, `airborne`, plus effects `[name, phase, {opts}]`: `aura`, `bite`, `claw`, `streaks`, `dust`, `wisps`. Keep 8 to 12 drawn poses per action (ART-003). Pick effects from the character's own moves in its cast-map entry; a hit gets recoil and energy leaving the body only.
4. **Render.** `python3 scripts/pixel_keyframe.py animate art/<name>/keys --recipe recipe.json --name <name>_<action> -o art/<name>/<action>`. It renders on a padded work canvas so no effect is ever cut, trims back evenly while every frame keeps at least 4 px of clear border (ART-007), and runs the frame checks (palette, fringe, feet on the ground line for planted actions, height, edge gap). Exit 1 names the frame and the problem. Writes frames, body-only frames, effect layers, a PNG contact sheet, the 24 fps GIF and the timeline.
5. **Grade.** A fresh agent that did not write the recipe scores the contact sheets against the old version of the same action (Omni or whatever shipped), names faults by frame with a root cause, and you fix the recipe and render again. Workers never see their grader's brief.
6. **Owner's look.** `python3 scripts/pixel_keyframe.py compare --left <old frames> [--left-timeline t.json] --right <new frames> --right-timeline t.json -o compare.gif --scale 2` (add `--once` for attacks and hits). Send him only these GIFs, one plain line each on what to judge.

## What it costs and what limits it

- Cost: $0. Render time on the cloud container: about 2 to 4 seconds per action for a 128 px goon. Writing and grading a recipe for a new move takes longer than rendering it; recipes are reusable across characters with the same kind of move (lunge-biters, clawers, punchers).
- Proof, Grade 4 Curse, fresh graders, Dec 11: idle 6.5 to 7 against Omni's 5.5 to 6 (stable, on-model, no boiling outlines; the breathing is still a warp of one drawing); attack 8 against Omni's 3 (Omni zoomed like a camera and cut the body off); hit 7 against Omni's 2.
- The ceiling: every frame is one of the sheet's drawings nudged. Where two neighbouring poses on the sheet are far apart (rest to a big recoil), the animation snaps between them. The fix is on the sheet (draw the in-between pose in its own cell), not in code.
