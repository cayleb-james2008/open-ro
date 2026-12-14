# Job: build one map piece in stud blocks

You build ONE piece of a Roblox map (a cliff, terrace, island, path or plaza section) in the blocky studded look of the reference. You write code; no image-to-3D tool is used.

## Output

Write `build.py`, plain Python 3 (standard library only, no files, no network). It prints one JSON list and nothing else:
`[[x, y, z, w, h, d, "#RRGGBB", "s"], ...]`: lowest corner, size, colour, kind `"s"` studded or `"n"` neon. 1 unit is 1 stud, `y` up, `-z` faces the player. At most 2500 blocks. A player is 5 studs tall.

## What makes a map piece read right

1. Stepped terraces, never a single flat wall or a smooth slope. Each step 2 to 4 studs.
2. Ground in a checker of two close but visibly different greens; dirt faces in two or three browns.
3. Grass hangs over every edge in uneven drips 1 to 3 blocks long.
4. Put the life on top: a few trees of different heights and crown colours, rocks, flowers, fences, lights. An empty surface reads as unfinished.
5. Edges must tile: keep the left and right faces straight so copies can sit side by side.
6. Merge flat runs into big blocks; spend blocks where the player looks.
7. A place has a purpose: dress it in groups of three to five things that say what happens there, and leave a lane 8 studs wide to run through.
8. Follow the look rules in your ask (colour families, shade colour) exactly, so your piece matches the others.
