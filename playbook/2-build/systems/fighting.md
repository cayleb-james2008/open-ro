# Fighting

**Open this when** players hit something: each other, an enemy or a practice dummy.
**Done when** a hit feels strong on a phone, and somebody who sends a thousand swings from across the map hits nobody.

## Look at

- **The Strongest Battlegrounds:** punch, block, dash. Each one answers another.
- **Slap Battles:** everybody has the same slap, and every glove adds one surprise.
- **Blade Ball:** a ball hunts you, faster and faster, and you block it at the right moment.
- **RIVALS:** you step on a pad to challenge somebody. The first to five wins.

## The server makes sure

- The device says only which weapon it swings and where it looks. Never who was hit, or how hard.
- They are alive, the weapon is theirs, and its pause is over.
- Who is hit follows from where the bodies are: reach, angle, no wall in between.
- Nobody hurts their own team, or somebody who is safe.
- After coming back you are safe for three seconds. Your own attack ends that.
- A strong move is seen half a second before it lands.

**In the save:** weapons and wins. Never health.

## Build it

The request is `swing = { args = { "string", "Vector3" }, every = 0.1, run = swing }`. Whether one body is reached:

```lua
-- `from` and `to` are HumanoidRootParts on the server. Only `facing` comes from the device, so it may be nonsense.
local function reaches(from, facing, weapon, to)
	local way = to.Position - from.Position
	local flat, look = way * Vector3.new(1, 0, 1), facing * Vector3.new(1, 0, 1)
	if flat.Magnitude > weapon.reach + 2 or math.abs(way.Y) > weapon.reach or look.Magnitude < 0.01 then
		return false
	end
	-- Standing inside each other counts as in front.
	if flat.Magnitude > 2 and look.Unit:Dot(flat.Unit) < math.cos(math.rad(weapon.angle / 2)) then
		return false
	end
	return workspace:Raycast(from.Position, way, onlyTheMap) == nil -- nil: no wall in between
end
```

`onlyTheMap` is a `RaycastParams` with `IncludeInstances = { workspace.Map }`. Otherwise the body you aim at is the wall.

The request checks the weapon and its pause, then hurts everybody it reaches:

```lua
-- A player's health is in their Humanoid. A monster's is in the list of enemies.md, so that list is asked too.
local function swing(session, name, facing)
	local weapon, from = GameConfig.weapons[name], rootOf(session.player)
	if not weapon or not from or session.save.weapon ~= name or core.now() < (session.temp.swingAt or 0) then
		return false
	end
	session.temp.swingAt = core.now() + weapon.every
	local function reached(to)
		return reaches(from, facing, weapon, to)
	end
	core.each(function(other)
		local root = rootOf(other.player)
		if other ~= session and root and reached(root) then
			root.Parent.Humanoid:TakeDamage(weapon.damage)
		end
	end)
	Enemies.hit(session, weapon.damage, reached) -- leave out when the game has no monsters
	return true
end
```

Above it: `local Enemies = require("./Enemies")`, and

```lua
-- The body of somebody who is alive, or nil.
local function rootOf(player)
	local character = player.Character
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	return humanoid and humanoid.Health > 0 and character:FindFirstChild("HumanoidRootPart") or nil
end
```

On the device, a tap on your attack button sends `core.ask("swing", "sword", root.CFrame.LookVector)`. A push has to come from the device of the one who is hit, because [that device moves the body](https://create.roblox.com/docs/physics/network-ownership): `core.tell(session, "pushed", { push = push })`. A shot flies on the server, a piece of its way in each tick, and hits the first body it crosses.

The [swing](../animation.md) is seen at once. Flash, sound and shake come when the server says it hit: [effects](../effects.md).

## Numbers to start with

Reach 8 studs, 110 degrees wide, every half second, 22 damage: five hits, because [people heal](https://create.roblox.com/docs/reference/engine/classes/Humanoid#Health) in between. The two extra studs are for people who move while the message travels. More: [the recipe](../recipes/fighting.md#numbers-to-start-with).

## What goes wrong

- **Nobody can be hurt for ten seconds.** A normal SpawnLocation puts a [bubble](https://create.roblox.com/docs/reference/engine/classes/SpawnLocation#Duration) around everybody. Set its `Duration` to 0 and count three seconds yourself.
- **Hits go through walls** without the ray.
- **A beaten player's strong move still lands.** Look again first: the same body, still alive.
- **The push does nothing** when the server does it. Send it to their device.
- **With a thumb, nobody can aim.** Turn the body to the closest one in front.

## Test it

- In front, behind, too far, above, behind a wall.
- A hundred swings in one second: two or three count.
- No direction at all, or a weapon that is not theirs: nothing.
- Somebody safe: nothing, until they swing.
- Two last hits arrive together: one reward.
