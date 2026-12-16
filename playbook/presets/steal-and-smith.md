---
type: preset
status: active
updated: 2026-12-15
---

# Steal and Smith production preset

Parked 16 Dec: he picked Snipe For Packs as the new game, so this one is harvested for parts, not launched. (Was active on 15 Dec; he also calls it "steal to smelt".) Target: `~/Work/projects/steal-and-smith`, spec `docs/GAME-SPEC.md`, state [steal-and-smith](../state/steal-and-smith.md). Read [PLAYBOOK.md](../PLAYBOOK.md), this preset, the spec and the state note first, and give all four to every worker.

## What the game is
A blacksmith loot game with the feel of the "Steal a ___" games. Steal ore past sleeping cave guardians, run it back over the safe line, forge gear in a two-step timing minigame, see the reveal, then place the piece on a stand for coins or equip it. A home conveyor feeds basic ore so nobody waits.

## Owner decisions
- owner(2026-12-14): "we're still aiming to emulate the same feel as the Steel games ... So don't sway off that for gameplay feel, but for the actual loop, yeah, you can start working with what I said."
- owner(2026-12-14), the loop: materials drop in and can be bought, a banner to spin, a conveyor to upgrade, a smithing minigame for helmet, chest plate, leggings and weapons, a cave to steal ore from, rarities where more and rarer ore gives a better piece.
- Voxel 3D for models, gear and map; anime gear is recognisably from its show, with original visible names (spec section 1).
- No player-versus-player base stealing; the steal is against guardians (spec, locked 14 Dec).
- Players keep the default Roblox walk, run, idle and jump ([30](../workflows/30-movement-feel.md)).
- owner(2026-12-15): the comparable bar should not copy a leader's colours; it keeps its own theme (`bar_contract.json` `ignore_palette: true`, [33](../workflows/33-comparable-bar-loop.md)).

## Reference games
Throw Food For Animals, Steal with Spider Arms, Melt & Steal an Egg, Break and Steal an Egg (teardown in the private vault, `references/feel/steal-and-smith/`). Copy their pace and layout ideas, never their art.

## Run it
- Checks: `bash tools/verify.sh`. Gates: `python3 scripts/factory.py gate steal-and-smith --full`.
- Studio: seat 2 (`playbook/games.json`). Panel: `python3 scripts/player_panel.py run steal-and-smith`.
- Place: private on the HarmonyGames group (ids in `games.json`). Making it public for the first time needs his yes; after that, tested updates follow [standing rules](../rules/standing-rules.md).

## Design notes to apply
[38 Core loop](../workflows/38-core-loop-design.md), [36 Server authority and saves](../workflows/36-server-authority-and-saves.md), [37 Monetization](../workflows/37-monetization.md), [39 Analytics and onboarding](../workflows/39-analytics-and-onboarding.md).
