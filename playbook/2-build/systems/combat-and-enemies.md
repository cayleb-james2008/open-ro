# Combat and enemies

**Open this when** players fight each other, enemies or dummies, or when creatures chase and guard.
**Done when** hits feel punchy on phones, enemies telegraph and navigate without getting stuck, and spamming swings from across the map hits nothing.

## 1. Server authority rules

- The client sends only **which weapon** it swings and **where it looks** (`Vector3`). Never who was hit, or damage.
- Check on server: alive, owns equipped weapon, cooldown elapsed, reach + cone angle, clear raycast line-of-sight (`onlyTheMap` with `IncludeInstances = { workspace.Map }`), not same team, not spawn-shielded.
- Set `SpawnLocation.Duration = 0` and enforce your own 3s spawn shield that ends immediately when the player attacks.
- **Health lives in your list** for enemies (not only `Humanoid.Health`), so hits route through one authoritative function.
- **Knockback:** apply push on the hit player's client (`core.tell(session, "pushed", { push = push })`) because that client owns network physics.
- **Enemy ownership:** set `root:SetNetworkOwner(nil)` on enemies so clients cannot drag or freeze them.

## 2. Melee reach check

```lua
local function reaches(from, facing, weapon, to)
	local way = to.Position - from.Position
	local flat, look = way * Vector3.new(1, 0, 1), facing * Vector3.new(1, 0, 1)
	if flat.Magnitude > weapon.reach + 2 or math.abs(way.Y) > weapon.reach or look.Magnitude < 0.01 then
		return false
	end
	if flat.Magnitude > 2 and look.Unit:Dot(flat.Unit) < math.cos(math.rad(weapon.angle / 2)) then
		return false
	end
	return workspace:Raycast(from.Position, way, onlyTheMap) == nil
end
```

## 3. Enemy loop & telegraphing

- Think every 0.2s in `tick` (stagger enemy timers so they don't spike together).
- **Windup before hit:** broadcast `core.tellAll("windup", { model = enemy.model, kind = enemy.kind })`, wait `kind.warning` (~0.8s so players can react), then **re-measure** distance + raycast before applying `TakeDamage`.
- **Navigation:** `humanoid:MoveTo(place)` times out after 8s, so repeat it. When blocked, use `PathfindingService` inside `task.spawn` (capped ~8 calls/s). If stuck for 2s, jump; still stuck, return home.
- **Leash:** if target dies, leaves, hides out of sight (3s), or enemy goes >90 studs from home, turn back and heal.
- **Shared rewards:** pay everyone who dealt >=5% of damage once (never last-hit stealing).

## 4. Starter numbers

Player speed 16; enemy speed 12; aggro 45 studs; attack reach 6 studs (8 for player melee, 110° cone), warning 0.8s, cooldown 1.2s (player 0.5s). On phones, auto-turn toward the closest target in front.

## 5. Common traps & tests

- Forgetting `onlyTheMap` raycast (hits go through walls, or hit targets block themselves).
- Dying enemies finishing delayed swings (re-check `enemy.health > 0` and `model.Parent`).
- Missing `HumanoidRootPart`/`Head`/`UpperTorso`/R15 rig or wrong `HipHeight` (enemy dies instantly).
- Tests: hit in front/behind/too far/above/through wall; 100 swings/sec (only cooldown-allowed hits register); bad facing vector; unowned weapon; spawn-shielded player; simultaneous killing blows pay once each.
