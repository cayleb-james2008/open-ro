# Obstacles

**Open this when** parts of the map hurt, move or vanish, or the game remembers how far somebody came.
**Done when** a run from the first pad to the finish gets the right time, a fall costs two seconds, and touching the finish from far away gives nothing.

## Look at

- **Tower of Hell:** no checkpoints at all, and another tower every time.
- **obby but you shrink every stage:** each stage makes you smaller, and playing earns free skips.

## The server makes sure

- A stage counts when it is the next one, the player is at its pad, and there was time to run there.
- The clock starts when they leave the first pad. Half a run has no time.
- The finish counts after the last stage, once in each run.
- A stage pays once, ever.
- Nobody is hurt twice within 0.6 seconds.

**In the save:** the highest stage, the best time, how often they finished.

## Build it

Give parts a tag and attributes, such as `Pad` with `Stage = 3`. Find them with `CollectionService:GetTagged` and, for maps that come later, `GetInstanceAddedSignal`. Skip what is not in Workspace: stored maps have tags too. When one is touched, ask `core.near(session, pad, pad.Size.Magnitude / 2 + 8)`: it measures to the middle of the pad.

```lua
-- Physics moves this platform, so it carries whoever stands on it. An anchored one slides away under them.
local function ride(platform, way, seconds)
	local home, middle = platform.CFrame, Instance.new("Attachment")
	middle.Parent = platform
	local level = Instance.new("AlignOrientation")
	level.Mode, level.Attachment0 = Enum.OrientationAlignmentMode.OneAttachment, middle
	level.RigidityEnabled, level.CFrame, level.Parent = true, home, platform
	local pull = Instance.new("AlignPosition")
	pull.Mode, pull.Attachment0 = Enum.PositionAlignmentMode.OneAttachment, middle
	pull.MaxForce, pull.MaxVelocity, pull.Responsiveness = math.huge, way.Magnitude / seconds, 200
	pull.Position, pull.Parent = home.Position, platform
	platform.Anchored = false
	platform:SetNetworkOwner(nil) -- the server moves it, whoever stands on it
	task.spawn(function()
		local out = false
		while platform.Parent do
			out = not out
			pull.Position = if out then home.Position + way else home.Position
			platform.AssemblyLinearVelocity = (if out then way else -way) / seconds -- wakes it when it rests
			task.wait(seconds + 1)
		end
	end)
end
```

What spins gets a `HingeConstraint` with a motor. A part that throws you up belongs on the player's device, because [each device moves its own body](https://create.roblox.com/docs/physics/network-ownership). `Players.RespawnTime = 1`, then back to the pad of their stage.

## Numbers to start with

Seconds to run somewhere: the distance divided by 24. A platform takes 3 seconds each way and rests for 1. A floor vanishes 1 second after a touch and is back after 3. How far a jump goes: [obby](../recipes/obby.md#numbers-to-start-with).

## What goes wrong

- **The touch is believed.** In a test, a cheater finished three times in 21 seconds. Measure distance and time.
- **The platform slides away under the player.** It is anchored and moved by code. Let physics move it, as in [Roblox's elevator](https://create.roblox.com/docs/tutorials/use-case-tutorials/physics/create-elevators).
- **After a rest it never leaves again,** because it [fell asleep](https://create.roblox.com/docs/physics/sleep-system). Give it speed.
- **The lava hurts only once.** `Touched` tells of arriving. In `tick`, compare `lava.CFrame:PointToObjectSpace(root.Position)` with its size.
- **There is no stage 4,** so nobody gets past 3. Check at the start and `warn`.
- **The new map is shorter.** Keep the saved stage, and begin at the last pad.

## Test it

- Pads 1, 2, 3 in order, then 1 and 3: only the next one counts.
- `world.objects.fire(finish, "Touched", hand)` from 100 studs away: nothing. On all pads within a second: nothing.
- The finish twice in one run: one reward.
- Leave and come back: the same stage, no running clock.
- In Studio: the platform carries you.
