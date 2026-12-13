---
name: object-modeling
description: Model a 3D object or building (prop, furniture, street piece, house, shop) in Blender in a stylized toy low-poly style from the requester's reference (asked for first, ideally images in 3 views), applying principles rather than copying templates, as a Python generator script driven live through the Blender MCP, or teach the user to model it by hand. Ring-by-ring ("floors") method, measured against the reference by sections, recesses with straight walls, sharp corners or a single straight chamfer, a slight bend at the end, mesh check and side-by-side renders. Use when the user asks to model, remake, polish or match a piece, or asks for help in Blender.
---

# Object modeling in a toy low-poly style

A method proven in practice (a street lamp, benches, mailboxes, houses, a shop, a corner store). It works for any
object with a reference: bench, lantern, sign, fence, mailbox, hydrant, house...

The result is a **Python script** that builds the piece from scratch. The script is the source; the mesh is output.

**Principles, not templates.** This skill is a shortcut to the principles and good practices that get to the piece
*the requester wants*. It is not a house to copy and paste. The examples and the ready pieces show the principles
applied once; every new piece starts from **its own reference** (ask for it, always) and keeps what defines it. A gate
asked for is modeled from that gate's reference, in the style, never "our gate" again.

**Project first:** if the project has its own modeling conventions (a `CLAUDE.md`, a docs page about art, a
palette, material names, an export tool), read them before starting and follow them on top of this skill.

## Files in this skill
- `./scripts/rings.py`: build the piece ring by ring (rings, steps, recesses, bend, check).
- `./scripts/measure.py`: import the reference, measure sections, compare and render.
- `./scripts/workshop.py`: the `Workshop` of small details (crooked box, lathe, tube, planks, stones, bar, bush) and
  the building tools `profile`, `bend_roof` (with `segments`), `plate_roof` (the light roof), `sheet`, `lean`. Also
  `material(name, hex)`. `roof` (tile by tile) is legacy: heavy, avoid it.
- `./scripts/buried.py`: `remove(obj)` deletes the faces buried inside other blocks before export.
- `./scripts/architecture.py`: ready architecture pieces (window, door, awning, valance, lantern, sign, bench, pot,
  chimney) and the stylized ones (protruding frame, framed window, roof plate, sconce, potted plant with big leaves).
  Starting points: use one as is only when the reference asks for that same piece; otherwise adapt it or write a new
  one.
- `examples/street_lamp.py`: a whole lamp post with the method. The structure to copy for objects.
- `examples/cottage.py`: a whole house with the method. The structure to copy for buildings (copy the method and the
  order of the steps, never the look).

## Prerequisites
- **Blender** 4.2 or newer (tested on 5.2).
- **Blender MCP** connected to Claude Code (the `blender-mcp` add-on running inside Blender plus its MCP server), so
  the scripts can run live with `execute_blender_code` and you can call `get_scene_info` and
  `get_viewport_screenshot`. Without the MCP, run the same scripts in the background:
  `blender -b --factory-startup -P <script.py>`.
- Nothing else: the scripts only use Blender's bundled Python (`bpy`, `bmesh`, `mathutils`).

## Starting a session
1. **Look at the open Blender (MCP):** call `get_scene_info`. Each piece lives in its own collection ("My Lamp",
   "My Bench"...). Hide the rest (exclude other collections from the view layer).
2. **Load the libraries** from this skill's folder (the skill base directory is given when the skill loads). Repeat
   the reload whenever you edit the `.py` files:
   ```python
   import sys, importlib; sys.path.insert(0, r"<skill base directory>/scripts")
   import rings as R, measure as M, workshop as W, architecture as A
   for m in (R, M, W, A): importlib.reload(m)
   ```
3. **Ask for the reference, always, before modeling.** Best: **images in 3 views** (front, side and a 3/4 or top
   view) of the piece the user wants; a model file (FBX/GLB) also works. Ask where it is if unsure. Without one, do
   not invent: ask for it, or for a few photos or a sketch and the 3 or 4 things that matter most. Note what the user
   says the image is for (exact match, or only mood).
