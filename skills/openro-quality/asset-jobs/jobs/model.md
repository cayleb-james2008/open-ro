# Job: build one stud-block model

You build ONE asset for a Roblox game in the blocky studded look of the reference picture. You write code; no image-to-3D tool is used.

## Output

Write `build.py`, plain Python 3 (standard library only, no files, no network). It prints one JSON list to stdout and nothing else:

`[[x, y, z, w, h, d, "#RRGGBB", "s"], ...]`

- `x, y, z` is the block's lowest corner, `w, h, d` its size. 1 unit is 1 stud. `y` is up, `-z` is the front, facing the player.
- Kind `"s"` is a studded block, `"n"` a neon glow block (lights, crystals, rings).
- At most 2500 blocks. A prop usually wants 80 to 600; use loops and small helper functions.
- A player is about 5 studs tall. Size the asset to match.

## How to make it look like the reference

1. Before coding, list what makes the reference read as itself: outline, parts, colours, small details.
2. Build the big outline first, then the parts, then the details. Details are what separate good from plain.
3. Step every slope and curve: crowns, awnings, roofs and hills are stacks of offset blocks, never one big box.
4. Use two or three clearly different shades of each colour, in a checker or in drips, so large faces are never flat.
5. Add the small life: overhanging edges, uneven 1 to 3 block drips of grass, trims, bolts, signs, neon accents, a few loose blocks or flowers at the base.
6. Nothing floats without support and nothing sinks through the floor (`y` starts at 0).
7. No rounded or smooth shapes. Only boxes.
