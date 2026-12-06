---
name: forma-modeling
description: Build blocky Roblox props, pets, creatures and capsules as code with Forma (fast, free, verified watertight) through mesh_generate. Use before making any simple 3D model when Blender or Tripo is slow, missing or overkill.
---

# Forma modeling

Forma turns a few lines of code into a checked 3D model in milliseconds. Use it for chunky, brick-style things: block animals, pets, eggs and capsules, crates, rocks, signs, stalls, fences, simple buildings. Use Tripo or the hero-forge flow for detailed organic characters.

## Call it

`mesh_generate {"name": "fox_pet", "forma": "<script>"}`

It saves `assets/meshes/<name>.glb`, `.obj` (both Y-up) and a 4-view `.png` preview, adds a manifest entry (stud size, triangle count), and returns Forma's report. It needs Node (`npx`) or a `forma-3d` program on PATH. If it is missing, fall back to `parts` or `script` (Blender).

## Rules of the language (Z-up, one unit = one stud)

- Statements: `name = shape | step | step`. The LAST line is the finished model; helper parts above it are fine and are not exported.
- Shapes: `box(x,y,z)`, `cyl(r,h)`, `cone(r0,r1,h)`, `sphere(r)`, `torus(R,r)`, `pipe(ro,ri,h)`, `extrude2d`, `revolve`, `loft`.
- Steps: `move(x,y,z)`, `rot(rx,ry,rz)`, `scale(..)`, `mirror(x)`, `bevel(vertical|top_rim|all, w)`, `add(part, at=[(x,y,z),...])`, `cut(part, at=..)`, `intersect`, `shell(t)`, `subsurf(1)`, `pattern_linear`, `pattern_radial`, `decimate(ratio=0.5)`.
- Colour each part: `mat("fur", color=(r,g,b), roughness=0.8)` with r,g,b from 0 to 1. Several materials in one model are kept.
- Part centred on the origin until moved: for a part sitting on the ground, `move` it up by half its height.
- Overlap joined parts by about 0.02 so they fuse. Cutters must be taller than what they cut. Bevel before shell. Batch repeats with one `at=[...]`.
- `load()` is refused.

## Example (a block fox pet, passes strict, 332 faces)

```
body = box(1.6,1.0,0.8) | bevel(vertical,0.1) | move(0,0,0.9) | mat("fur", color=(0.95,0.62,0.28), roughness=0.8)
head = box(0.8,0.8,0.8) | bevel(all,0.08) | move(1.0,0,1.5) | mat("fur", color=(0.98,0.68,0.34), roughness=0.8)
snout = box(0.34,0.5,0.3) | move(1.5,0,1.35) | mat("snout", color=(1.0,0.88,0.75), roughness=0.8)
ears = box(0.16,0.2,0.3) | mat("ear", color=(0.75,0.4,0.18), roughness=0.8)
legs = box(0.3,0.3,0.6) | mat("paw", color=(0.75,0.4,0.18), roughness=0.8)
tail = box(0.5,0.18,0.18) | move(-0.95,0,1.2) | mat("fur", color=(0.98,0.68,0.34), roughness=0.8)
pet = body | add(head) | add(snout) | add(tail) | add(ears, at=[(0.9,-0.28,2.0),(0.9,0.28,2.0)]) | add(legs, at=[(-0.55,-0.3,0.3),(-0.55,0.3,0.3),(0.55,-0.3,0.3),(0.55,0.3,0.3)])
pet
```

## Rocks and organic shapes

A plain `sphere` looks like a smooth blob, so never use it alone for a rock. Faceted stone reads right in a stylized game: intersect a box with two or three rotated copies of itself, then bevel the edges lightly.

```
a = box(2.2,1.9,1.5)
b = box(2.2,1.9,1.5) | rot(25,18,35)
c = box(2.3,2.0,1.6) | rot(-15,30,70)
rock = a | intersect(b) | intersect(c) | bevel(all,0.06) | move(0,0,0.7) | mat("stone", color=(0.5,0.52,0.58), roughness=0.95)
gem = cyl(0.22,0.9,segs=6) | rot(0,20,0) | mat("crystal", color=(0.5,0.9,1.0), roughness=0.15)
ore = rock | add(gem, at=[(0.3,0.1,1.35)])
ore
```

- Change the three rotations and sizes to get a different boulder each time (a free way to make many varied rocks).
- Crystals and gems: hexagon `cyl(r,h,segs=6)`, tilted with `rot`, set into the top so they overlap the stone.
- Rubble and crushed pieces: build one chunk, `scale(0.55,0.55,0.55)` smaller copies, and `add(small, at=[...])` them around a bigger chunk. Keep pieces touching or overlapping by about 0.02, and rest them on the ground (z = half their height).
- Rounded things (eggs, capsules, pebbles): `sphere(r) | scale(1,1,1.25)`, with a coloured band (`cyl`) and a cap (`cone`).
- Animals and creatures: boxes with `bevel(all,0.08)`, ears and tail as small boxes, four legs in one `add(..., at=[...])`.
- Judge the preview, not the report: if the shape still reads as a blob or a plain cube, add facets, a second material, or a small detail on top before moving on.

## Loop (verify, do not guess)

1. Draft the script from the reference picture (see `reference-first-craft`).
2. Call `mesh_generate`. A refusal says "not watertight" or why: fix the script and call again. Never ship a refused model.
3. Open the returned `preview_path` with `project_inspect_image`. Compare to the reference: proportions, stance, colours, missing details (eyes, mouth, ears, tail). List gaps, fix, repeat. Two or three passes is normal.
4. Check `tris` (limit 20,000) and `size` are right for the game (pets 2 to 4 studs, props 3 to 12).
5. Only then import and upload through the normal asset flow.

## Licence

Forma is GPL-3.0. Open-Ro only runs it as a separate program and never bundles it. The models it makes are the player's own.
