---
name: roblox-cube
description: Roblox's own Cube generator (Studio MCP generate_scene, generate_mesh, generate_procedural_model; GenerationService) for environments, landscapes and scenery. Use before building or restyling any Roblox map, sky, island, hub, terrain dressing or prop set.
---

# Roblox Cube for environments

owner(2026-12-14): "[use Cube] for all the environment, landscape stuff. I'd be careful about using it for accessories like voxel. You might still want to make stuff like that by hand for voxels."

- **Use Cube for:** the map's landscape and terrain, sky, islands, rocks, clouds and distant buildings. owner(2026-12-14): "Cube might honestly be better at generating the actual map itself, like the landscape and terrain. Maybe not actually the assets".
- **Do not use it for stud-look assets** (stalls, props, anything meant to read brick by brick): build those as parts, see `roblox-voxel-forge`.
- **Make by hand:** voxel accessories and other voxel hero pieces (`roblox-voxel-forge`).

## How (checked in Studio on 14 Dec 2026)

Open the game's place, stay in Edit mode, call the Studio MCP tools:

| Tool | For | Seen |
|---|---|---|
| `generate_scene` (`textPrompt` or `images`, `boundingBoxPosition`, `boundingBoxSize`, `useMeshGen`) | a whole zone | 112 s for 20 meshes, 271 parts. Pass `async`, then `wait_job_finished` (45 s a call) |
| `generate_mesh` (`textPrompt`, `size`, `maxTriangles` up to 20000, `segmentation: "none"`) | one object | 52 to 64 s each |
| `generate_procedural_model` | a parametric part build | docs: 50 in 24 hours |

- Say what it is for, the palette, the style and what must stay clear ("a wide flying lane through the middle"). Give a reference image when there is one.
- The look comes from his saved references (owner, 2026-12-14: "reference the images"). Snipe for Animals frames (`projects/seal-an-anime/refs/snipe-for-animals/`): blocks with square studs everywhere, stepped terraces, bright saturated colour, string lights and glow. Nothing smooth.
- proposed(claude, 2026-12-14), from checking against those frames: every generated piece is compared side by side with the closest frame before it goes in. If it has rounded edges or no square studs, build it by hand (`roblox-voxel-forge`). One test of three passed: the tree came close; a stall and a cliff came out rounded and unstudded. Ground, cliffs and terraces are studded block parts. Whole-scene runs came out smooth, so do not use them for voxel games. Describe props in words: "stepped cubes, square studs, no smooth or rounded shapes".
- Do not hand Cube a game screenshot as `hintImage`: it came out mangled in 6 of 6 tries. A clean single-object picture is untested.
- The size you ask for is only approximate: scale the model after generating.
- Textures arrive after the mesh. Wait about 45 s before judging a screenshot.
- Anchor everything, check part and triangle counts on a phone, and judge it in real play beside the reference (`playbook/workflows/03-qa-and-playtest.md` rule 37).
- Cost and limits: Roblox's forum says mesh generation is free and rate limited per minute (read 14 Dec; not confirmed by a current docs page). Stop if Studio ever asks for Robux.
- Ownership: in a local place file the assets belonged to the user account, not the group. For a group game, generate inside that game's own place and check the meshes load in a published test before relying on them (not yet checked).

Docs: <https://create.roblox.com/docs/parts/model-generation>, <https://create.roblox.com/docs/assistant/guide>, <https://create.roblox.com/docs/studio/mcp>
