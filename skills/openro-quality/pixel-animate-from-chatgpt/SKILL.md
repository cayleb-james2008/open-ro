---
name: pixel-animate-from-chatgpt
description: Use when making or remaking any pixel-art character (default route: 128 px master, PixelLab draws the animation frames), goon or boss animation (idle, walk, attacks, ultimate, hit, cast, death), a character's attack effects, or a moving backdrop element for an Open-Ro game; when a kit is choppy, ghosted (two poses overlaid), green-edged, sliding off its floor line or changing size; when a ChatGPT 4x3 or 4x4 sheet needs to become a full animation; or when an agent is about to make in-betweens with code, Limberpix rigs or Google Flow. For the free local route on the owner's GPU, use pixel-animate-local.
---

# Pixel animation: the model draws every frame

> **Current route (15 Dec):** follow the "Current route" block in [02 Art pipeline](../../../playbook/workflows/02-art-pipeline.md): the owner's local model draws pixel sprite sheets, ChatGPT image generation draws everything else. Where this skill says otherwise about who draws, that block wins.

Cayleb's art decisions are in `decisions/` at the repo root (ART-001 to ART-018: no paid PixelLab, 128/192 px, drawn poses, no ChatGPT frames, real IP in show outfits, clean frames, no clipping, start/end pose sheet with Omni drawing the motion, one Omni clip per whole action; ART-018: real IP characters in every game and asset, zero IP refusals, card art generated via Pinterest fanart + ChatGPT image gen, never assembled from marketplace suits or photos). Read them before starting; they outrank anything below that disagrees.

owner(2026-12-11): "you should make a skill/have a pixel art gen workflow that you use in tandem with the stuff gpt image gen makes to fully flesh them out into full animations, built seamlessly for the game"; "dont generate the character animations with google flow"; "you gotta make reference images + include the start frames you generate with chatgpt image gen + references there too"; "Generating 24 full frames per second for animating the characters, thats what i meant by adding inbetweens, making sure the character stays to scale and has its feet planted at the same level/same floor is kept throughout the animation is also required cleanup"; "I wanted it to generate like actual frame by frame pixel animations ... make actual in between frames by doing actual pixel art, not just trying to like parse it better together"; "more of the model drawing the pixel art frames by hand in between"; on poses per action: "the 8-12"; "your full reccomendations for typical pixel art games, embedded into the workflow"; "spin up a subagent per character and knock out a bunch in parallel".

**Changed again Dec 11 09:09 (ART-014):** pixel-art characters (and all of ACL) are now animated frame by frame from a 4x4 reference sheet with the `pixel-keyframe` skill; Omni is a fallback. **Earlier, Dec 11 07:00 (ART-008):** character animation now starts from a 4x3 key pose sheet his image tool draws, with Omni 1.2 Flash in Google Flow drawing the motion between start and end poses ("Omni route" in `pixel-animate-local`). His earlier "dont generate the character animations with google flow" is replaced by that. The steps below stay for effects and as the fallback.

An image model draws every pose: the master, every key and every in-between, generated as sheets (4x3/4x4 kit sheets or a template canvas holding every panel) and sliced deterministically in post with per-slice provenance to the sheet generation, with the frames around it attached — never one solo image per pose or icon batch (solo stays for per-character card/banner art and established exceptions; see 02b-pixel-fast-path.md). `scripts/pixel_frames.py` cleans and checks what it drew. Code never makes a pose. This skill is how "Default for every pixel-art kit" in `playbook/workflows/02-art-pipeline.md` is done.

## Default route from Dec 11 03:00: 128 px, PixelLab draws the frames

owner(2026-12-11 02:52): "I wanted the model to draw each fram through pixel art themselves, no chatgpt image gen". owner(2026-12-11 03:01), on the model-written goblin: "definitely like 2x the amount of pixels and generation effort. this is way too pixelated by default"; "Animations are also incoherent."; "I need something that works, generating SD assets that I'm looking for at the quality that I'm looking for. I'm gonna leave however that's done to you."

What failed before, all on Dec 10-11: code in-betweens (ghosts, green fringe), ChatGPT drawing each frame (not what he wanted, drifts between frames), and an LLM writing pixel grids (incoherent motion, 64 px, stiff). The route now:

