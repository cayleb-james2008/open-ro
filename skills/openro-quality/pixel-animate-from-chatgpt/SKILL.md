---
name: pixel-animate-from-chatgpt
description: Use when making or remaking any pixel-art character, goon or boss animation (idle, attacks, ultimate, hit, cast) or a character's attack effects for an Open-Ro game, when a kit's motion is choppy or under its frame floors, or when an agent is about to animate a character with Google Flow, another image-to-video model, or one ChatGPT image holding a whole sheet.
---

# Pixel animation from ChatGPT start frames

owner(2026-12-11): "you should make a skill/have a pixel art gen workflow that you use in tandem with the stuff gpt image gen makes to fully flesh them out into full animations, built seamlessly for the game"; "dont generate the character animations with google flow"; "you gotta make reference images + include the start frames you generate with chatgpt image gen + references there too"; "do research into pixel art or pixel animation ... skills and workflows that exist online before making our own".

ChatGPT image gen makes the look: the master and the start frames (key poses). Limberpix, an existing open-source pixel animation skill, turns those into full, smooth game animations by moving the master's own pixels between the keys, then checks the motion. Nothing in a character's animation, its attack effects included, comes from Google Flow or any other image-to-video model. This skill is how step 2 to 5 of "Default for every pixel-art kit" in `playbook/workflows/02-art-pipeline.md` are done.

## Built on (researched 2026-12-11)

- **Limberpix** (github.com/therwn/limberpix, MIT, commit `bea11d16b84099f385040a37890b706d8208fb1e`). Two Claude Code skills: `pixel-animate` (cut an approved drawing into parts along its own ink and colour edges with `body_parts.py`, pose the parts in whole pixels, shrink to game size on one grid and palette with `shrink.py`) and `pixel-anim-check` (`sheet_prompt.py` builds the ChatGPT request with the first pose already drawn, `fix_sheet.py` repairs eyes, mouths and marks a generated sheet dropped, `pixel_anim_check.py --motion` reports shimmer, choppy timing, pops, sliding feet and lost parts). Picked because it is the only one found that works from one approved drawing plus AI-made key poses, keeps the drawing's look, and measures the result. Its own test: asked through `sheet_prompt.py`, lost marks fell from 68 to 14 over six sheets.
- **Game-art practice** (ai-game.dev 2026, Ludo keyframes): one prompt for a whole sheet is for prototypes; ship by generating each action's keys from one locked reference and treating AI frames as keys to correct, with nearest-neighbour scaling and a fixed palette. Particles beat drawn frames for many effects.
- **Kept from Open-Ro:** agent-sprite-forge finish tools (`assemble_frames.py`, `pixel_reduce.py`, `palette_tool.py`, `export_engine.py`), `pixel_loop_forge.py pixelfx` (MIT patch-gg/pixelfx, procedural 16 to 32 frame effects) and `pack_chained_sheets`.
- **Not picked:** PixelLab MCP (paid API, its own model replaces the ChatGPT look); pixelcore (renders lit scenes from primitives, not a given character); codixel (same bones-from-reference idea with less tooling); video routes, Flow and agent-sprite-forge `sprite_set.py` (drift, and the owner ruled them out for characters). asaeed/sprite-animation-skill's `inspect-sheet.mjs` is a fine extra check where Node is installed.

## Setup, once per machine

Clone Limberpix at the commit above into `~/.skill-library/packs/limberpix` (Python 3.11+, NumPy, Pillow; Open-Ro's scripts already use both). Run its selftests once (`python3 -I .../pixel-animate/body_parts.py --selftest`, `.../shrink.py --selftest`, `.../pixel-anim-check/fix_sheet_selftest.py`). Below, `LP` is that folder's `skills/` directory. Read `LP/pixel-animate/SKILL.md` sections 1 to 5 and `LP/pixel-animate/MOTION.md` 3.0 and 3.13 before the first kit.

## The reference pack: attached on every generation step

| Ref | What | Attached to |
|---|---|---|
| R1 | The character's saved Pinterest image (the preset's rule) | every call |
| R2 | Cast style anchor the preset names | every call |
| R3 | The approved ChatGPT master, big (`master_big.png`) and game size (`master.png`) | every call after step 1 |
| R4 | The approved start frames so far for this action (keys) | every key, in-between or effect call |

Pass each with its own `--ref-image` (the CLI repeats the flag, as `anime_art_forge.py` does). A generation call missing R1, or R3 once a master exists, is redone. Pictures carry the look; style words in the prompt do not.

## Steps for one character

