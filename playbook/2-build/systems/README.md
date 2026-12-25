# Systems

**Open this when** the game needs a bigger building block: rounds, enemies, fighting, pets, items, land, obstacles, towers, tasks, NPCs, or top lists.
**Done when** it works for one player and for two, passes bad-input tests, and looks right on a phone screen.

Build each system on top of the [starter](../../../starter/README.md).

| You need | Guide |
| --- | --- |
| Rounds, maps, votes, winners | [Rounds](rounds.md) |
| Hazards, moving parts, checkpoints, timers | [Obstacles](obstacles.md) |
| Personal plots, machines, offline growth | [Land](land.md) |
| Enemies, chasing, melee/PvP combat | [Combat and enemies](combat-and-enemies.md) |
| Towers and enemies on a path | [Towers](towers.md) |
| Bags, tools, drops, pets, eggs | [Inventory and pets](inventory-and-pets.md) |
| Daily tasks, goals, codes, NPC dialogue | [Quests and NPCs](quests-and-npcs.md) |
| Global leaderboards | [Top lists](top-lists.md) |

## Standard pattern

1. **One-line rule** in `notes.md`. Two sentences = two systems.
2. **Config** in `src/shared/GameConfig.luau` (public; keep codes/secrets in `src/server/Game`).
3. **Server module** in `src/server/Game/<Name>.luau` registered in `init.luau` with `core.use(...)`.
4. **Failing test first** in `tests/<name>.spec.luau` (`./ro check --test <name>`).
5. **Client view** in `src/client/Game` listening to `core.onView` / `core.tell` and sending `core.ask`.
6. **Juice & phone check:** [effects](../effects.md), [assets and motion](../assets-and-motion.md), [UI](../ui.md).
7. **Playtest:** `./ro play` and `./ro play --players 2`.

```lua
-- Minimal server system pattern (src/server/Game/Chest.luau)
local GameConfig = require(game:GetService("ReplicatedStorage").Shared.GameConfig)
local Chest = {}

function Chest.start(core)
	local about, box = GameConfig.chest, workspace.Map.Chest
	local function open(session)
		if not core.near(session, box, about.reach) then return false end
		if core.time() < session.save.chestAt + about.every then return false, "Come back later." end
		session.save.chestAt = core.time() -- mark first, grant second
		session.save.coins += about.reward
		core.fire("earned", session, "coins", about.reward, "chest")
		core.changed(session)
		return true
	end
	core.use("chest", {
		requests = { openChest = { args = {}, every = 0.5, run = open } },
		view = function(session) return { readyAt = session.save.chestAt + about.every } end,
	})
end

return Chest
```

## Core API quick map

| Need | Call |
| --- | --- |
| Client request | `requests` (`args`, `every`, `run`) / `core.ask(...)` |
| Replicated state | `view` + `core.changed(session)` / `core.onView` |
| One-shot event | `core.tell` / `core.tellAll` |
| Distance check | `core.near(session, place, reach)` |
| Timers | `tick` (10 Hz, never yield inside), `core.now()` (temp), `core.time()` (saved) |
| Cross-system events | `core.fire(...)` / `core.on(...)` |
| Players | `core.each(fn)` / `core.on("joined", fn)` |

## Universal traps

- **Yielding inside `tick`** freezes every system — spawn async work in `task.spawn`.
- **Uncaught error** kills a loop forever — wrap fallible work in `pcall`, `warn`, continue.
- **Trusting `Touched` or `ProximityPrompt`** — exploiters fire both from anywhere; always check `core.near`.
- **Double payouts** — mark taken/deduct price **before** granting.
- **Moving on `CharacterAdded`** — Roblox repositions briefly after spawn; re-check for ~0.5s.
- **Mocking new Roblox APIs in tests:** Add stubs to `tests/World.luau`, `tests/standins/Device.luau`, or `tests/standins/Globals.luau`. Physics does not run in unit tests — verify movement in Studio.
