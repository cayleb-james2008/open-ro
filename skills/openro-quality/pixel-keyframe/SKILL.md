---
name: pixel-keyframe
description: Use when animating a pixel-art character, goon or boss for an Open-Ro game frame by frame from the owner's own 4x4 (or older 4x3) reference sheet, with no video model: slice the sheet into key drawings, re-pose them per frame like a sprite artist (squash, stretch, lean, lunge, shake, blink, hit flash), and draw the character's own effects in code, always inside the frame. Free, a few seconds per action, repeatable. Also when a Flow/Omni clip zooms, clips, borrows moves or ignores its end frame.
---

# Frame-by-frame pixel animation from the owner's reference sheet

> **Current route (15 Dec):** follow the "Current route" block in [02 Art pipeline](../../../playbook/workflows/02-art-pipeline.md): the owner's local model draws pixel sprite sheets, ChatGPT image generation draws everything else. Where this skill says otherwise about who draws, that block wins.

Status: **the default for Anime Card Legends and for pixel-art character animation** (ART-014). owner(2026-12-11), after the side-by-side GIFs on Grade 4 Curse: "Make it the default"; scope: "frame by frame is only the default for acl/making pixel art". Other styles, card illustration, voxel/3D and VFX keep their own routes. The Omni route in `pixel-animate-local` is now a fallback for an action the sheet can't cover.

owner(2026-12-11): "You have a lot more control if you're just making every single character frame yourself and thinking like a sprite sheet artist." "I just try to fit everything in for that character with the thought that it's just a reference sheet now" (4x4 sheets). His Omni corrections this route answers by construction: effects only from the character's own moves, effects fully on screen, a hit is the character reacting with nothing flying in, the end pose is always reached.

What this route is and is not:
- An image model draws the character, run locally (the 16-pose reference sheet, and the 12-frame move sheets below). Code never draws the character from scratch: every frame is one of those drawings, re-posed (inverse-mapped nearest-neighbour warp with the feet rows locked), re-outlined in the sheet's own outline colour and kept on the sheet's palette.
- Effects are their own layer, drawn in code as sprite art on the character's own pixel grid (see "Effects that blend in" below), placed from points measured on each frame (mouth, front claw, body edge), and matched to the character's own moves from its cast-map entry.
- ART-014 replaces ART-003's "rig tweens shipped as frames" line for this route only: re-posed drawings of his own keys are the frames. Crossfades and morphs stay ruled out.

## Steps

1. **Sheet.** Draw the 4x4 sheet locally (owner(2026-12-14): "i dont want image gen involved unless its local"; which model is the default is in the vault decisions), giving it the character reference picture and the cast style anchor, with the sheet with the layout in `keypose_layout_4x4.json`. Print the prompt with `python3 scripts/pixel_keyframe.py layout`. The layout keeps chains of poses one step apart (wind-up, launch, strike, follow; hit, recover): the animator only nudges between neighbouring drawings, so the smaller each jump between cells, the less the animation snaps. Old 4x3 sheets still work (the 4x3 layout is in `pixel-animate-local/keypose_layout_4x3.json`; recipes find the right pose under either name).
2. **Keys.** `python3 scripts/pixel_frames.py keysheet sheet.png --layout skills/openro-quality/pixel-keyframe/keypose_layout_4x4.json --rules <game>/art/pixel_rules.json --class goon|hero|boss -o art/<name>/keys`, then `python3 scripts/pixel_keyframe.py defringe art/<name>/keys` (removes the magenta-tinted edge pixels the image tool leaves and drops them from the palette).
3. **Recipe per action.** Start from `recipes/` (`idle_breathe`, `attack_lunge_bite`, `hit_recoil`). A recipe is a list of drawn poses: which key, how many 24 fps ticks to hold it, and how to re-pose it: `sy`/`sx` squash and stretch, `lean` (% of height, toward the head), `chest`, `head` (px), `fwd` (% of height toward the facing side), `up`, `shake`, `blink` (0..1), `flash`, `airborne`, plus effects `[name, phase, {opts}]`. Use the sprite-art effects: `flame` (energy flaring off the body, behind it), `smear` (motion trail off the back on a lunge), `jaws` (a bite flared with energy around the real mouth: open, close, clamp, crumble), `burst` (impact at the front claw), `splash` (energy knocked out of the body on a hit). The older stroke effects (`aura`, `bite`, `claw`, `streaks`, `dust`, `wisps`) still render but are the ones the owner called low quality; don't use them in new recipes. Keep 8 to 12 drawn poses per action (ART-003). Pick effects from the character's own moves in its cast-map entry; a hit gets recoil and energy leaving the body only.
4. **Render.** `python3 scripts/pixel_keyframe.py animate art/<name>/keys --recipe recipe.json --name <name>_<action> -o art/<name>/<action>`. It renders on a padded work canvas so no effect is ever cut, trims back evenly while every frame keeps at least 4 px of clear border (ART-007), and runs the frame checks (palette, fringe, feet on the ground line for planted actions, height, edge gap). Exit 1 names the frame and the problem. Writes frames, body-only frames, effect layers, a PNG contact sheet, the 24 fps GIF and the timeline.
5. **Grade.** A fresh agent that did not write the recipe scores the contact sheets against the old version of the same action (Omni or whatever shipped), names faults by frame with a root cause, says whether any pose reads as nude or uncovered, and you fix the recipe and render again. Workers never see their grader's brief.
6. **Owner's look.** `python3 scripts/pixel_keyframe.py compare --left <old frames> [--left-timeline t.json] --right <new frames> --right-timeline t.json -o compare.gif --scale 2` (add `--once` for attacks and hits). Send him only these GIFs, one plain line each on what to judge.

