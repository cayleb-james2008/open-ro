# Asset Forge v1.41.0 — agent-native parts workflow

## Character lane (default)
A full character mesh is NOT produced. From an approved 3-view sheet,
`POST /api/projects/:slug/assets/forge/blueprint` emits `blueprint.json`:
one record per part (head, hair, torso/shirt, pants, shoes, accessory_N) with
plain name, target shape, palette colour, stud dimensions, pivot/attachment,
its isolated eye-level hero prompt and the matching crop of the reference sheet.
Each part becomes its own Roblox MeshPart with its own `rbxassetid://` entry.
Base silhouette: classic chunky R6 with a slight cuboid bevel, vibrant colours,
no text/logos.

## Prop / terrain lane
ML image-to-3D is disabled as the default: it produced unreadable slabs on this
host. Instead, an agent rebuilds solid geometry in headless Blender directly
from the approved sheet: palette/silhouette to beveled prisms for props, a solid
heightmap volume for terrain, then `parts` split into separate MeshParts, 8-angle
turntable `qc` and `approve`. A part that fails QC returns a ready-to-run
individual regeneration prompt on the public board; nothing is silently
approved.

## Reference fidelity / twist
Named real-world IP and named memes are NEVER skewed or renamed: Luffy stays
Luffy, Pepe stays Pepe. A deterministic small original twist is allowed ONLY for
generic/original props, terrain, screens and unnamed characters with no
protected reference.

## Packaged workflow
The workflow ships as the pre-installed OpenRO Library pack
`character-parts-forge` in `src/library.rs`, so any agent can load it on demand
from `GET /api/library`. The human delegates in chat and watches the public
Swarm board; no frontend editing is a prerequisite.

## Observed 2026-11-28
- Six showcase sheets (Giga Chad, Pepe, Jupiter incident, Are Ya Winning Son,
  STONKS kiosk, Meme Pack arch) generated and visually approved.
- Full-body Giga Chad TripoSR reconstruction was REJECTED by QC:
  3996 tris, bevel 0.5174, but hull/aabb 0.3142 and an unreadable lying slab in
  the 8-angle contact sheet. This is why characters now use blueprints.
- Two dedicated 3/4 prop hero renders were generated and visually approved for
  the prop reconstruction lane.
