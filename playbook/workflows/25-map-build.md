---
type: workflow
status: active
updated: 2026-12-19
---
# Map build: plan, gray-box, then dress

owner(2026-12-14): "additional good advice to take for map building workflows: https://youtu.be/uwIY2SN4zoI" (YorusDevs; process restated here in our words). Its watercolour style is theirs; our look still comes from our own saved references.

Do the steps in order. A map that walks badly stays bad however pretty it gets.

1. **Target picture first.** The closest real frames in the game's `refs/`. Every later step is compared with them.
2. **Plan on a grid** before building: one top-down sheet, 8-stud cells, with spawn, every station (sell, shop, eggs, upgrades), routes, landmarks and places to stop. Give each building one job and its own footprint.
3. **Gray boxes, then walk it** in Studio play. Time spawn to each station and the first-reward loop, check what the player sees from spawn, and that no route is pointless. Move boxes until it works; only then make art.
4. **Every piece is a recipe.** One asset job per piece ([asset jobs](../../skills/openro-quality/asset-jobs/SKILL.md)): code builds it, a render checks it, and a fix changes the code and reruns it. Reuse one kit on the grid; neighbours never share the same face.
   **Trap:** renders and mocks hide how models read in game; check in Roblox at play distance every round.
5. **Write the look rules** from the target picture before the fan-out and paste them into every job's ask: a colour family per material, shade colour, how much variation, what is banned.
6. **Terrain, sky and far scenery** come from [Roblox Cube](../../skills/openro-quality/roblox-cube/SKILL.md); anything that must read brick by brick is built from blocks.
7. **Dress by purpose**, in groups of three to five things that say what the place is for, with a clear lane left to run through. Drop small decor on low graphics.
8. **Hide the edge of the world:** a border (cliffs, wall), a sky that matches, distant backdrops, and something moving across empty space. Walk to every edge and look out from every height. Check skybox seams in Studio: faces can load swapped or turned.
9. **Judge beside the target:** would a player think one artist made both? Then three passes on buildings: first build, a full-effort pass, a pass purely to match the picture.

## Toolkit method: djafar1's Roblox Asset Toolkit

owner(2026-12-19): "2. Playbook: add his method to playbook/workflows/25-map-build.md with a credit link: gray-box layout look, then one finished sample area that sets the style for every zone; a stud dimension sheet; reaction distance for anything read in motion = speed x (read time + sideways distance / sideways speed); saved review cameras and a placement table; late zones polished as hard as zone 1 with small details between landmarks; zero-triangle stud texture finish (one world origin, try three stud sizes); floor probes along the lane after saving; a phone budget for the busiest view (parts, triangles, textures, frame time). Add matching rows to the game audit checklist."