## Move sheets: one 4x3 sheet per animation

owner(2026-12-14): "a 4x3 sheet for each animation", and "be sure these animations have enough frames and are smooth enough".

The 16-pose sheet is now the reference: each animation (idle, attack, hit, skill, ultimate, defeat, victory, any further attack) gets its own sheet of 12 frames drawn in order, so the drawings themselves carry the motion.

- Draw it locally, one sheet per submission. **First reference:** a clean baseline of that character alone, cut from its own game art (a few keys on one row, no effects). **Second:** the character's Pinterest reference. Nothing else. Another character's sheet as a style example puts that character into cells (seen 14 Dec 2026: 3 to 4 cells of a 12-frame sheet).
- Word the prompt positively. Naming an unwanted feature ("no white hair") makes the model draw it. Describe what must be in every cell (hair, eyes, outfit, weapon in hand), flat magenta, one figure per cell.
- Before drawing, check the baseline is the character the game shows. A kit whose art was replaced can keep a stale sheet (two kits of one cast, 14 Dec 2026); then build the baseline from the shipped sprite.
- Cut by figure, not by grid: models draw four rows, merge cells, or give an effect its own cell. Give loose effects to the figure behind them in the same row. Scale each sheet by matching the shipped sprite's head, snap to the kit's shipped colours plus the sheet's effect colours, stand frames on the shipped feet spot, and remove the ground line the model draws.
- A team-up's light effect is drawn in code on the art grid, ahead of the hero: a drawn one is cut flat at its cell and covers the face.
- Keep clips inside 1024x1024 (the engine's texture limit); trim only far-flung effect pixels.
- Read the palette size first: soft shipped art can hold tens of thousands of shades. Fit it to about 96 colours. Run batch image jobs in their own unit under a memory cap (`systemd-run --user --scope -p MemoryMax=6G -p MemorySwapMax=0`): a job that runs out of memory inside the desktop session's unit takes the whole session down with it.
- Look at every cell for: another character, a held item vanishing or crossing the head, figures drawn at another size, dulled colours. Unreviewed clips stay out of the folder the game packer reads.

While the move sheets are still drawing, `recipes/skill_cast.json`, `ultimate.json`, `defeat.json` and `victory.json` animate the moves the 16-pose sheet already holds, which no idle, attack or hit recipe uses.

## Pair-ups and one-off moves

owner(2026-12-11): "for the pair up animations/making unique animations like that we could go about the same method, or make cutscenes that breifly popup on screen in a panel". A pair-up or unique move played in the game is animated here, frame by frame, like any action. When it needs a cutscene instead (team-ups, ultimates), use `skills/openro-quality/cinematic-cutscene`: start and end frames drawn together in one image first, then animated (ART-016).

## Effects that blend in

owner(2026-12-11): "a lot of the attack effects that are being drawn directly over are very low quality and not drawn well into the animation." The fix is how effects are drawn, not a separate effects sheet (matching a separate sheet to every character's moves would be its own animation problem):
- **Same pixel size.** `animate` reads `pixelStep` from the keys' `keys.json` (about 2 for his 4x4 sheets) and draws every effect on a grid that many times coarser, then scales it up, so an effect pixel is as big as a pixel of the drawing. Override with `"grid"` in the recipe.
- **Drawn like sprite art.** Each effect is a filled shape, shaded by how deep each pixel sits inside it (outline, shadow, mid, light, hot core), lit from the same upper-front side, cleaned of lone pixels, spurs and parts thinner than 3 px (thin tapers read as spikes or hair).
- **Its palette.** Six tones: the character's own outline colour, then the effect colours for its energy (`fxPalette`: cursed, chakra, fire, steel), each swapped for the character's own nearest colour when one is within 26 RGB. Energy that hugs the body is edged in its darkest purple, not black.
- **Anchored per frame.** Every shape is placed from that frame's measured mouth, mouth front edge, front claw, bounding box and silhouette, so it follows the pose.
- **Inside the frame.** The edge check covers the composite; if an effect would clip, `animate` fails and names the frame.
- Proof, Grade 4 Curse attack, Dec 11, three fresh reviewers against the old stroke effects: drawn into the art 3-4 to 5-7, reads at game size 3-4 to 7, inside the frame 10 both. All three still call the bite jaws (frames 7 to 9) the weakest part: they can read as a separate maw near the claw. Next fix if he agrees: draw the in-between bite poses on the sheet so the character's own mouth carries more of the bite.
- **Bite snap and fade (Dec 11).** The clamp frame of `jaws` is now one closed jaw: the gap between the bands fills with a row of light teeth and a dark zigzag where the fangs mesh (it used to be a tangle of crossed fangs). The crumble is two or three small sparks right where the jaws met, in the effect's light tones with an outline (it used to be four flat squares drifting ahead of the snout). Fresh blind reviewer on Bogmaw: reads as a bite 6 to 8, drawn into the sprite 6 to 7, clear at game size 5 to 8. The fangs take the character's own tooth colour, read from its drawing (`toothColor` in the landmarks), so they match its real teeth; a fresh reviewer scored that over effect-white 8 to 6 for drawn-in and 7 to 6 for clarity. Owner graded the new bite "Looks right" (Dec 11).
- A smoother, shaded "growing out of the mouth" jaw was tried and lost to these flat outlined jaws in a blind review (5/5/5 vs 8/7/6): flat bands with a black outline and plain triangle teeth match how the sprite itself is drawn. Don't bring soft banded shading back for jaws.

## Tuning effects: use the test creature, never the cast

Prove and tune effects (new ones, or changes like the bite above) on **Bogmaw**, an original code-drawn swamp toad: `python3 skills/openro-quality/pixel-keyframe/testchar/make_bogmaw.py /tmp/bog/keys` writes rest, wind-up and impact keys plus `keys.json`, then `animate` it with the recipe. Don't tune on the ACL cast or any show's character, and don't recreate a show's signature technique in Open-Ro. Applying the effect layer to the cast is the owner's desktop pipeline's job, through his own art steps (see `docs/desktop-note-effect-layer-cast-20261211.md`). Grade every change with a fresh blind reviewer, old vs new, before it becomes the default.

## Uncovered-looking characters

owner(2026-12-11): Finger Bearer "gotta keep a shirt/rope, its a fully nude looking cursed spirit, even with no genetalia i feel like roblox would flag it, regen him with a robe or smthn". Roblox banned him for 3 days over one revealing sprite (Dec 10), so this is checked automatically:
- `python3 scripts/pixel_keyframe.py cover art/<name>/keys` (or key PNGs) flags a body drawn in one skin-like material from the head down through the hips. Exit 1 when anything flags. `animate` runs the same check on the rest key, writes `cover` into the check JSON, prints a warning and reports `"bareBody": true`.
- Calibrated Dec 11: flags 11 of Grade 4 Curse's 12 keys; flags none of the 140 ACL hero, enemy and effect sprites (including the shirtless-in-the-show boar fighter and robed villains).
- A flagged character never goes to the owner or into a game. Redraw its 4x4 sheet in its show outfit, or a robe or rope cloth for a creature that has none (never an outfit the show never gave it), then animate again. Graders also answer: "does any pose read as nude or uncovered?"

## What it costs and what limits it

- Cost: $0. Render time on the cloud container: about 2 to 4 seconds per action for a 128 px goon. Writing and grading a recipe for a new move takes longer than rendering it; recipes are reusable across characters with the same kind of move (lunge-biters, clawers, punchers).
- Proof, Grade 4 Curse, fresh graders, Dec 11: idle 6.5 to 7 against Omni's 5.5 to 6 (stable, on-model, no boiling outlines; the breathing is still a warp of one drawing); attack 8 against Omni's 3 (Omni zoomed like a camera and cut the body off); hit 7 against Omni's 2.
- The ceiling: every frame is one of the sheet's drawings nudged. Where two neighbouring poses on the sheet are far apart (rest to a big recoil), the animation snaps between them. The fix is on the sheet (draw the in-between pose in its own cell), not in code.
