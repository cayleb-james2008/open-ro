---
type: preset
status: parked
updated: 2026-12-15
---

# Seal an Anime production preset (PARKED)

> **Parked 15 Dec.** owner(2026-12-15): "weve dropped seal an anime and fly an anime". Do not work on it unless he reopens it. Kept as a record.

Target: `~/Work/projects/seal-an-anime`. Plan: `GAME-PLAN.md` (v5, pivoted 2026-12-12 from `snipe-for-anime-pixel`). Run state: `.loop/STATE.md` and `.loop/BAR.md`. Read `~/Work/projects/open-ro/playbook/PLAYBOOK.md`, this preset, and `GAME-PLAN.md` before working on this game.

## What the game is

Anime biome-capture simulator combining:
1. **Timing-Bar Seal Cube Throws** (*Throw Food For Animals* loop): train Aura Power at the hub Shrine, charge a timing bar at the canyon ledge, hit the green sweet spot (`PERFECT SEAL`) to hurl a Sealing Cube down a visible multi-biome checkerboard canyon.
2. **Sunken Canyon, 3-Beat Reveal, Fenced Pens & Signature Dodges** (*Snipe For Animals* north star, `refs/snipe-for-animals/01..09`): dice roll -> voxel cube burst (`[1 in N]`) -> sunburst unit reveal -> fenced plot pen passive `$/s` + offline cash + wooden upgrade signs (`FENCE`, `PEN SLOTS`).
3. **Guardian Direct-Seal Risk Runs** (*Steal An Egg* loop): train Speed on the treadmill, sprint into a Guardian-patrolled Shrine pocket to Direct-Seal a unit (`+1` bonus die) and race back across the yellow Safe Line before the AI Guardian tags you.

Pure **PvE** default, six players per server, Cash only, zones gated by Aura Power (`0 / 25 / 750`).

## Owner decisions carried forward & locked (2026-12-12)

- Official beveled **Blocky R15** body (`Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)` keeping blocky beveled parts, never sharp un-beveled boxes or rounded Action/Boy limbs), 2D expression faces (`idle, blink, happy, surprised, angry, hurt`), 2D shirt & pants, `roblox-voxel-forge` brick-textured Blender stepped-voxel head+back kits (`0.08`..`1.0` across all scales).
- **100% Voxel-Only Map:** `0` `WedgePart`, `0` smooth `Cylinder`/`Ball`, `0` non-voxel `WoodPlanks`/`Cobblestone` slabs — verified by `scripts/voxel_forge_blender.py audit-luau`.
- **8-Piece Bespoke Voxel UI Kit (`roblox-ui-kit-forge`):** All modals, banners, shop cards, buttons, pills, bars, square rail tiles, close `[X]`, and dice chips use stepped-voxel plates (`UiKitSlices.luau`) with `0` generic bare `UICorner`/`UIStroke` frames.
- Original display names only — zero real anime character names, nicknames, series, or move names in player-visible text (`bash .loop/verify names`).
- Visual layout & UI north star: `refs/snipe-for-animals/01..09`, Kenney CC0 kits (`assets/kenney/`), UI packs (`~/Work/assets/ui-packs/`). Skip $5 Whimsica kit.
- Pinterest pin image + URL recorded per generated visual; delete generated ChatGPT assets from cloud after download with receipt; safety scan every asset; Studio importer `"Upload to Roblox"` OFF unless authorized; zero live uploads/publish/spend without owner yes.
