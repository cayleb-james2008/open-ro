---
type: workflow
status: active
updated: 2026-12-14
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
