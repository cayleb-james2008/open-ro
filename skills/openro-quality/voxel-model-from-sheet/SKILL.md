---
name: voxel-model-from-sheet
description: Make a rigged, idle-animated voxel (blocky) 3D character, boss or pet for a 3D Roblox game from one multi-angle reference sheet, with free parts only (the owner's image tool, Blender, the free Blender MCP). Open-Ro's free stand-in for RoPilot's voxel route. Not for Anime Card Legends, which is pixel art.
---

# Voxel model from a reference sheet

Decision: `decisions/MODEL-001-voxel-from-sheet.md`. Free parts only: never RoPilot, never a paid generator (owner, 2026-12-11: "open-ro is meant to be an opensource free version of ropilot"). It is for 3D games; Anime Card Legends stays pixel art (owner: "it wont be used in ACL").

The route: his image tool draws a front/side/back reference sheet, `scripts/voxel_forge.py` turns it into an editable voxel model, you fix what the carve gets wrong, Blender builds the mesh, rig and idle loop and exports it, `scripts/voxel_check.py` proves it, and he grades it from pictures.

Everything is plain scripts, so the same run gives the same model. Your judgment goes into the sheet, the part split, the edits and the look, not into retyping the pipeline.

## One command

Once the sheet is drawn (step 1), one command runs steps 2 to 7:

```
python3 scripts/voxel_forge.py run sheet.png --out art/3d/NAME --name NAME --studs 5 [--height 96] [--glow "#ff8428,#fff0be"] [--parts parts.json] [--edits edits.json]
```

It finds Blender itself (`--blender PATH`, else `bpy` in this Python, else `blender` on PATH), stops at the first failing step and says which, and writes `run.json`: the settings, the part split, how long each step took, the check result and a fingerprint (hashes of the voxel model and its texture). The same sheet and settings give the same fingerprint on every run and every machine with the same Blender, so a model can be remade exactly from its sheet and `run.json`. It exits 0 on a pass, 2 when the check fails. Look at `renders/compare_views.png` after every run; use the single steps below when you need to look between them.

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

3. **Carve.** `python3 scripts/voxel_forge.py carve views --out model.vox.json --height 96`. Height in voxels: 48 is a simple blocky character, 96 is the detailed default for heroes, bosses and anything with trim, faces or props (it stays in the hundreds of triangles, see step 5); 24 to 32 for a pet. Open `parts.png` (front view coloured by part: head yellow, torso blue, arms red and purple, legs green, props orange, a grid line every 10 voxels). If the split is wrong, pass `--parts parts.json`:

   ```json
   {"hip": 18, "head_from": 62, "arms_from": 24, "torso_x": [10, 32],
    "accessories": [{"name": "Staff", "x": [3, 5], "z": [0, 62], "parent": "RightArm"},
                    {"name": "Staff", "x": [0, 9], "z": [62, 96], "parent": "RightArm"}]}
   ```

   Rows are voxels from the feet, columns from the left of the front view. `arms_from` keeps a robe or coat hem below the hands as body, so it keeps the body's depth. An accessory (staff, sword, tail, wings) gets its own bone from where it touches its parent; give it in several boxes if its shape needs them. A held one (parent an arm) moves with the hand; anything else also sways a little on its own. It is coloured from the views around whatever covers it, so a staff in front of a robe doesn't paint onto the robe. A creature without split legs or separate arms gets head and torso bones only; that is reported, not an error.

   Glow: `--glow "#ff8428,#fff0be"` (colours from the sheet) makes voxels of those colours glow: eyes, crystals, runes, lava. They go into a separate part, `NAME_Glow`. Each glow colour is kept exactly in the palette, so a small bright lantern isn't folded into a paler neighbour. The renders show glow parts as pure light in their own colour, the way Neon reads in Studio.

4. **Fix what the carve can't see.** The carve is a hull: front silhouette times side silhouette. It can't make a hole or a dent, it assumes left and right sides match, and a backpack or cape makes the whole torso that deep. Fix those with an edits file and `python3 scripts/voxel_forge.py edit model.vox.json edits.json`:

   ```json
   [{"op": "carve", "box": [3, 10, 20, 18, 14, 34]},
    {"op": "fill",  "box": [6, 10, 22, 15, 13, 34], "color": [227, 129, 46], "part": "Torso"},
    {"op": "paint", "box": [8, 0, 40, 9, 0, 41], "color": [30, 26, 31], "faces": ["ny"]}]
   ```

   Boxes are inclusive voxel coordinates `[x0, y0, z0, x1, y1, z1]`; x runs left to right as seen from the front, y from front (0) to back, z up from the feet. Face names: `ny` front, `py` back, `px`/`nx` sides, `pz` top, `nz` bottom. Keep the edits file: it is the record of what you changed and it reruns.

5. **Build.** `blender -b --factory-startup -P scripts/voxel_forge.py -- build model.vox.json --out build --name NAME --studs 5`. It writes `NAME.fbx` (mesh, rig, idle, embedded texture), `NAME.glb`, `NAME.obj` (no rig), `NAME.blend`, `build.json` and `studio-import.json` (the exact Studio importer settings for this model, step 9). The texture is an atlas with every voxel face's own colour and baked corner shading (ambient occlusion), so big flat areas still merge into a few triangles: the 96-voxel Ember Warden is about 800 triangles with a 1024 x 512 texture, under Roblox's 10,000 and 1024 limits. `--texture palette` is the old flat-colour route; `--bevel` lightens block edges (off by default, it stripes curved shapes); `--no-ao` turns the shading off. Every voxel is bound to one bone, so blocks never bend. The idle loop (2 s, 30 fps) breathes the upper body down and up, turns the torso and head a little and swings the arms outward only, so they never pass into the body. The head and torso mostly turn about the vertical axis: a nod would lift a hood or cap's front edge off the collar and open a gap.

6. **Check.** `blender -b --factory-startup -P scripts/voxel_check.py -- build/NAME.fbx --front views/front.png --studs 5 --out check.json`. It re-imports the FBX the way Studio will read it and fails on: more than 10,000 triangles, wrong height, not standing on the ground, no or oversized texture, no rig, loose or blended vertices, no idle, frozen idle, a loop that pops, or a front silhouette under 85% match with the sheet (measured in the rest pose, so the idle never counts against it). Fix and rebuild until it passes. A pass proves the file, not the look.

7. **Look, then show.** `blender -b --factory-startup -P scripts/voxel_forge.py -- render build/NAME.blend --out renders`, then `python3 scripts/voxel_forge.py sheet renders --front views/front.png`. A fresh agent that didn't build the model reads `compare_views.png` (sheet front, side and back beside the model's), `turntable_sheet.png` and `idle_sheet.png` (PNGs only; agents never open GIFs) and lists what differs from the sheet. Fix, rebuild, recheck. With the Blender MCP you can also open `NAME.blend` in his live Blender (`execute_blender_code`: `bpy.ops.wm.open_mainfile(filepath=...)`) and use `look` with `angles` or `frames`. Make the fix in the edits file, not by hand in Blender, so the model stays rebuildable.

