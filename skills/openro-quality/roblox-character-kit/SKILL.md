---
name: roblox-character-kit
description: Make a full Roblox character for a 3D game (rigged R15 body, face, layered clothing with cages, weapons and other accessories) from reference sheets, with every piece separate and swappable. The body and clothes come from free local Hunyuan3D runs cleaned by smooth-model-from-hunyuan; scripts split, rig, cage, check and export them; a fresh grader judges the renders; Studio proves the import. Original characters only. Never RoPilot, never a paid generator.
---

# Roblox character kit

> **On hold (2026-12-11).** Owner, his words: "lets also just stop the 3d crap for now, and put that on the backseat for later". Done: `scripts/roblox_character.py` (run, check, render), `src/templates/CharacterKit.luau`, desktop notes 1 to 3, decision MODEL-003; `check` passes on a test mannequin and on the Hunyuan Bramble body. Not done: the three Brannoc Vell sheets (desktop note 1, not drawn yet), his okay on them, the two Hunyuan runs, a fresh grader, and the Studio test of the Open-Ro cage. Pick up at desktop note 1 when he says so.

Decision: `decisions/MODEL-003-character-kit.md`. Owner, 2026-12-11: "make a roblox version of ... a 3d model character", "so all the accescories, face, all that jazz", "clothes", "and make it into a workflow we can use", "for those things on roblox". Then: "sure go with an original".

Use it for any character that is more than a basic block boy and has to wear clothes and carry things (see `smooth-model-from-hunyuan`, "When to use it"). A block boy goes to the normal tools. Original characters only: never a real anime character or a lookalike, and never someone else's artwork as the reference.

## What comes out

`scripts/roblox_character.py run` writes, for a character called NAME:

| File | What it is | How Roblox takes it |
|---|---|---|
| `NAME_Body.fbx` | 15 R15 parts (`Head_Geo` ... `RightFoot_Geo`), the R15 armature, 19 body attachments (`Hat_Att`, `BodyBack_Att`, `RightGrip_Att` ...), one `_OuterCage` per part | 3D Importer, rig type R15. Face is painted into the head texture. |
| `NAME_{Garment}.fbx` | one closed garment mesh under 4,000 triangles, skinned to the same armature, with `_InnerCage`, `_OuterCage` and its attachment | 3D Importer: becomes a MeshPart with a WrapLayer, worn as layered clothing |
| `NAME_{Prop}.fbx` | one rigid mesh with a palette texture | 3D Importer: a MeshPart, worn as an Accessory on a body attachment |
| `NAME_Kit.luau` | which pieces are garments and props, and where each handle attachment sits | data for `src/templates/CharacterKit.luau` |
| `NAME.blend`, `character.json`, `joints.json`, textures | the working file, every setting and step time, the joints in studs | for reruns and grading |

Every garment and prop is its own Accessory in Studio, so any of them comes off or swaps on its own. All Open-Ro bodies share one cage layout (below), so a garment made for one Open-Ro body fits any other.

## Route

1. **Sheets (image tool, his desktop).** Three sheets in one image-tool conversation so the face stays the same: `sheet_clothed.png` (full outfit, no weapons), `sheet_body.png` (same pose, fitted shorts and boots only), `sheet_weapons.png`. Front, side facing left and back in a row, white background, A-pose with the arms about 30 degrees out, feet on one line. `DESKTOP_NOTE_1_SHEETS.md` is the worked example. **Show the owner the sheets and wait for his okay before Hunyuan.**

2. **Two Hunyuan runs (his desktop, about 10 minutes).** Cut both sheets into views and run `smooth_forge.py generate` on each: `DESKTOP_NOTE_2_HUNYUAN.md`. Push `raw_body.glb` and `raw_clothed.glb`.

3. **Clean and paint both (cloud).** `smooth_forge.py run` on each with the same `--studs` (about 6 for an adult), its own views, and touch-up rounds as that skill says. The body and the clothed model must stand in the same pose at the same height.