1. **Size.** Every character is drawn at about twice the old density: hero and goon sprites about 112 to 120 px tall on a 128x128 canvas, bosses about 168 to 180 px on 192x192 (the game's `art/pixel_rules.json` sets the exact numbers). The old kits were about 56 to 64 px. Nothing may clip out of frame (owner, Dec 11): every frame keeps 2 px clear of the canvas edge, which `pixel_frames.py check` fails. When a weapon or effect reaches the edge, give the character more canvas (`pixel_frames.py pad`, or `pixel_puppet.py canvas` from pixel-animate-local for the widest action) and animate from that padded master; the sprite stays the same size. The first PixelLab goblin attack fails this: its club is cut off at the left edge in frames 10 to 13.
2. **Master at real 128 detail.** The approved character, drawn at full detail for that size, from the saved Pinterest image and the current approved sprite (likeness, outfit and proportions kept; covered outfit the character wears in the show). Drawn by the owner's non-Claude tools: ChatGPT image gen as in step 1 below at "about 120 sprite pixels tall", or PixelLab's create-character / image-to-pixel tools with the HD render as reference. A 64 px drawing blown up 2x is not a master: `pixel_frames.py palette` warns and `check` fails it ("drawn on a 2x grid"). Transparent background, so no key colour and no fringe.
3. **Frames drawn by a pixel-art animation model: PixelLab.** "Animate with text (New)" (`pixellab.ai`, also its MCP server `https://api.pixellab.ai/mcp`): the master as reference at 128x128, one call per action, 16 frames, transparent background, the master's palette. Frame 1 is the master itself, so the clip stays on model. It is a pixel-art model drawing every frame as pixel art, which is what the owner asked for, and its frames move as one motion instead of separate drawings stitched together. Action prompt in plain words with the beats from the timing table, for example "attack: crouch back, raise club overhead, lunge and smash down, recover to stance". Generate 2 or 3 seeds per action and keep the best. Interpolate (Pro) adds in-betweens between two approved frames when a gap is too big. Larger bosses: 192 canvas, same tools.
4. **Code cleans and checks only.** `clean` to the master palette (`palette --max-colours 48`), `register` feet to the ground row, `check --min-height <rules height>` must PASS, then pick the drawn frames and holds for 24 fps from the timing table (16 drawn frames per action fits the 8 to 16 poses; drop frames that add nothing rather than copy any).
5. **Cost.** "Animate with text (New)" is free for all PixelLab users and runs on the free trial (40 generations, no card); at 128 px a 16-frame clip is 9 generations, so the trial covers one goon's idle and attack. The full roster (about 55 kits, 3 to 4 actions each, with retries) needs a paid tier: Tier 1 $12 a month (2,000 generations) or Tier 2 $24 (5,000), prices as listed Dec 2, 2026. The owner opens the account and says yes to any paid tier.

The older steps below (ChatGPT keys, `template` in-betweens, `fxsplit` effects) stay as the fallback when PixelLab can't draw a pose, and for effects drawn over a body frame.

## Why the Dec 11 kits failed (so it does not happen again)

Seen on the ACL goblin's attack contact sheet: (1) in-betweens were made by moving key A's pieces halfway toward key B and pasting B's leftover pieces on top, so frames 11 to 14 show two heads; (2) the goblin is green and was keyed off green, so neon key pixels stayed inside the body; (3) frames were brought down with a smooth resize, so one frame held about 6,000 colours instead of 16 to 32, soft and noisy; (4) the 24 frames were mostly copies of five drawings (1 to 5 identical, 15 to 19 identical), so it stuttered; (5) the gates counted frames, not looks. `pixel_frames.py check` now fails each of these except the overlay, which the reviewer catches on the contact sheet and the rule above prevents.

## Defaults every kit meets

Standard practice in shipped pixel-art games (Slynyrd's melee guide, community sprite-sheet results, the owner's picks). A game preset may change a number, never the method.

| Action | Drawn poses | Holds at 24 fps (ticks per pose, in order) | Length |
|---|---|---|---|
| Idle (loop) | 4 to 6 | 6,5,6,5 or 5,3,4,5,3,4 | about 1 s |
| Walk or run (loop) | 6 to 8 | 4 each, contact poses 5 | one stride |
| Attack | 6 to 10 | ready 2, anticipation 5, wind 2, smear 1, impact 2 + hit-stop 3, follow-through 3, recover 2, settle 3 | about 1 s |
| Heavy attack | 8 to 10 | 2,6,3,2,1,6,3,2,2,3 | about 1.25 s |
| Ultimate | 10 to 12 | charge 4,4,6, release 2,1, impact 8, aftershock 3,3, follow 3, recover 2,2,4 | about 1.75 s |
| Cast or charge | 6 to 8 | 3,4,4,2,4,4 | |
| Hit | 2 to 3 | flash 2, recoil 4, settle 3 | |
| Death | 6 to 10 | 3,3,2,4,3,3,4,8 | |

- Every drawn pose is a new drawing. A hold repeats a pose in the timeline; a copied file is a fault (`check` flags it).
- Hold the anticipation and the impact longest; 2 to 4 ticks of hit-stop on the impact; smear 1 tick; quick recovery; vary the holds, because even timing looks robotic.
- A smear frame on every fast swing (one stretched streak of the weapon and arm in the character's palette); squash on landings and hits, stretch on lunges; overshoot a pixel or two and settle.
- One canvas per size class, pivot at the feet, feet on one ground row in every grounded frame (jumps and knock-ups are marked `--airborne`), one pixel density for the whole game.
- One locked palette per character, taken from the approved master and fitted so the master looks the same after snapping (up to 48 colours; `palette` warns when snapping would change the look); every frame snapped to it; binary alpha; one outline style. Cleanup must never make the art look worse than the master: compare the master before and after `clean` at the same zoom.
- Effects on their own layer, drawn over the body frame they belong to, in the same pixel density, from an effects palette. Spawn on anticipation or impact, peak on impact, fade over recovery. The game pairs each hit with a white flash on the target and a small screen shake.
- In Roblox: integer scaling and `ResampleMode = Enum.ResamplerMode.Pixelated` on every sprite and backdrop image.

## Pixel rules, once per game

Before any character, the orchestrator writes `art/pixel_rules.json` in the game repo: canvas per size class (for example goon and hero 128x128, boss 192x192), sprite height (for example hero 64, goon 56, boss 96 sprite pixels), ground row, outline colour and weight, effects palette, cast anchor path. Every subagent reads it; nobody changes it mid-batch. The preset may already name these.

## The reference pack, attached to every call

| Ref | What | When |
|---|---|---|
| R1 | The character's saved Pinterest image | every call |
| R2 | The cast anchor the preset names | master and keys |
| R3 | The approved master, big (`master_big.png`, on the template's grid) | every call after the master |
| R4 | The approved poses the new frame sits between | keys and in-betweens |

Pass each with its own `--ref-image`. Image order matters: the canvas or pose image first, then the character. A call missing R1, or R3 once a master exists, is redone. Pictures carry the look; style words do not.

## Steps for one character (one subagent per character)

`PF="python3 -I <open-ro>/scripts/pixel_frames.py"`. The drawing tool is `chatgpt-imagegen` (from the `chatgpt-image-gen` skill): `--mode edit`, one `--ref-image` per picture, `--character-art --keep-cloud --submit-method button -o out.png --json`.

1. **Master.** ChatGPT edit with R1 and R2: the character in its rest pose, side view facing the way it fights, covered outfit it wears in the show, as pixel art on a chunky even grid at the rules' sprite height, 1 px outline, flat cel shading, plain magenta background (cyan if the character wears magenta), no effects, no ground shadow. Prefer the rest cell of a ChatGPT 4x3 or 4x4 kit sheet here; its best rest cell becomes the master. Then:
   `$PF native out.png -o master_px.png` (finds the big-pixel grid, one sample per big pixel; never a smooth resize)
   `$PF palette master_px.png -o palette.json` (locks up to 48 colours fitted to the master, picks the key colour farthest from them; raise `--max-colours` if it warns)
   `$PF clean master_px.png --palette palette.json -o m/`, then place it on the canvas with feet on the ground row. Approve it at full size beside R1. Fix near-misses with another edit.
2. **Plan.** Poses and holds per action from the table above, written to `plan.json` (action, pose names, holds, airborne poses).
3. **Keys.** Drawn together on the kit sheet and sliced with `keysheet` (regenerate the sheet on failure; never a solo per-key generation as the default). Image 1: the nearest approved pose (or the sheet cell that shows the pose); Image 2: R3; Image 3: R1. Prompt: "Redraw the character from Image 2 in the pose of Image 1, WITHOUT MIRRORING: <pose in plain words>. Same character, same outfit, same size, same pixel grid and palette, feet on the same floor line, magenta background, no effects." Then `native`, `clean --palette`, `register`, `check`. Design drift (new outfit, other hand, wrong face) is redrawn, not repaired; allow 2 to 3 tries.
4. **In-betweens, drawn.** For each pair of neighbouring poses:
   `$PF template --prev a.png --next b.png --middles 1 --block 8 --palette palette.json -o t.png` (2 middles when the gap is long; the canvas comes in a shape ChatGPT returns unchanged; `t.json` records the layout)
   Edit with Image 1 `t.png`, Image 2 R3, Image 3 R1. Prompt: "This is a pixel-art animation canvas, read left to right, top to bottom. The first and last panels are drawn; draw the missing in-between pose in each empty panel: <what moves>. Same character as Image 2, same size, same big-pixel grid and palette, feet on the faint floor line, head under the dashed line, magenta background. Do not change the drawn panels or the black lines. One clean drawing per panel, no ghost copies or blended poses."
   `$PF cut out.png --meta t.json -o mids/`, then `clean`, `register`, `check`. A failed frame is drawn again with the same canvas.
5. **Effects, drawn over the body.** For each effect frame: edit with the approved body frame (big) as Image 1 and the effect's look (R1 or the move's reference) as Image 2: "Draw <effect> over this exact frame. Do not change the character." Bring it down with `native`, then `$PF fxsplit --drawn fx_frame.png --body body.png -o fx_07.png` keeps only the effect, lined up with frame 7. Snap it to the effects palette. Generic sparks and dust can come from `pixel_loop_forge.py pixelfx render --snap <effects palette>`.
6. **Check and show.** `$PF check <frames> --palette palette.json [--airborne 5,6]` must PASS. `$PF sheet <frames> --palette palette.json --timing <holds> --scale 3 -o <action>_sheet.png` makes the PNG contact sheet (red ground line, blue head line, holds under each frame, faults marked "!"). Read it frame by frame: one character per frame (count heads and eyes), same size, feet on the red line, no green or magenta specks, smear and effect where the hit lands. `$PF play <frames> --timing <holds> --name <char>_<action> -o play/` writes the owner's 24 fps grading GIF and `timeline.json`.
7. **Pack.** Unique drawn frames into chained Roblox flipbooks of 1024 or less (`pack_chained_sheets` in `scripts/pixel_loop_forge.py`), played with the holds from `timeline.json`, `ResampleMode` Pixelated, integer scale, foot anchor `(0.5, 1)`. Record frames with `--mode record-derived --source-art master.png`, then the usual full-size review and the `content-safety` pre-upload check.

Agents never open, read, view or attach a GIF, WebP or video, not even their own output: they look at PNG contact sheets and PNG frames, and send models only PNG or JPEG. GIFs are for the owner. A GIF sent to a model is what causes "[400102] The image or video format is not supported".

## Running many characters at once

One subagent per character, all in parallel, after `pixel_rules.json` exists. Each gets its character's R1 path, the cast anchor, the rules file and this skill, and returns its kit folder, `check` reports, PNG contact sheets and grading GIFs (paths only). The orchestrator then merges: one PNG sheet of every master side by side at the same scale (sizes and feet must match across the cast), the per-character sheets, and the GIFs listed for the owner to grade. Nothing ships until he has graded. The drawing step for real anime characters runs on the owner's image models, never on Claude.

## Model writing pixels directly (tested 2026-12-11)

A model wrote a generic goblin's ready, wind-up and impact poses as grids of colour letters on a 64x64 canvas: about 10 minutes, four look-and-fix rounds, 17 colours, crisp outline, feet and size exactly right, but stiff tube limbs, blob hands, flat shading and no squash; it graded itself C+/B-. Use it for small jobs on cleaned frames (closing a hole, fixing an outline gap or an eye pixel, removing stray pixels), simple smears and sparks, and placeholders. It is not the default for character poses: the image model draws anatomy and the likeness of the Pinterest image far better.

## Other tools, and when

- **PixelLab** is the default frame drawer (see the top of this skill). Its paid tools (Pro animate, interpolation, edit animation, skeleton v3, effects) need a paid tier, which waits for the owner's yes. The free backup is the `pixel-animate-local` skill (open Wan 2.2 model on the owner's GPU, same master and checks). **Retro Diffusion** (`rd-animation` on Replicate) is the paid backup if PixelLab can't hold a likeness.
- **Limberpix** (therwn/limberpix, MIT): `pixel_anim_check.py --motion` is a useful second opinion on shimmer and sliding feet. Its rig in-betweens (`body_parts.py` posing, `shrink.py`) move the master's parts instead of drawing, which the owner rejected: not for character poses.
- **Never** for a character or its effects: Google Flow, other image-to-video models, `sprite_set.py`, or code that blends, cross-fades, shifts pieces or pastes poses together.

## Environments

Same method with the scene painting as the master: each moving element (water, fire, banners, cloud) gets drawn keys and model-drawn in-betweens from `template`, 8 to 16 drawn frames per loop with holds at 24 fps, first and last frames meeting, one scene palette. A seamless `flow-loop` on one backdrop element stays an option for environments only (02-art-pipeline step 7).

## Common mistakes

| Mistake | Instead |
|---|---|
| An in-between made by code (blend, shift, paste, rig) | ChatGPT draws it in a `template` canvas |
| 24 drawings that are mostly copies | 8 to 12 drawn poses, holds in the timeline |
| Green key on a green character | The key `palette` picks; `clean` removes it and its fringe |
| Smooth resize down to sprite size | `native`: one sample per big pixel, then `clean` |
| Each frame quantised on its own | One palette from the master for every frame |
| Feet drifting or size changing | `register`, then `check`; redraw size drift |
| Effect drawn on its own canvas and placed by eye | Drawn over the body frame, split with `fxsplit` |
| A check that counts frames called "done" | `check` PASS, the PNG sheet read frame by frame, then the owner grades the GIF |
| Opening your own grading GIF | Read the PNG contact sheet |