1. **Master.** The executable is `chatgpt-imagegen` (from the `chatgpt-image-gen` skill; `anime_art_forge.py` resolves it the same way). `chatgpt-imagegen "<one clean full-body sprite of <character> in its rest pose, side view facing the way it fights, covered outfit it wears in the show, flat chroma background, no effects>" --mode edit --ref-image R1 --ref-image R2 --character-art --keep-cloud --submit-method button -o master_big.png --json`. Fix near-misses by edit, not reroll. Keep the big image as `master_big.png` (Limberpix cuts it) and snap a game-size copy with `pixel_reduce.py` and `palette_tool.py` as `master.png`. Approve both at full size beside R1.
2. **Plan each action.** Frames and playback rate in Roblox, keys, and the frame floor from 02-art-pipeline (idle 6 to 8, basic 8 to 10, heavy 10 to 12, ultimate 12 to 16+, hit 3, cast 6 to 8). Check what the master shows (LP pixel-animate section 1): the rig can bend, lean, reach and swing what the master draws; a turn, an arm overhead, an opening coat or a new face needs a key from ChatGPT.
3. **Start frames by ChatGPT edit.** `python3 -I LP/pixel-anim-check/sheet_prompt.py master.png --who "<character, side view, holding X>" --motion "<action>: keys only: <keys>" --keep "<both eyes, mouth, hair shape, weapon, outfit marks>" --out ask`. Send `ask/prompt.txt` with `--ref-image ask/sheet_template.png --ref-image ask/drawing_big.png --ref-image R1 --ref-image R2` (template and big drawing first, in that order, then R3 `master_big.png` and any approved R4 keys after them). Keys per action: idle 2 (rest, breath peak), each attack 4 (anticipation, strike, follow-through, recovery), ultimate 5 to 6 (charge, release, hold, recover, plus any pose the master cannot show), hit 1. Look at the sheet beside the master: a redrawn design is generated again, not repaired. Then `fix_sheet.py sheet.png --ref master.png --features --eye "<eye colour>"`, confirm the keep list, and run it again with `--keep` to repair. A frame it cannot mend is redrawn alone by edit with R1, R3 and the neighbouring keys attached. Approved keys become R4.
4. **In-betweens by rig, not video.** Read coordinates from `python3 -I LP/pixel-animate/body_parts.py master_big.png --grid --out cut`, write `marks.json` (one bone per part, LP section 1b), and cut: `python3 -I LP/pixel-animate/body_parts.py master_big.png marks.json --out cut --name hero` (look at `cut/hero_parts.png` first). Pose the parts between each pair of approved keys in whole pixels, per LP section 2 and 3 (mass moves every pose, further from the body moves more, ease slow over the top and quick on the drop, holds of 2 to 3 frames). Bring every frame down with `shrink.py` on one grid, the rest frame first with `--colours`, the rest with `--palette "$REST" --rest "$REST"`, so the colours never flicker. An in-between that needs a view the master lacks is one more ChatGPT edit with R1, R3 and both neighbouring keys attached, then `fix_sheet.py`. Strikes get a 1 to 2 frame smear from stretched parts or an edit.
5. **Effects are their own animation, on their own layer.** Start from `pixel_loop_forge.py pixelfx render --id <effect> --snap <palette.json>` (the preset's palette, for Anime Card Legends `palette_12hero.json`). A signature move gets ChatGPT effect keys (R1 for the move's look, R3 for palette, the strike key for placement), filled with whole-pixel scale, offset and dissolve steps or stacked pixelfx layers, 8 to 16 frames from spawn to fade. Character frames stay free of effects.
6. **Check, then show.** `python3 -I LP/pixel-anim-check/pixel_anim_check.py --loop idle=idle/ --loop attack1=a1/ --frame <w> --eye "<eye colour>" --ref master.png --palette master.png --action attack1:strike:right --fps <rate> --motion --out check --name hero`. Fix every fault, then look at the GIF at game size beside the master and R1, and at the contact sheet. Zero faults is a floor, not approval: the owner grades from GIF playback and Studio screenshots.
7. **Pack and record.** Finish as 02-art-pipeline step 5: foot baseline, aseprite-json export, chained Roblox flipbooks of 1024 or less (`pack_chained_sheets`), `ResampleMode` Pixelated, and `--mode record-derived --source-art master.png` for every frame with the usual full-size review.

Goons and bosses follow the same steps. Environments follow 02-art-pipeline step 6 and may still use `flow-loop` for a moving element of a backdrop.

## Common mistakes

| Mistake | Instead |
|---|---|
| Flow, Omni or any image-to-video clip for a character frame or its attack effect | Rig in-betweens (step 4), ChatGPT keys (step 3), pixelfx (step 5) |
| One ChatGPT image holding the whole 4x3 kit, sliced and shipped | Master, then keys per action, then rig in-betweens |
| A key or in-between generated from the prompt alone | Attach R1, R2, R3 and the keys it sits between |
| Repairing a sheet whose design changed (new outfit, other hand) | Generate it again from the template |
| Quantising each frame on its own | One palette from the rest frame for every loop (`--palette`, `--rest`) |
| Fractional moves or rotations that resample the art | Whole-pixel offsets, row shears, three-shear turns (LP section 2) |
| Calling a clean check "done" | GIF at game size beside the master, then the owner's review |