4. **Say what is clothing.** `garments.json` lists each garment with the painted colours that belong to it (take them from that run's `paint.json` palette), its attachment (`BodyFront` for tops, `WaistCenter` for bottoms) and its Roblox accessory type (`Jacket`, `Pants`, `Shirt`, `TShirt`, `Sweater`, `Shorts`, `DressSkirt`, `LeftShoe`, `RightShoe`). Skin, hair and boots stay on the body. Example: `example/brannoc-vell/garments.json`.

5. **Weapons and gear.** Simple props are built from primitives in `props.json` (box, cylinder, cone, sphere, torus, extruded outline, chain), placed in character space in studs and hung on a body attachment. A prop too hard for primitives goes through `smooth-model-from-hunyuan` on its own sheet and is added as a mesh. Example: `example/brannoc-vell/props.json`.

6. **Build (cloud, under a minute):**
   `python3 scripts/roblox_character.py run body.glb --clothed clothed.glb --garments garments.json --props props.json --out art/3d/NAME --name NAME`
   - joints: guessed from horizontal slices (legs are two blobs, hanging arms make three); fix any with `--joints joints.json` in studs.
   - split: cut planes at the neck, waist, shoulders, elbows, wrists, hips, knees and ankles; crumbs go to their biggest neighbour; each part is closed.
   - each part is rebuilt as one closed shell and decimated to its share of the Roblox cap by surface area (head 4,000; torso 1,750; each arm and leg 1,248).
   - texture: all parts unwrapped together and rebaked from the painted model.
   - rig: R15 armature at the joints, each body part weighted 100% to its own bone (Roblox moves R15 parts rigidly).
   - garments: faces of the listed colours are cut from the clothed model, given thickness, rebuilt closed, unwrapped and rebaked, weighted to the nearest bones (4 at most), with an inner cage (the body's cage) and an outer cage pushed past the garment.
   - props: built, textured from a palette, and given their handle attachment position.

7. **Check (runs from `run`'s output):** `python3 scripts/roblox_character.py check art/3d/NAME`. It re-imports every FBX and fails (exit 3, `check.json`) on a missing part, bone, parent, attachment or cage; an asset over its triangle cap; a part or garment that isn't closed (open, over-shared or doubled faces, which the FBX importer turns into holes); more than 4 bone influences or any weight on Root; a cage with the wrong vertex count or inner and outer UVs that differ; a garment over 4,000 triangles or a texture over 2,048; a body outside 3.5 to 9 studs.

8. **Render and grade.** `python3 scripts/roblox_character.py render art/3d/NAME/NAME.blend --out art/3d/NAME` writes `turntable_sheet.png`, `turntable.gif`, `kit.png` (body, garments, props, dressed), `cages.png` and `pose_test.png` (arms, head and a leg rotated, to show the rig and the clothes follow). A fresh agent that didn't build it gets only those PNGs and the sheets and scores: reads as the sheet, face, clothes separate cleanly, follows the pose, shippable. Fix and rerun until it scores shippable.

9. **Prove it in Studio (his desktop).** `DESKTOP_NOTE_3_STUDIO.md`: import the body as an R15 rig, the garments and props with the 3D Importer, run `CharacterKit.Assemble`, play-test a walk, and send a screenshot. Uploading or publishing waits for his look.

## The Open-Ro cage

Layered clothing needs a cage around the body and around each garment. Roblox's own template cages download from create.roblox.com; the cloud can't reach that and the files can't go in this public repo. So Open-Ro uses its own fixed cage: one tube per R15 part, the same vertex order and UVs on every character (a 4 x 4 UV atlas, one slot per part), fitted a few millimetres outside each body. A garment's inner cage is the body's cage and its outer cage is the same tube pushed past the garment, so the two always match vertex for vertex and UV for UV.

Not yet proven in Studio: whether WrapLayer/WrapTarget take this cage as well as Roblox's template. If they don't, the fallback is to fit Roblox's template cage on the desktop (downloaded there, kept out of the repo) with the same fit code. Record the result here after the first Studio test.

## Rules

- Original characters only. No anime character, no lookalike, no other artist's image as the sheet.
- The raw Hunyuan mesh is never the result, and the cleaned model isn't either until the fresh grader and the Studio test pass.
- Send the owner only real results: the sheets for his okay, then raw vs final, a turntable and the Studio screenshot, each with one plain line on what to judge.
- Free parts only: Hunyuan3D-2mv in his ComfyUI, Blender or `bpy`, numpy, scipy, Pillow.