4. **Find your current version.** If the piece already exists as a generator in the project, run it live and render
   it in the same 3 views, so the user can point at what to change and you both look at the same thing.
5. **Work in a scratch file.** The new generator lives in a scratch/temporary folder while it is being polished,
   copied from `examples/street_lamp.py`. It only goes into the project when the user approves.

## Library quick reference
| Function | Purpose |
|---|---|
| `M.import_reference(fbx, obj, name, x=2, turn_z=0)` | Brings the reference next to the piece, base on the floor, locked. Children (glass, lights) are deleted. |
| `M.bounds(name)` / `M.floors(name, zmin, zmax, cx)` / `M.sections(name, zs, cx)` | Total size, heights holding vertices and widths per height. |
| `M.compare(mine, ref, zs, cx_mine, cx_ref, radius, axis)` | Table by height (or by x with `axis="x"`); `<--` marks differences over 1 cm. |
| `M.colors(ref)` / `M.colors_to_materials(ref)` | Reference colors (hex, faces, mean height) and conversion to materials so the render shows them. |
| `M.render(png, target, distance, elevation, azimuth, res=(w, h))` | Workbench render, 85 mm lens. |
| `R.ring` / `R.polygon` / `R.stack` / `R.bridge` / `R.step` | Rings and walls. `stack` takes `(z, width, chamfer, depth)` for rectangular pieces. |
| `R.side_faces` + `R.recess` | Panel or window as a recess, on one face or a column of upright faces. |
| `R.rotate` / `R.move` | Lay down or place a block (slat, arm, rail) after building and recessing it. |
| `R.bend` / `R.close` / `R.check` | Slight crookedness, weld and normals, closed mesh. |
| `w = W.Workshop(MATS, seed)` | Many pieces in one bmesh, each with its material and a repeatable random; `w.build(name, collection, pos)` welds, checks and creates the object. |
| `w.box(c, size, mat, chamfer, rot, taper, segments)` / `w.bar(p0, p1, section, mat)` | Crooked block; `segments` = long piece that bends along. Bar = straight piece between two points (brace). |
| `w.lathe([(z, r)], mat, sides)` / `w.tube(points, radius, mat, smooth)` | Round by floors (globe, barrel, pot); curved tube (hose, pipe). |
| `w.roof(L, W, H, mats, tile)` / `w.planks(...)` / `w.stones(...)` / `w.bush(...)` | Tiles one by one, planks, loose stones, bush with flowers. |
| `w.profile(vs, [(z, fx, fy)])` | **Walls by floors:** slices everything at the floors and scales x/y; details follow the belly. |
| `w.bend_roof(vs, L, W, sag, saddle, curl, z0, ramp)` | **Drawn roof:** concave slopes, ridge dipping in the middle, ends curling up. |
| `w.lean(vs, z0, z1, dx, dy)` | The piece or the whole building leans. |
| `A.window` / `A.door` / `A.awning` / `A.valance` / ... | Architecture pieces built facing -Y, base at z = 0. |
| `A.frame` / `A.framed_window` / `A.roof_plate` / `A.sconce` / `A.potted_plant` / `A.big_leaf` / `A.scroll` | **Stylized pieces:** fat protruding frame with marked chamfers, window with cornice, sill and few thick bars, big roof plate with fat ribs, oversized lantern, pot with big leaves, iron scroll. |

## The style (what works and what does not)

**Do:**
- **Toy, illustrative, playful.** Simple chubby shapes, exaggerated proportions. Nothing realistic.
- **Sharp corners**, or a **single straight chamfer** on the corner (8 vertices on a rectangle, no vertex in the
  middle of the cut).
- **90-degree angles**: steps, ledges and recess backs are flat and straight.
- **Details as recesses:** panel or window = flat frame + straight walls going in + flat back. Looks inlaid.
- **A "crooked", organic shape:**
  - the piece thickens and thins by extra floors (hourglass shaft, a lantern that flares in a curve);
  - it bends slightly as a whole (about 2 % of the height).
