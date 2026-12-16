---
type: preset
status: parked
updated: 2026-12-15
---

# Fly Anime into Space production preset (PARKED)

> **Parked 15 Dec.** owner(2026-12-15): "weve dropped seal an anime and fly an anime". Do not work on it unless he reopens it. Kept as a record.

Target: `~/Work/projects/fly-anime-into-space`. Read `~/Work/projects/open-ro/playbook/PLAYBOOK.md` and this preset before working on the game.

## What the game is

Co-op anime launch simulator inspired by *Throw An Egg Into Space* (`128516664027669`), where the player and their equipped anime partner train strength in the Power Dojo and launch straight up into stacked 3D space arenas (`Launch Valley` -> `Cloud Spire` -> `Stratosphere Ring` -> `Lunar Crater` -> `Nebula Void`) using a timing bar (`PERFECT x1.5 / GOOD x1.2 / NORMAL x1.0`) and 6-slot Gold vs Grey 1–6 Booster Seals (`gold` biased 4–6, `grey` biased 1–3) for partner mutations (`Normal x1` .. `Void Matter x40`), earning passive `$/s` in upgradable fenced player pens.

## Owner decisions carried forward & locked (2026-12-13)

- **100% Voxel-Only World & Models (`roblox-voxel-forge`):** Every prop, weight, booster, character kit, hub booth, shrine, tree, cliff, pen, and space landmark is stepped-voxel geometry (`scripts/voxel_forge_blender.py`, `0` `WedgePart`, `0` smooth `Cylinder`/`Ball`, `0` `WoodPlanks`/`Cobblestone`).
- **Bespoke 8-Piece Voxel UI Kit (`roblox-ui-kit-forge`):** Every UI panel, banner, card, button, HUD pill, progress bar, square rail tile, close `[X]`, and dice chip uses the bespoke stepped-voxel UI kit (`UiKitSlices.luau`, `0` bare generic `UICorner`/`UIStroke` placeholder boxes).
- **Characters & Naming:** Official beveled R6 body, 2D expression faces, 2D shirt/pants, Blender stepped-voxel head+back kits, original non-IP display names only (`./scripts/check_names.py`).
- **Studio Safety:** Zero live uploads, publishing, or spend without owner approval. Keep `EditableMesh` `{ FixedSize = true }` cache (`0` memory warnings).
