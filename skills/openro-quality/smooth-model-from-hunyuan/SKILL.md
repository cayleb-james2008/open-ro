---
name: smooth-model-from-hunyuan
description: Make a hard 3D model for a 3D Roblox game (an organic creature, a boss, a complex silhouette, anything more than a basic block boy) from one front/side/back reference sheet. Free local Hunyuan3D-2mv on the owner's desktop makes a raw shape as a starting point only; free scripts in Blender clean it, rebuild the parts it gets wrong, paint it from the sheet, check it against Roblox limits, and a fresh grader judges each round. Basic block boys and simple props go to the normal tools, not here. Never RoPilot, never a paid generator.
---

# Smooth model from Hunyuan3D, cleaned up

Decision: `decisions/MODEL-002-hunyuan-baseline.md`. Owner, 2026-12-11: "when it's generating models, we take it as a strong baseline, but it needs a lot of touch ups and iteration by the main model to actually make final. That could also be a way of generating 3D models that aren't the pixel or voxel style."

## When to use it (and when not)

Owner, 2026-12-11: "huanyan should be used in open-ro for all the most difficult models", "and anything more difficult then a basic block boy". On the first test character, a simple boy built from rounded blocks: "thats also a poor usecase of huanyan, you coulda made that model better with just the normal tools."

- **Normal tools, not Hunyuan:** a basic block boy (a body that is a stack of boxes, cylinders and spheres: blocky head, box torso, tube limbs, block boots) and simple props (crates, coins, signs, a sword that is a few boxes). Voxel style goes to `voxel-model-from-sheet`; smooth or low-poly style is built from primitives in Blender (`reference-to-roblox-model`). Primitives give clean edges, exact proportions and tiny triangle counts that a generated mesh can't beat.
- **Hunyuan plus cleanup (this skill):** anything harder than that. Organic creatures and animals (four legs, tails, wings, snouts, horns, antlers), bosses and monsters, flowing or layered shapes (robes, capes, hair, fur, manes, tentacles), complex silhouettes, and dense overlapping detail (armour over cloth, gear over a body) that would take dozens of hand-placed primitives and still look stiff.
- **Not sure:** if you can list every part of the model as a primitive in one short line, it is a block boy: use the normal tools.

The raw Hunyuan mesh is never the result. It is a 200,000-triangle shape with no usable texture, floaters, holes and a random facing. Everything after it is plain scripts, so the same raw and settings give the same model. Your judgment goes into the sheet, the settings, and the touch-up rounds the grader asks for.

Free parts only: Hunyuan3D-2mv in the ComfyUI already on his desktop (shape only, no Hunyuan paint model), Blender (or `pip install bpy`), numpy, scipy, Pillow. Never RoPilot, never a paid generator, never other people's models. It is for 3D games; Anime Card Legends stays pixel art.

## Route

1. **Sheet.** One image, front, side (facing left) and back in a row, white background, same height, feet on one line, arms a little away from the body. The voxel skill's step 1 prompt works; ask for "smooth stylised 3D game character" instead of voxel. Original characters only. Cut it into `views/` (`front.png`, `left.png`, `back.png`, square, white background) with `scripts/voxel_forge.py cut`, then keep `views/masks.npz` (front and side silhouettes) for the check. The three views must agree on colours and parts: every disagreement becomes a seam on the model.

2. **Raw shape (his desktop, about 5 minutes).** With ComfyUI running (`workflows/comfy/README.md` start flags):
   `python3 scripts/smooth_forge.py generate VIEWS_DIR --out raw.glb`
   It fills `workflows/comfy/hunyuan3d2_mv_shape.api.json` (seed 42, 30 steps, octree 256) and saves `raw.glb` and `raw.json`. Hand this step to the desktop session with a note like `DESKTOP_NOTE.md`; it needs the 5 GB `hunyuan3d-dit-v2-mv` checkpoint once.

3. **Clean, paint, check, render (cloud, under a minute):**
   `python3 scripts/smooth_forge.py run raw.glb --views VIEWS_DIR --out art/3d/NAME --name NAME --studs 5`
   - clean: weld, turn to face front (auto yaw), drop floaters, fill holes, voxel remesh (0.006 of the height), smooth (12 passes), decimate to 6,000 triangles, drop crumbs left by the decimate, scale to studs with the pivot between the feet, unwrap UVs.
   - paint: strips the sheet's ink lines and soft rims, projects front and back first and the side only where they can't see, fills hidden spots from neighbours in 3D, snaps to a palette of up to 12 colours, smooths colour zones in 3D (small colours such as eyes keep a lighter blur so they survive), cleans specks, pads UV islands, 1024 texture.
   - finish: smooths the surface under small painted details (lenses, buckles) so they read cleaner, exports `NAME.fbx` (embedded texture), `NAME.glb`, `NAME.obj`.
   - check: `scripts/smooth_check.py` re-imports the FBX and fails (exit 3) on more than 10,000 triangles, height more than 10% off, not on the ground, open or non-manifold edges, more than one piece, UVs outside 0 to 1, no texture or one over 1024, or a front silhouette under 85% (side under 80%) match with the sheet.
   - render: Cycles turntable, raw beside final, sheet beside model. Writes `run.json` with every setting and step time.