- **Small notches**, like a 2 cm V in the middle of a lid side.
- **Match the reference in size and silhouette**, measured in numbers, not by eye.
- **Lots of detail, caricature-like.** Low poly is not "little detail": the beauty is in the small things. Exposed
  timber with knee braces, a base of loose stones, a window with frame, sill and mullions, a plank door with ironwork,
  flower boxes, lanterns, hanging signs, barrels, little plants. Steep roof, big eaves, jutting upper floor. A building
  made only of smooth blocks with recesses reads as "good, but missing detail".
- **A light roof: a big bent block with a few plates standing out, never tile by tile.** One slab per slope (soffit
  under, tile on top) bent in at most 2 or 3 rectangles each way, then loose plates of mixed widths sunk into it (only a
  step shows), few at the ridge and more toward the eaves, a few hanging past the eave so the outline is uneven; the
  ridge in 2 or 3 big caps (`plate_roof`). The same for every long run: a gable trim, a barge board or a row of bricks is
  2 or 3 pieces, not one every 30 cm.
- **Light enough for a game.** Budget: a common house 3,000 to 6,000 triangles, a landmark (church, station) up to
  about 10,000. Count them (`len(obj.data.loop_triangles)`) and say the number. What costs most and shows least: tiles
  one by one, many thin repeated bits, arches and circles with many segments, slices across flat faces, and faces
  buried inside other blocks (`buried.remove`).
- **Stylized and minimal, not realistic: few chunky pieces, each with character.** Detail means *a few readable
  things*, not many thin repeated ones. Bending the walls is not enough; every accessory of the reference gets the
  same treatment. The principles, for any piece:
  - **Thicken what is thin:** bars, frames, rails, caps and plates 2 to 3 times their real thickness.
  - **Cut the count:** half the bars, slats, tiles, waves or rows; make each one bigger.
  - **Exaggerate depth:** what juts out juts out more (frames, sills, caps, eaves, corbels).
  - **Mark the edges:** cut outer corners and a single chamfer on front edges, big enough to read from afar.
  - **Oversize the one accessory that tells the story** (a lantern, a sign, a pot) by 1.2 to 1.3x.
  - **Keep the shape that identifies it** (an arch, a gable, a rounded top, a pattern) and drop the noise around it
    (bunting, rows of small flags, thin wires).
  - Examples of these principles applied once (in `architecture.py`; examples, not the answer): a window with a fat
    frame jutting 17 cm, cut corners, cornice and sill (`A.framed_window`); a gate leaf with a thick frame, one fat
    arch and a round medallion instead of nested thin arches; roof sheets as big plates with 2 fat ribs in overlapping
    rows (`A.roof_plate`); a 1.25x lantern with a bulging glass (`A.sconce`); a pot with a few big folded leaves
    (`A.potted_plant`); parapet tiles as one row of big thick plates with cut corners in two alternating colors.

**Do not:**
- **Bevel modifier or rounding** ("too round"). Round parts are polygons with few sides: an arch in 6 segments, a
  round window in 8, a column in 6 to 8, each curve of a gable in 3. If the game smooths normals below ~60° (the soft
  look, like a hand-painted character), these few segments read round anyway; never more segments "to make it smooth".
- **Ramp** instead of a recess (an inset with depth makes a sloped wall).
- **Unneeded vertices:** a vertex in line with its neighbors, or an extra ring that does not change the shape. A flat
  face (a facade, a wall between windows) has no lines across it: a profile floor that slices every window and door at
  one height is the usual culprit.
- **A loop cut around the whole piece** when only one face needed it.
- Everything straight and perfect (looks like CAD, not a toy).
- **Realistic repetition:** many thin waves, rods, slats or tiny tiles in a row. Fewer, bigger, chunkier.
- **A roof (or a slab) subdivided into a grid** "so it bends smoothly": 2 or 3 rectangles each way, bent at the nodes.
- **Copy-paste templates:** the same window, gate or lantern from the library or an example dropped into every new
  building. Each building gets the pieces its reference shows; houses of one street must not look like clones.
- **Modeling without a reference**, or from memory of a "typical" piece when the user has a specific one in mind.

When unsure about a taste (chamfer or sharp corner, how much to bend), render both options and ask.

