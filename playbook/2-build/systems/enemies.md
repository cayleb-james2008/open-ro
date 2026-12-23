# Enemies

**Open this when** something chases, guards or hunts.
**Done when** a stranger knows why they were hit, gets away when they react, and ten enemies run for five minutes without getting stuck.

## Look at

- **99 Nights in the Forest:** friends build a camp, every day is counted.
- **DOORS:** "use each death as a lesson". So every danger makes sense.
- **Evade:** how well you move decides if you survive.

## The server makes sure

- One list holds them all: kind, [body](../characters.md), health, home and whom they follow.
- It notices only whom it sees, follows, stands still to warn, and hits only who is still in reach.
- When it loses you, it stops, looks around for three seconds and goes home.
- Too far from home, it turns back, healthy again.
- Whoever just arrived is safe: `SpawnLocation.Duration = 3`.

**In the save:** only what they dropped.

## Build it

```lua
-- Warn, wait, measure again. Whoever stepped back in time, or behind a wall, is not hit.
local function strike(enemy, session)
	local kind = GameConfig.enemies[enemy.kind]
	enemy.readyAt, enemy.still = core.now() + kind.every, core.now() + kind.warning -- its next hit, its next step
	core.tellAll("windup", { model = enemy.model, kind = enemy.kind })
	task.delay(kind.warning, function()
		local character = session.player.Character
		local humanoid = character and character:FindFirstChildOfClass("Humanoid")
		if not humanoid or enemy.health <= 0 or not enemy.model.Parent then
			return -- somebody left, died or vanished in the meantime
		end
		local from = enemy.model:GetPivot().Position
		local way = character:GetPivot().Position - from
		local flat = (way * Vector3.new(1, 0, 1)).Magnitude -- over the ground: a jump does not save anybody, a roof does
		if flat <= kind.reach and math.abs(way.Y) < 10 and not workspace:Raycast(from, way, onlyTheMap) then
			humanoid:TakeDamage(kind.damage)
		end
	end)
end
```

Its health is in your list, not in the `Humanoid`. So whatever hurts one asks the list, here in the same file:

```lua
-- A swing asks here. `reached(part)` says whether that body is in front of the weapon: see fighting.md.
function Enemies.hit(session, damage, reached)
	for index = #list, 1, -1 do
		local enemy = list[index]
		if enemy.health > 0 and reached(enemy.model.PrimaryPart) then
			enemy.health -= damage
			if enemy.health <= 0 then
				table.remove(list, index)
				enemy.model:Destroy()
				core.fire("beaten", session, enemy.kind) -- rewards and tasks listen to this
			end
		end
	end
end
```

- **Think** in `tick`, each every 0.2 seconds.
- **See** with the same ray. `onlyTheMap` is a `RaycastParams` with `IncludeInstances = { workspace.Map }`.
- **Walk** with `humanoid:MoveTo(place)`. It [gives up after 8 seconds](https://create.roblox.com/docs/reference/engine/classes/Humanoid#MoveTo), so repeat it. With a wall on its way home, ask `PathfindingService`, in a `task.spawn`, at most 8 times a second.
- **`root:SetNetworkOwner(nil)`,** or [a player's device moves it](https://create.roblox.com/docs/physics/network-ownership).
- **At night,** `core.look.set("night", 8)`, they appear 60 studs from everybody. By day they vanish.

On `windup` every device shows it: the enemy [leans back](../animation.md), the ground in its reach turns red.

## Numbers to start with

Speed 12, because [a player has 16](https://create.roblox.com/docs/reference/engine/classes/Humanoid#WalkSpeed). Notices you at 45 studs, hits at 6, every 1.2 seconds, after 0.8 seconds of warning. Three hits beat it, five of its hits beat you. Turns back 90 studs from home. Eight in the first night, then a tenth more each, rounded up.

## What goes wrong

- **Hiding is no use.** They see through walls, or walk to where they saw you last. Let them stop.
- **It dies at once.** [Roblox wants](https://create.roblox.com/docs/reference/engine/classes/Humanoid) a `HumanoidRootPart`, and a `Head` fixed to an `UpperTorso`, with `RigType` R15. `HipHeight` is the gap under its root.
- **One hangs on a corner.** It wants to walk and gets nowhere for two seconds: jump. Still stuck: go home.
- **All think at once,** and the game stutters. Give each its own time.
- **The last blow takes the reward,** so friends steal. Pay everybody who did a twentieth of the damage, once.

## Test it

- Stand still: one hit every 1.2 seconds. Step back in time, stand behind a wall or on the roof: none. Jump: hit.
- Far from home: it turns back, healthy.
- Two last blows together: one reward each. Who hardly helped: none.
- Whom it follows leaves or dies: it goes home.
- Night two brings more, day brings none.
- In Studio: it walks around a house.
