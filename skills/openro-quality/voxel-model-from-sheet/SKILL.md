---
name: voxel-model-from-sheet
description: Make a rigged, idle-animated voxel (blocky) 3D character, boss or pet for a 3D Roblox game from one multi-angle reference sheet, with free parts only (the owner's image tool, Blender, the free Blender MCP). Open-Ro's free stand-in for RoPilot's voxel route. Not for Anime Card Legends, which is pixel art.
---

# Voxel model from a reference sheet

Decision: `decisions/MODEL-001-voxel-from-sheet.md`. Free parts only: never RoPilot, never a paid generator (owner, 2026-12-11: "open-ro is meant to be an opensource free version of ropilot"). It is for 3D games; Anime Card Legends stays pixel art (owner: "it wont be used in ACL").

The route: his image tool draws a front/side/back reference sheet, `scripts/voxel_forge.py` turns it into an editable voxel model, you fix what the carve gets wrong, Blender builds the mesh, rig and idle loop and exports it, `scripts/voxel_check.py` proves it, and he grades it from pictures.

Everything is plain scripts, so the same run gives the same model. Your judgment goes into the sheet, the part split, the edits and the look, not into retyping the pipeline.

## What you need

- Python 3 with Pillow and numpy (cut, carve, edit, sheet).
- Blender 4.2 or newer (build, render, check): `blender -b --factory-startup -P <script> -- <args>`. In the cloud, `pip install bpy` (Blender as a Python module, needs the matching Python, 3.13 for bpy 5.3) runs the same scripts with plain `python`.
- Optional, on the owner's desktop: the Blender MCP so an agent can watch and work in his live Blender. It is `mcp-for-blender` (formerly `blender-mcp`, github.com/ahujasid/mcp-for-blender, GPL-3.0, free). Use only its free parts: `execute_blender_code`, `look`, `get_scene_info`. Never `generate_3d`, its Premium generators, or Sketchfab and other asset downloads: they cost money or bring in other people's models. Turn off its usage pings with `DISABLE_TELEMETRY=true` in the MCP config. Installing it changes his machine, so it waits for his yes.

## Steps

Work in the game's repo, one folder per model, for example `art/3d/<name>/`.

1. **Reference sheet (his image tool).** One image, three full-body views in a row. Prompt, with his idea and the game preset's style:

   > Character turnaround reference sheet for a chunky voxel 3D game model (blocky, like a Roblox voxel character) of: IDEA. Three full-body views in one row, left to right: front, side facing left, back. Same height and scale in all three, feet on one line, relaxed A-pose with the arms a little away from the body, symmetric left and right. Flat pure white background, no ground shadow, no gradient, no text. Flat colours, clear blocky shapes, 8 to 12 colours.

   Look at it before going on: three views, same height, arms clear of the body in the front view, nothing cropped. Redraw rather than fix a bad sheet in code. For a game with a preset (reference or Pinterest rule), follow the preset.

2. **Cut.** `python3 scripts/voxel_forge.py cut sheet.png --out views` (add `--views front,skip,side,back` when the sheet has a 3/4 view, `--side-faces right` when the side view faces right). Open `views/panels.png`: one red box per view, labels ignored. Exit 3 means the panel count is wrong: name every panel.

3. **Carve.** `python3 scripts/voxel_forge.py carve views --out model.vox.json --height 48`. Height in voxels: about 24 to 32 for a pet, 40 to 56 for a character, 64 to 96 for a boss. Open `parts.png` (front view coloured by part: head yellow, torso blue, arms red and purple, legs green). If the split is wrong, pass `--parts parts.json` with any of `{"hip": z, "head_from": z, "torso_x": [x0, x1]}` (voxel rows from the feet, columns from the left of the front view). A creature without split legs or separate arms gets head and torso bones only; that is reported, not an error.

4. **Fix what the carve can't see.** The carve is a hull: front silhouette times side silhouette. It can't make a hole or a dent, it assumes left and right sides match, and a backpack or cape makes the whole torso that deep. Fix those with an edits file and `python3 scripts/voxel_forge.py edit model.vox.json edits.json`:

   ```json
   [{"op": "carve", "box": [3, 10, 20, 18, 14, 34]},
    {"op": "fill",  "box": [6, 10, 22, 15, 13, 34], "color": [227, 129, 46], "part": "Torso"},
    {"op": "paint", "box": [8, 0, 40, 9, 0, 41], "color": [30, 26, 31], "faces": ["ny"]}]
   ```

   Boxes are inclusive voxel coordinates `[x0, y0, z0, x1, y1, z1]`; x runs left to right as seen from the front, y from front (0) to back, z up from the feet. Face names: `ny` front, `py` back, `px`/`nx` sides, `pz` top, `nz` bottom. Keep the edits file: it is the record of what you changed and it reruns.

5. **Build.** `blender -b --factory-startup -P scripts/voxel_forge.py -- build model.vox.json --out build --name NAME --studs 5`. It writes `NAME.fbx` (mesh, rig, idle, embedded texture), `NAME.glb`, `NAME.obj` (no rig), `NAME.blend` and `build.json`. Greedy meshing keeps a character in the hundreds of triangles. Every voxel is bound to one bone, so blocks never bend. The idle loop (2 s, 30 fps) sways the torso and head and swings the arms outward only, so they never pass into the body.

6. **Check.** `blender -b --factory-startup -P scripts/voxel_check.py -- build/NAME.fbx --front views/front.png --studs 5 --out check.json`. It re-imports the FBX the way Studio will read it and fails on: more than 10,000 triangles, wrong height, not standing on the ground, no or oversized texture, no rig, loose or blended vertices, no idle, frozen idle, a loop that pops, or a front silhouette under 85% match with the sheet. Fix and rebuild until it passes. A pass proves the file, not the look.

7. **Look, then show.** `blender -b --factory-startup -P scripts/voxel_forge.py -- render build/NAME.blend --out renders`, then `python3 scripts/voxel_forge.py sheet renders --front views/front.png`. A fresh agent that didn't build the model reads `compare_front.png`, `turntable_sheet.png` and `idle_sheet.png` (PNGs only; agents never open GIFs) and lists what differs from the sheet. Fix, rebuild, recheck. With the Blender MCP you can also open `NAME.blend` in his live Blender (`execute_blender_code`: `bpy.ops.wm.open_mainfile(filepath=...)`) and use `look` with `angles` or `frames`. Make the fix in the edits file, not by hand in Blender, so the model stays rebuildable.

8. **Log.** `python3 scripts/art_runlog.py add --character NAME --action idle --route voxel-sheet-carve --seconds S --generations N --check check.json`. After he grades it: `art_runlog.py kept --id ID --verdict kept|redo --words "his words"`.

9. **Into Studio (his desktop session).** Home tab, Import 3D, pick `NAME.fbx`. In the importer, check the size reads about the `--studs` height; if not, set the file's scale unit to Meter and look again. Import it as a rig, then open the Animation Editor on it and import the same FBX's animation (Import, From FBX Animation) to see the idle play. Playtest and screenshot it standing in the game. If it faces away from the camera, rebuild with `--flip-forward`. Uploading the model or publishing the animation to Roblox is a one-way door: it waits for his look.

## What he grades

Send him `compare_front.png` (his sheet beside the model's front), `turntable_sheet.png` (all sides), `idle.gif` (the loop) and the Studio screenshot, with one plain line each on what he's looking at. Nothing else: no check JSON, no internal images.

## Known limits

- The hull can't make holes, dents, or anything visible only from a 3/4 angle; step 4 is where those get made.
- Left and right sides are assumed to match (the side view colours both sides).
- Auto parts cover bipeds and simple creatures; tails, wings and extra limbs ride on the torso bone until someone adds bones in Blender.
- Unproven until the first desktop run: how Studio's importer reads the FBX's scale and facing, and the Animation Editor's import of the baked idle.

## Example

`example/` holds the first proof run on an original test character (Moss Scout, drawn by `scripts/voxel_testsheet.py`, not anyone's IP): the sheet, `parts.png`, `compare_front.png`, `turntable_sheet.png`, `idle_sheet.png`, the GIFs, `check.json` (pass: 386 triangles, 5 studs, 7 bones, 4 moving, silhouette 93%), `MossScout.fbx` for a first Studio import test, and `runs.jsonl`.