## The method

### 1. Reference next to the piece, locked
- Import with `M.import_reference(fbx, "<object in the fbx>", "Reference_<Piece>", x=2.0)`. The base goes to z=0, the
  piece sits at x=2, locked (`hide_select`).
- Your piece sits at x=0.
- If the reference is only an image, estimate the sizes from something known (a 2.1 m door, a 1.5 m car) and confirm
  with the user. If the user says the image is only for mood, take the rooms, placement and feel, and invent the rest.
- Reference material is for consultation only: names, comments and docs in the generator are your own.

### 1b. Translate the reference into the style
Before any code, write down for the user, in a short list:
- **What defines this piece** (3 to 6 traits you will keep): silhouette, proportions, the shapes that make it this
  one (the kind of gate, the window pattern, the roof type, the porch, a wall in front), materials and colors.
- **How each trait becomes stylized** with the principles: what gets thicker, what gets fewer, what juts out, what is
  oversized, what is dropped as noise.
- **What comes from the library and what is new:** a library piece only when the reference shows that same piece;
  adapt it (size, count, profile) or write a new function when it differs.

Confirm the list when anything is unclear; it is cheaper than remodeling.

### 2. Measure before modeling
- `M.bounds(name)`: total box (width, depth, height).
- `M.floors(name, zmin, zmax, cx=2.0)`: heights where the reference has vertices. Shows how it was built: ledges,
  waists, window edges, and how many vertices per ring (4 = sharp corner, 8 = chamfer).
- `M.sections(name, zs, cx=2.0)`: width and depth at each height. Cut at the heights that matter: edges, waists, the
  middle of each block.
- For wide or lying pieces (bench, fence):
  - **Side profile:** `M.sections(name, [-0.9, 0, 0.9], cx=..., radius=..., axis="x")` gives depth and height at each x.
  - **Distance and radius:** move the reference away (`x` = width + 1 m) and pass `radius` = half the width + margin,
    so the sections do not catch the other piece.
- Also look at renders from 3 angles (front, 3/4, top) with `M.render`. Numbers give the size; the image gives the
  character.

### 3. Split into blocks, and each block into floors
- Say the piece anatomy out loud to the user (e.g. foot, lid, shaft, collar, lantern, roof, top). It helps a lot.
- Each block is a stack of rings `(z, width[, chamfer])`:
  - **Two rings at the same z with different widths** = a flat 90-degree step (a ledge).
  - **A curve** = extra floors with widths growing non-linearly (slow at the bottom, fast at the top). There is no
    "curve" without vertices; the curve is made of floors.
  - **A round part** (table leg, trunk) = `R.polygon` with 6 to 10 sides, never smooth.
- **Pieces that are not towers** (bench, fence, sign, table) are a set of blocks. Each block is a short stack built
  upright around the origin, then placed:
  - Build the block upright, long axis along z, with `(z, width, chamfer, depth)`. Example: a 1.9 m x 17 cm x 7 cm slat
    with a 1 cm chamfer:
    ```python
    before = set(bm.verts)
    R.stack(bm, [(0, 0.07, 0.01, 0.17), (1.9, 0.07, 0.01, 0.17)])   # width 7 becomes the thickness when laid down
    slat = set(bm.verts) - before
    ```
    Then `R.rotate(bm, slat, 90, "Y")` lays it along +X (0 to 1.9) and `R.move(bm, slat, (-0.95, y, height))` centers it.
    - Rotating in Y turns the width (x) into the height; the depth (y) stays.
    - Check with `min`/`max` of the vertices: rotating around the wrong axis is the most common mistake.
  - Cut recesses and notches while the block is still upright.
  - Keep the vertices of each block: `[v for r in rings for v in r]` plus the recess ones, or the set difference.
  - Blocks that only touch can stay separate in the same object (each one closed). `check` works per block.
- Tilts (backrest, splayed legs) = `R.rotate` with a few degrees (8 to 15). Toy-like, no curve needed.

