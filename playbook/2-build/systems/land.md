# Land

**Open this when** every player gets a place of their own, with machines or plants that go on without them.
**Done when** two neighbors build at the same time, leave, come back an hour later, and each finds everything in place and the right amount waiting.

## Look at

- **Grow a Garden:** the garden grows while you are offline.
- **Restaurant Tycoon 3:** it can earn without you, and there is plenty to do when you are there.
- **Build a Bakery:** friends visit each other and buy something.

## The server makes sure

- Everybody has one place. When all are taken, the next one waits.
- Before something is put down: it exists, it fits on their land, the spot is free, they are near, they can pay.
- Every thing has its own number, and requests name it.
- What was made comes from the time that went by.

**In the save:** a list of things like `{ id = 7, kind = "press", x = 3, z = 5, level = 2, since = 1800000000 }`. `x` and `z` count from the middle of the land, so they fit on any place.

## Build it

When they join, set `session.temp.came = core.time()`, give them a free place and build what is saved, 20 things at a time with a `task.wait()` in between.

```lua
-- What a machine has made since it was last looked at. The same sum after a minute and after a night away.
local HOLD, AWAY, SHARE = 600, 8 * 3600, 0.5 -- seconds of work that fit, seconds away that count, and how much of them

local function made(session, thing, perSecond, boost)
	local came = session.temp.came -- core.time() when they joined
	local away = math.clamp(came - thing.since, 0, AWAY)
	local here = math.clamp(core.time() - math.max(thing.since, came), 0, HOLD) -- never below 0: clocks differ a little
	-- Limits on the whole of it, or leaving and coming back again and again would fill it past them.
	local waiting = math.min((thing.rest or 0) + perSecond * away * SHARE, perSecond * AWAY * SHARE)
	local playing = perSecond * here * boost -- boost is 2 while one runs, otherwise 1
	return math.max(waiting, math.min(waiting + playing, perSecond * HOLD))
end
```

When they leave, before an upgrade, and when a boost begins or ends: `thing.rest, thing.since = made(session, thing, perSecond, boost), core.time()`. To empty a machine, do the same, then give the whole coins in `rest` and keep the part of a coin. A plant keeps the time it was planted, and the device draws its size.

## Numbers to start with

One square is 4 studs. At most 200 things on a place. A machine holds ten minutes of work. Time away counts half, for eight hours at most. [Prices](../economy-and-shop.md).

## What goes wrong

- **Somebody comes back rich.** A boost at joining doubled all the hours before. Here it counts only while they play.
- **The machine is emptied although the bag is full.** Take only what fits.
- **Leaving costs half.** What they made while playing counted as time away. Put it into `rest`.
- **Parts of a coin get lost,** and slow machines make nothing. Keep them.
- **An update makes a thing bigger.** What no longer fits goes to their stock.

## Test it

- On the neighbor's land, outside, between two squares, on top of something, without money: nothing stands there, nothing is paid.
- An hour later is `World.new({ cloud = cloud, start = first.time() + 3600 })`: half an hour of work waits. After three days: four hours.
- A server whose clock is behind: nothing, and no error.
- Play ten minutes, leave, come back, play ten more: still ten minutes of work, not twenty.
- Collect a hundred times at once: the same as once.
- One player more than places: they get one when somebody leaves.