4. **Grade with a fresh agent, then touch up.** Give an agent that didn't build it only the PNGs (`renders/raw_vs_final.png`, `turntable_sheet.png`, `compare_views.png`, a head close-up) and the sheet. Ask for scores out of 10 on: better than raw, reads as the sheet, surface, texture, shippable; and a list of defects with where they are. Fix and rerun until it scores shippable. Fixes that are settings go in the `run` command; anything the scripts can't fix is a touch-up round (below).

5. **Into Studio (his desktop session).** Import 3D, `NAME.fbx`, check it reads about `--studs` tall. It is a static mesh. A character that moves, wears clothes or carries gear goes on to `roblox-character-kit`, which rigs it as R15 and splits off the clothing and props. Uploading or publishing waits for his look.

## Touch-up rounds: rebuild what Hunyuan got wrong

The scripts clean what Hunyuan got roughly right. Where it got a small hard-edged part wrong (a melted pouch, goggles as lumps, doubled boots), smoothing and paint can't save it: rebuild it with a parts file, `--parts parts.json` on `run`. It stays rebuildable, the way the voxel route keeps an edits file.

```json
{"unit": "studs",
 "parts": [
  {"name": "LensL", "shape": "disc", "attach": {"from": "front", "x": 0.30, "z": 4.19, "spread": 0.2, "lift": 0.06},
   "radius": 0.165, "depth": 0.12, "color": "#fabe30"},
  {"name": "RimL", "shape": "ring", "attach": {"from": "front", "x": 0.30, "z": 4.19, "spread": 0.2, "lift": 0.06},
   "radius": 0.175, "thickness": 0.03, "color": "#615961"},
  {"name": "BootL", "shape": "box", "at": [0.425, -0.165, 0.235], "size": [0.6, 1.03, 0.47], "round": 0.12, "color": "#6b4021"}],
 "repaint": [{"box": [0.5, -0.7, 1.2, 1.3, 0.7, 2.4], "color": "#966131", "to": "#272d4b"}],
 "stripes": [{"z": [1.565, 1.60], "on": "#272d4b", "color": "#615961", "max_x": 1.0}]}
```

- Units are studs, origin between the feet on the ground, +X the model's left hand (image-right in the front view), -Y the front. Measure from the sheet (front view: pixels from the centre line over pixels per stud) and from the cleaned model.
- `box` (rounded by `round`), `disc` (a cylinder whose front face sits on the surface) and `ring` (a torus rim). `at` places a part; `attach` casts rays from a side and sits the part on the surface there, facing out of it, so lenses follow the curve of a hat.
- Each part keeps its exact flat colour, never gets smoothed, and joins the model as its own closed piece (the check then allows 1 + the number of parts).
- `repaint`: a colour inside a box takes the nearest other colour (or only `to`), to clear what the wrong part left painted on the body.
- `stripes`: thin lines the ink removal took away, like belt lines, drawn back at set heights on one colour.

Rebuild only small hard-edged parts. If the main body is wrong, fix the sheet and generate again.

## What he grades

Send `raw_vs_final.png` (raw Hunyuan beside the cleaned model) and `turntable_sheet.png` (eight angles), with one plain line each on what to judge. Nothing else: no check JSON, no internal images.

## Known limits

- Hunyuan's shape is the ceiling for any part this route doesn't rebuild.
- No ink lines, rims or fine trim: the palette paint is flat zones. Thin straps and belt lines often blur away.
- Where the sheet's views disagree, the texture shows a seam on the side.
- Static mesh, no rig yet.

## Time and cost

Free. About 5 minutes on his desktop GPU for the raw shape, under a minute in the cloud for the rest (Bramble Courier: clean 15 s, paint 18 s, render 12 s).

## Example

`example/bramble-courier/`: the pipeline's test fixture (sheet, views, raw Hunyuan shape, `parts.json`, final FBX and texture, renders, `run.json`, `check.json`). It is a basic block boy, so it shows how the scripts work, not a model to make this way: the owner called it a poor use of Hunyuan.