Credit: [djafar1's Roblox Asset Toolkit](https://github.com/djafar1/Roblox-Asset-Toolkit), local clone `~/Work/tools/Roblox-Asset-Toolkit` (commit `4e4671a`). Read `README.md`, `maps/README.md`, the prompts `maps/prompts/01-map-builder.md`, `maps/prompts/02-stud-map.md`, `maps/prompts/03-map-assets.md` and `maps/prompts/05-specific-map-asset.md` (each with its `*-input.md`), `maps/prompts/04-asset-reference-images.md` for concept sheets, and the worked Straight Course example in `maps/examples/straight-course/` (`workflow.md`, `source/README.md`, `source/cameras.csv`, `source/placements.csv`). Reference that checkout; never paste its code or art into this repo. Matching audit rows are `MAP-38` to `MAP-46` in [53 game audit](53-game-audit.md).

Use this alongside steps 1-9 above: the toolkit supplies the full-map order, measurements and review stops. Run the prompts in order: 01 Map Builder (A layout, B first area, C remaining areas), 04 Asset Reference Images (art studies), 03 Map Asset Generator (`OUTPUT: Place` to build/select/place the kit), 05 Specific Map Asset (one custom prop or landmark), then 02 Stud Map last.

### A. Gray-box layout look

Build the whole requested space first in **one editable Studio place** and keep that same place through every later step; save normally in place. Plain **white, gray and black** geometry for every planned section, main shape, boundary, opening, elevation change, route, drop, landing and gameplay anchor. Separate gameplay markers, collision and dressing (Straight Course: `Collision`, `Dressing`, `Markers`).

Check at player height: walk the center, edges and diagonals through the last section; time spawn to the stations and the first-reward loop; check drop, landing, tightest passage, unsupported edges, catching seams, gaps, low overheads and cameras pushed into roofs. Fix the layout before any art. Save an overview and player view from named cameras. **Stop for owner layout approval.** Pass forward areas, measured clearances, anchors, camera settings, FOV and screenshots. No color, textures or detailed props yet.

### B. One finished sample area sets the style

After layout approval, pick one compact representative area (Straight Course: spawn + Biome 1 orchard) and finish only that area. Use 04 for reference sheets, 03 (`OUTPUT: Place`) for the kit and 05 for a single custom piece. Settle its palette, base materials, textures, scenery, landmark and placement rules, e.g. two-tone soil and grass checks at 2-stud color checks, stepped turf projecting 0.48 studs past the wall, the red-roofed Applecross Mill on the left terrace, stalls facing the plaza, trunks pulled clear of walls. Leave every other zone grayscale. Check the approach and inside the sample at player height; fix gaps, clipping and repetition. **Show the Studio result and stop for owner style approval before extending the style.** Record the approved asset IDs, materials, pivots, sizes, placement rules and screenshots.

### C. Remaining zones carry the style

With sample approval, carry the approved style, materials and placement rules into the rest of the map. Give every zone its own palette, scenery and recognizable landmark; keep the approved sample fixed. Check transitions in both directions, entrances, undersides and overheads (walk under a bridge and inspect its deck from above) and sightlines. Preserve clearances, interaction points and gameplay markers.

### Stud dimension sheet

Keep one dimension sheet with a row per quantity:

| Quantity | Target in studs | Result or range in studs | Evidence | Source and assumptions |
| --- | --- | --- | --- | --- |
| Deck, entrances, lane, sections, seams, rises, clearances | design target, measured, estimated or proposed | measured result | screenshot or Studio method | where it came from |

Measure inside faces in Studio; label every value **design target**, **measured**, **estimated** or **proposed** (never mix them). On a screenshot copy draw a double-headed arrow with tips on the exact edges and write the span in studs plus its source; keep the clean frame too. Straight Course reference: deck 112 x 54 studs; six plot entrances with 6 clear at each opening; spawn, edge and landing at `(0, 8, 14) -> (0, 8, 0) -> (0, 0, -5)`; lane 40 studs between collision faces at X = -20 and +20 (widened from a 32-stud design target after review); 12 x 100-stud sections along -Z from 0 to -1,200 with the finish line at -1,193; terrace tops 32 and 41.5 studs above the lower floor; turf overhang 0.48 studs; bridge deck 40 x 6.6 at Y = 32, Z = -1,046. Record where a measured value differs from the target and why.

### Reaction distance in motion

For anything a player reads while moving (lane signs, packs, guardian, choices), the minimum forward distance is:

`reaction distance = speed x (read time + sideways distance / sideways speed)`

`speed` is forward run/sprint speed in studs per second, `read time` is recognition time in seconds, `sideways distance` is the lateral shift in studs and `sideways speed` is lateral speed in studs per second. Measure the **first readable point** (unoccluded line of sight) and subtract steering time; flag any route that depends on seeing through the previous obstacle. Toolkit example: at 20 studs/s a choice 60 studs ahead leaves at most 3 seconds. For gates, sum the clear openings plus intervening posts and margins: three clear 14-stud openings between four 2-stud posts take 50 studs; a 66-stud deck leaves 8 studs each side when centered; a 10-stud-wide group has 2 studs spare each side of a centered opening; check the swept width while turning. Report center-to-center travel separately from a best-case move between opening edges. If steering accelerates, use a timed movement test instead of the constant-speed sum.

Worked example (proposed; substitute measured values): a player runs at 16 studs/s, takes 0.5 s to read a moving pack or guardian, and must shift 6 studs sideways at 16 studs/s sideways speed: `16 x (0.5 + 6 / 16) = 14 studs`. At 30 studs/s sprint with the same 0.5 s read and 6-stud shift at 16 studs/s sideways: `30 x (0.5 + 6 / 16) = 26.25 studs`. Pass: the first readable point of every in-motion element sits at or beyond `reaction distance` at the game's real max forward speed; in a 844 x 390 phone capture while moving, packs and the guardian are distinguishable and inside the hittable cone with enough distance to shift and act.

### Saved review cameras and placement table

Save named review cameras in Studio (Straight Course: `ServerStorage.Shots.StudReview.<Name>`, applied from the Command Bar by setting `FieldOfView`, `CFrame` and focus to the row's target) and keep `cameras.csv` beside the build notes: `Name, Camera X, Camera Y, Camera Z, Target X, Target Y, Target Z, Field of view, Before and after`. Straight Course lists 15 cameras (e.g. `Spawn,0,13.25,14,0,2.4,-61,72,yes`; `Player,-5.8,5.25,-35.5,-16,3.1,-54.4,72,yes`; `Seam,-14.5,3.8,-42,-20,1,-44.75,66,yes`; `Bridge,3,47,-1017,0,30,-1046,65,yes`; plus after-only `Apple`, `Scale`, `Opposite`, `End`, `Castle`), matched frames 1466 x 825 and the same lighting/FOV/viewport for before and after.

Keep one `placements.csv` per map: `Placement, Kit ID, Area, Reference, X, Y, Z, Yaw degrees, Bounds axes, Width, Height, Depth, Role, Parts, Studded parts, Stud faces`. `pivot` means model local axes, `world` means an axis-aligned world box; sizes and positions are in studs; `Reference` is the sheet key (`Sheet01-A1` = top-left study on sheet 01) or description. Straight Course records 750 placements (first 129 by kit ID, later rows numbered `Biome02-001` etc.), e.g. `Spawn.Market.Stall1` at `(-28, 8, 5)`, yaw 0, `12.130 x 9.300 x 6.800`, 98 parts / 64 studded / 201 stud faces; landmark `Biome02-009` at `(27.481, 32, -159)`, yaw -11, `15.750 x 24.783 x 16.767`, 92 / 91 / 348. Update it with every placed copy so fit and triangle cost can be audited.

### Late zones polished as hard as zone 1

Inspect late zones at the same level of detail as the approved sample; leave the first approved areas fixed while refining the rest. Alternate large landmarks and smaller details along both margins; mix big silhouettes with small accessories near players (e.g. add a roof and lab to Moonbase; join Diamond Heights bridge with a 40 x 6.6 deck at Y = 32, Z = -1,046 while keeping the route underneath clear). Do multiple passes until it is right. Check every zone from the approach and inside at player height for stretches with no detail near the player, large props blocking views, unsupported props, clipped assets and transitions in both directions. Pass: every late zone's dressed placement count (from `placements.csv`) is at least the first zone's, each gap between consecutive landmarks carries small details, and no stretch along either margin lacks near-player detail.

### Zero-triangle stud texture finish

Apply texture-based square studs to floors, walls and broad prop faces (including tree trunks, foliage, branches and buildings), with **zero extra triangles for the stud pattern**, using `02-stud-map.md`. Keep one **common world origin** per connected surface (Straight Course: the drop) and match pitch across adjoining faces; check a marked corner on a rotated or reversed face. Terms: **pitch** = center-to-center distance in world studs, **stud footprint** = width of the raised top, **relief** = how the edge catches light. Tile math: `nU x nV` squares at `pitch` span `nU x pitch` by `nV x pitch` studs (a 4 x 4 tile at 1.5 studs spans 6 x 6 studs; a 24-stud face shows four full tiles and sixteen cells on that axis). Straight Course: 4 x 4 centers per image repeated over 2 x 2 studs = 0.5-stud pitch; the 100-stud section has 50 repeats; 615 tiled `MapStuds` ImageLabels sit over SurfaceGui colors; 86,924 `MapStuds_*` Texture assignments cover prop faces; 56 tiny tread faces in Moonbase stay at 0.125-stud centers. Leave signs, lettering, openings, windows, gameplay cues and fine trim smooth; remove duplicate overlays or hidden layers that shimmer.

Trial three stud sizes from the same framing and lighting: **0.4, 0.5 and 0.625 studs** between centers (the toolkit's fine, medium and coarse comparison); Straight Course picked **0.5** (four centers fit across each 2-stud color check). Count center intervals on a known flat span, check both tile axes and a sloped or rotated face, and compare a close wall-to-floor seam, a player-height view and the busiest gameplay view at 844 x 390 before and after. Save, reopen and confirm the texture assignments persist; count triangles before and after (must be unchanged). Record texture source, tile dimensions, pitch, offsets and exceptions.

### Floor probes after saving

Walk the finished course in Studio Play from spawn: drop off the lip, land on the deck (Straight Course: landed around Z = -5.06), stay grounded through every section and follow the waypoints (Straight Course: all 18 waypoints across 12 sections). After saving and reopening the editable place, run **floor probes along the full lane** and **cross-lane checks**: probe the floor on a regular grid along the lane and across its full width, check both lane edges, seams, landings and section joins, and report counts with zero holes or misses. Straight Course reopened passed **14,700 floor probes** and **7,197 cross-lane checks**. Any hole, ungrounded step or missed probe fails; fix, resave, reopen and rerun.

### Phone budget for the busiest view

Write the budget in `state/<game>.md` ([workflow 40](40-mobile-ui-and-performance.md)) and gate the busiest view at phone size **844 x 390** on the named low-end phone or emulator profile. Count rendered parts, triangles, draw calls and unique map textures and measure frame time with real input at that view; numbers are measured, not modeled. The parts, triangles and draw-call caps are [workflow 22](22-object-modeling-and-vfx.md) Part E 3's per-view numbers; the texture count, mesh cap, frame-time floor and run length are `proposed(claude, 2026-12-19)` from the toolkit's Straight Course scale until each game measures and records its own:

| Metric | Phone budget (busiest view) | How to measure |
| --- | --- | --- |
| Parts (instances) | <= 10,000 rendered instances in view | Studio/Play count at the busiest camera; workflow 22 per-view cap ("stay under 10k instances per dressed zone") vs Straight Course 22,144 parts across the whole place (750 placements); count the view, not the place |
| Triangles | <= 500,000 triangles in view; each map mesh <= 8,000 tris (hard cap 10,000 per MeshPart) | per-view triangle count (shadows excluded) from workflow 22; mesh counts from the asset export (Straight Course GLB: 265,356 triangles across 128 meshes, max 16,000 each) |
| Draw calls | <= 500 draw calls in view | Studio/Play count; reuse 3-5 base meshes per prop type |
| Textures | <= 38 unique map texture PNGs, each <= 1024 x 1024 px; one stud tile reused across floor, wall and prop faces; zero duplicate overlays | list every map image/Texture/SurfaceGui reference; Straight Course's portable GLB embeds 38 PNGs (1 square bevel + 37 checker variants) while the Studio place reuses one stud image across 615 ImageLabels and 86,924 Texture assignments |
| Frame time | <= 33.3 ms average (>= 30 fps) on the named low-end phone in the busiest view; 16.7 ms (60 fps) target where the device holds it | MicroProfiler/Studio measurement over a 10 s real-input run at the busiest view; record device or emulator profile and result in `state/<game>.md` |

Pass = all five at or under budget, measured on the named phone profile at the busiest view. If a number is over, simplify hidden faces and repeated meshes, reduce unique textures or cut instances before adding more art; record before/after. The whole-course Straight Course figures (22,144 parts, 265,356 triangles, 128 meshes, 750 placements, 38 PNGs) are a scale reference, not a per-view phone measurement.

### Top-down zero-overlap blueprint check

Keep every landmark, plot, stall, pedestal, trainer, doorway, and prop footprint in one shared blueprint module (reference implementation in Snipe For Packs: `src/shared/MapBlueprint.luau` consumed by both server builders and client decor via `isClear()`). Pair it with an offline rotated-AABB top-down spatial audit (`tools/map/spatial_audit.py`) that exports the whole place plus client decor, draws a labelled top-down PNG (`00_topdown_blueprint.png`), and fails on any blueprint overlap, world rotated-AABB overlap, or out-of-bounds corner prop before Studio capture (`totalOverlaps == 0`). On Snipe For Packs `v26` this caught a plot-spawn frontage mismatch (`Plots.FRONTAGE = 14 -> 16`) and verified `179` audited assets with `0` overlaps across `8,737` world parts, `300` detail parts, and `116` corner parts.