### 4. Write the generator (a script), do not edit the mesh bit by bit
- One script with **all numbers at the top**, copied from the measurements: copy `examples/street_lamp.py`.
- Each tweak = change a number and run again. Editing the mesh point by point (dissolve, loop cut, merge) breaks the
  piece; rebuilding from scratch is clean and repeatable.
- Order: blocks -> recesses and notches -> `R.close` -> `R.bend` -> `R.close` -> `R.check` -> object.
- Live (MCP): `exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__file__": p, "NAME": "My_<Piece>"})`.

### 5. Details
- **Recess:** `R.recess(bm, faces, side, depth, bottom, top)`. Works on one face or a column of faces on a curved wall.
  - `bottom=0` or `top=0`: the recess touches the edge and the neighbor face (e.g. the lid ledge) becomes its ceiling.
  - Pick every column with `R.side_faces` **before** cutting the first recess.
  - Do not put a floor inside the frame band.
  - Only works on upright faces (floors along z). To recess a lying top, build it upright, recess, then rotate.
  - The returned back faces take the glass material or a darker wood.
- **Corner chamfer:** `R.ring(bm, z, w, chamfer=c)`. In practice 3 to 6 cm; small pieces 1 to 2 cm.
- **Different counts** between blocks (4 -> 8 -> 12 vertices): `R.step`.
- **Notch:** its own ring with the middle vertex of each side pulled in (see `lid_ring` in the lamp example).
- **Crooked:** `R.bend(bm, z0, z1, dx, dy)`, always at the end. With small values the recess walls stay almost straight.

### 5b. Buildings (house, shop, shed, kiosk): the lamp post applied to the whole house
A building is also a lamp post. Detail only in the accessories is not enough: with plumb walls and a ruler-straight
roof, the house looks "straight" even full of small things. Copy `examples/cottage.py` and follow the rules:

1. **Walls that flare, never a plumb box: floor and top.**
   - Use `PROFILE = [(z, fx, fy)]` with **two floors**: the floor (1.0) and the top (1.025-1.05): the wall opens
     straight toward the eave. The crooked look comes from the flare, the drawn roof, the crooked pieces and the lean.
   - **No waist floor** (changed 2026-12-10): a floor in the middle slices every window, post and door at that height
     and leaves lines across flat faces, for a crease nobody sees from the game camera.
   - Each storey has its own profile (ground floor and upper floor flare separately).
   - Chamfered plaster corners (5 to 8 cm).
2. **Build straight and deform together.** Build the wall, posts, windows, door, awning and lantern straight in a
   `wall` group and pass everything through `w.profile(wall, PROFILE)`. The profile slices the mesh at the floors and
   scales x/y, so every detail follows the wall belly.
   - The plinth, steps, bench and bushes stay out (a `ground` group).