8. **Log.** `python3 scripts/art_runlog.py add --character NAME --action idle --route voxel-sheet-carve --seconds S --generations N --check check.json`. After he grades it: `art_runlog.py kept --id ID --verdict kept|redo --words "his words"`.

9. **Into Studio (headless on a virtual display, or through Roblox Studio Control - never on his desktop session).** Home tab, Import 3D (Ctrl+M), pick `NAME.fbx`, and set exactly what `build/studio-import.json` lists (proven headless, 2026-12-12):
   - File General: Import Only as a Model ON; **Upload to Roblox OFF — it defaults ON, uncheck it before Import**; Add to Workspace ON; Set Pivot to Scene Origin ON.
   - File Transform: World Forward = Front, World Up = Top.
   - File Geometry: **Scale Unit = Meter**, Scale Factor = 1.

   Meter is not optional: these FBXs are exported in metres, so the Stud default reads the metre numbers as studs and the model lands about 3.57x too small (the 2026-06-16 metre-to-stud ratio change; 1 stud = 0.28 m here). At Meter the preview height reads the intended `--studs` height in studs, and the Polygon Count matches `build.json`'s triangles exactly — check both before importing. Then open the Animation Editor on it and import the same FBX's animation (Import, From FBX Animation) to see the idle play. Playtest and screenshot it standing in the game.

   Facing: imported models face -Z (standard Roblox forward), so the default edit camera sees their back — orbit around, do not rebuild for that. Glow: a glow part arrives as a second MeshPart only when the FBX actually contains a second mesh object (`NAME_Glow`); then set that part's Material to Neon by hand, since the FBX carries no glow material. Publishing the animation to Roblox is a one-way door: it waits for his look.

## What he grades

Send him `compare_views.png` (his sheet beside the model, front, side and back), `turntable_sheet.png` (all sides), `idle.gif` (the loop) and the Studio screenshot, with one plain line each on what he's looking at. Nothing else: no check JSON, no internal images.

## Known limits

- The hull can't make holes, dents, or anything visible only from a 3/4 angle; step 4 is where those get made.
- Left and right sides are assumed to match (the side view colours both sides).
- Auto parts cover bipeds and simple creatures; tails, wings, weapons and extra limbs need an `accessories` entry to get their own bone.
- Round shapes (hoods, domes, shoulder pads) come out as visible steps, one voxel each. That is the voxel look; a bigger height makes the steps smaller. Rounding them in code was tried (2026-12-11) and looked worse: ridges, a pinched face and three times the triangles.
- A thin prop or a rounded pad can look smaller on the model than on the sheet. The front silhouette matches the sheet cell for cell at the carve height, so it is the shape's depth and colour at that size, not a scale error. Draw it bigger or bolder on the sheet, or carve higher.
- Studio's importer scale and facing are proven (step 9, headless proof 2026-12-12). Still unproven: the Animation Editor's import of the baked idle.

## Example

`example/` holds proof runs on original test characters drawn by `scripts/voxel_testsheet.py` (not anyone's IP), with `runs.jsonl`:

- Ember Warden (`example/ember-warden/`, `--character ember-warden`), 96 voxels with a glowing staff: `parts.json` (staff accessory, `arms_from`), `before_after.png` (the first build against this one), `compare_views.png`, turntable and idle, `check.json` (pass: 804 triangles, 8 bones, silhouette 92%), `run.json` and `EmberWarden.fbx` for a glow import test.
- Glowcap (`example/glowcap/`, `--character glowcap`), 96 voxels, a mushroom with glowing cap spots and a lantern: the reproducibility proof. One `run` with no parts file and no edits passes (1,190 triangles, 7 bones, silhouette 97%), and repeated runs give the identical fingerprint in `run.json`.
