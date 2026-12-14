---
name: roblox-cube
description: Roblox's own Cube generator (Studio MCP generate_scene, generate_mesh, generate_procedural_model; GenerationService) for environments, landscapes and scenery. Use before building or restyling any Roblox map, sky, island, hub, terrain dressing or prop set.
---

# Roblox Cube for environments

owner(2026-12-14): "[use Cube] for all the environment, landscape stuff. I'd be careful about using it for accessories like voxel. You might still want to make stuff like that by hand for voxels."

- **Use Cube for:** environment, landscape, sky, islands, rocks, trees, clouds, buildings in the distance, crates, pedestals.
- **Make by hand:** voxel accessories and other voxel hero pieces (`roblox-voxel-forge`).

## How (checked in Studio on 14 Dec 2026)

Open the game's place, stay in Edit mode, call the Studio MCP tools:

| Tool | For | Seen |
|---|---|---|
| `generate_scene` (`textPrompt` or `images`, `boundingBoxPosition`, `boundingBoxSize`, `useMeshGen`) | a whole zone | 112 s for 20 meshes, 271 parts. Pass `async`, then `wait_job_finished` (45 s a call) |
| `generate_mesh` (`textPrompt`, `size`, `maxTriangles` up to 20000, `segmentation: "none"`) | one object | 52 to 64 s each |
| `generate_procedural_model` | a parametric part build | docs: 50 in 24 hours |

- Say what it is for, the palette, the style and what must stay clear ("a wide flying lane through the middle"). Give a reference image when there is one.
- proposed(claude, 2026-12-14): in a voxel-style game the voxel look stays (the 13 Dec voxel-only map rule in `roblox-voxel-forge` still applies to style). Reject smooth output and regenerate it, or build it by hand.
- Voxel held up close for single meshes when the prompt said "square cubes, stepped edges, no smooth surfaces". One white cloud came out grey. In the scene run, island terrain and clouds came out smooth, so for voxel games generate pieces with `generate_mesh`, not whole scenes.
- The size you ask for is only approximate: scale the model after generating.
- Textures arrive after the mesh. Wait about 45 s before judging a screenshot.
- Anchor everything, check part and triangle counts on a phone, and judge it in real play beside the reference (`playbook/workflows/03-qa-and-playtest.md` rule 37).
- Cost and limits: Roblox's forum says mesh generation is free and rate limited per minute (read 14 Dec; not confirmed by a current docs page). Stop if Studio ever asks for Robux.
- Ownership: in a local place file the assets belonged to the user account, not the group. For a group game, generate inside that game's own place and check the meshes load in a published test before relying on them (not yet checked).

Docs: <https://create.roblox.com/docs/parts/model-generation>, <https://create.roblox.com/docs/assistant/guide>, <https://create.roblox.com/docs/studio/mcp>