3. **A drawn roof, never flat, and light.** Build it with `w.plate_roof(..., segments=BEND)` (one slab per slope,
   loose plates sunk in it, 2-3 ridge caps; `ends` keeps the plates off a facade or gable that rises above the roof:
   give the facade's depth) and bend it with `w.bend_roof(..., segments=BEND)`, `BEND = (3, 2)`:
   - `sag` ~0.2 m: each slope concave;
   - `saddle` ~0.15 m: the ridge dips in the middle;
   - `curl` ~0.2 m: the ends rise.

   The bend is read at the segment nodes and is straight between them, so the roof is a few big bent rectangles. To
   keep things attached:
   - **Bend everything that touches the roof with the same `segments`** (the roof, the wall tops, the gable, the
     dormer, the chimney): they all follow one polyline, nothing floats or cuts through.
   - **Long pieces in exactly that many segments** (fascia and top plate: `segments=BEND[0]`; gable triangle and barge
     board: one vertex or bar per `BEND[1]`). More segments are vertices in line, fewer do not bend.
   - **The wall follows the ridge and the ends gradually:** `z0` = eave, `ramp` up to the top of the wall.
   - **The sag only touches what meets the roof** (gable triangle with vertices on the slopes, dormer, chimney), with
     `z0` above the gable beam. Otherwise the beam bends into a "smile".
   - **Raise the eave** by what the sag and the wall mouth take away (`z_e += sag * sin(pi * y_wall / W)`).
4. **Caricature overhangs:**
   - gable or upper floor jutting 15 to 20 cm on corbels (`taper` ~1.9);
   - beam heads passing the corners by 25 cm;
   - steep roof (40 degrees or more) with big eaves.
5. **Stylize the accessories too** (see "Stylized and minimal" in the style): each window, gate, railing, roof
   covering, lamp and plant *of the reference*, thickened, fewer, jutting, with marked chamfers. A house with bent
   walls but realistic accessories reads as "only the walls were stylized".
6. **Each piece sits crooked:**
   - post, window, door and beam with a random turn of 1 to 2 degrees;
   - lantern, sign and pot turned a few degrees;
   - the chimney with its own lean.
7. **The whole building leans at the end:** `w.lean` with 2 to 3 % of the height in x and an arc in y.
8. **Order:** build everything straight -> `profile` on the wall -> `bend_roof` on the roof and the wall (both calls,
   same `segments`) -> `lean` on everything -> `build` -> `buried.remove(obj)` -> count the triangles.
9. **Check from the front and the side** (elevation 0 to 2 degrees): no long perfectly vertical or horizontal line. If
   the side render looks like a technical drawing, profile, bend or lean is missing.

Common pitfalls (each one happened):
- **Pieces that touch with identical corners weld** into non-manifold vertices (`R.close` merges coincident vertices).
  Give stacked pieces 1 cm of difference (e.g. a window head 1 cm wider than its jambs; a wall slab that sinks 1 cm into
  its neighbor instead of ending exactly on its face).
- **Wall slabs on the same line** (a lower part and a lintel) with the same end extension coincide at the ends: vary 2 cm.
- **A hollow building** (shop interior seen through doors) = walls as slabs between points, floor and ceiling as convex
  polygons following any cut corner.
- **Two slabs meeting at the ridge weld** if a layer of both lands on the ridge line: start each slope's slab 2 cm past
  the ridge (`plate_roof` does).
- **Plates through a facade:** a facade or pediment that rises above the roof eats the first plates; keep them out with
  `ends` (the facade depth, ~0.6 m on a chapel front).
- **Plates floating:** sink them (`plate=(thickness, sink)`, sink ~half the thickness) and keep the tilt small (2-4°).

### 6. Check
- `R.check(bm)` (or `w.build`) must give **open 0, non_manifold 0, extra 0** (before `buried.remove`, which opens
  the hidden sides on purpose).
- Triangles within the budget (house 3-6 k, landmark up to ~10 k) after `buried.remove`; say the number.
- `M.compare(mine, ref, zs, cx_mine=0, cx_ref=2)`: table by height, `<--` marks differences over 1 cm. Goal: all
  within 1 cm, unless the user asked otherwise.
- `M.render("<folder>/<piece>-compare.png", target, distance, elevation, azimuth)`:
  - 85 mm lens and a far camera, no distortion;
  - both pieces side by side;
  - one full render and one close-up.
- **Open the PNG and look at it before showing it.** A cropped or too-far render is no good.

### 7. Show and iterate
- The user wants to see it finished: do the whole round (geometry + check + render) and only then show it.
- Render in the same 3 views as the reference (front, side, 3/4 or top), plus close-ups of the details that changed.
- Show what changed in each block (in cm), the PNG paths, the `check` result and the remaining difference.
- Leave the piece and the reference visible side by side in the viewport for the user to orbit.

### 8. Colors (after the shape is approved)
- `M.colors(ref)` lists the reference colors and where they are (mean height).
- Map them to the project palette if it has one; otherwise a toy palette that works:
  Wood `#F8A658`, DarkWood `#B36D45`, Iron `#4E4A66`, Stone `#7C7691`, Lamp `#FF6A1F` (glass that glows), Cream
  `#FFF1D6`, Sage `#91AD78`, Flower `#ED719F`, Gold `#FFD166`, Navy `#1B1F3A`.
- Set `f.material_index` per block: keep the faces each `bridge`/`stack` returns, or select by height band and normal.
  The recess backs come from `R.recess`.
- Few colors per piece (2 or 3), flat, no textures. Give a material its own name when the engine recolors by name and
  one piece must differ (e.g. each house with its own wall material).

### 9. Taking it to the game (only when the user asks)
- An approved piece goes into the project's generator files, following the project conventions. Without them:
  meters, base at z=0, front facing -Y, a clear object name prefix, flat shading.
- **Exporting is entering the game.** Do not export without being asked: polish live first.
- Update the project docs that list the generators and the art.

## Tutorial mode: teaching the user to model by hand

Short steps, one at a time, waiting for "done". Before explaining, check what the user did through the MCP: the mode,
what is selected and the floors. Seeing the user's selection helps:

```python
o = bpy.context.active_object; bm = bmesh.from_edit_mesh(o.data)
print(o.mode, tuple(bpy.context.tool_settings.mesh_select_mode), [tuple(round(c, 3) for c in o.matrix_world @ v.co) for v in bm.verts if v.select])
```

**Shortcuts** (mouse over the viewport):

| Shortcut | What it does |
|---|---|
| Shift+A -> Mesh -> Cube | Add a piece. The menu is at the top left, "Add". |
| Tab | Toggle object mode and edit mode. |
| 1 / 2 / 3 | Select vertex, edge or face. |
| G / S / R + axis + number | Move, scale or rotate precisely. E.g. `G Z 0.2 Enter`, `S Shift+Z 0.9` (scale without Z). |
| E | Extrude. |
| I | Inset: a frame inside the face. |
| Ctrl+R | Loop cut. |
| Right click -> Subdivide, then J | Split only one face: J joins the two vertices. |
| X -> Dissolve Vertices | Delete a vertex without opening a hole. |
| M -> At Center | Merge vertices. |
| N | Panel with the exact coordinates of the selection. |
| Numpad 1 / 3 / 7 | Front, side and top view. |
| Ctrl+A -> Scale | Apply scale. |

**Pitfalls seen in practice:**
- **Scale not applied:** Inset and Bevel come out crooked. Apply scale (Ctrl+A -> Scale) first.
- **Origin off the floor:** heights come out wrong. Use Object -> Set Origin, or build with the base at z=0.
- **Loop cut goes all around:** to split only one face, use Subdivide + J.
- **G without an axis escapes anywhere:** always G + axis + number.
- **Alt+Z** (x-ray) can open the NVIDIA overlay on some machines: use the x-ray button at the top right of the viewport.
- **The "Adjust Last Operation" box** (bottom left) disappears when you click elsewhere: adjust the number right away.
- **A modifier shows more geometry than the real mesh.** For this style, no modifiers.

When a manual step gets long or risky (a recess with straight walls, a curve with many floors), offer "I'll do this
step for you". Do it through the generator and explain what changed.

## Checklist before saying "done"
- [ ] Reference asked for and looked at (ideally 3 views); its defining traits listed and kept.
- [ ] Library pieces only where the reference shows them, adapted; no template copied into a new building.
- [ ] Reference next to the piece, locked, and measured (bounds, floors, sections).
- [ ] Generator script with numbers at the top; the piece is rebuilt from scratch on every change.
- [ ] No bevel; sharp corners or a single chamfer; recesses with straight walls; no extra vertex.
- [ ] Slightly crooked, at the end.
- [ ] Building: walls that flare (`profile` with floor and top, no waist), a light drawn roof (`plate_roof` + `bend_roof`
  with the same `segments` on everything that touches it, 2-3 ridge caps, trims in 2-3 pieces), pieces set crooked and
  the whole house leaning; front and side renders without long ruler lines.
- [ ] Light: arches 6 segments, circles 8, no slices across flat faces, `buried.remove` run, triangles within budget.
- [ ] Accessories stylized, not realistic: protruding chamfered frames, few thick bars, big plates, oversized
  lantern, big-leaf plants; no rows of thin repeated bits.
- [ ] `check` with open, non_manifold and extra = 0.
- [ ] `compare` within 1 cm (or the difference explained).
- [ ] Side-by-side render opened and looked at; PNG path in the answer.
- [ ] Nothing from the reference material in the product (names, comments, docs); export only when asked.
