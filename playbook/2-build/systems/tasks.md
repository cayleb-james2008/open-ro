# Tasks

**Open this when** players should always have something to do next, and a reason to look in tomorrow: small tasks, a daily gift, codes, goals, events.
**Done when** a new player finishes a first task without looking for it, and somebody who was away for a week has lost nothing.

## Look at

- **Bee Swarm Simulator:** friendly bears ask for help, so every task has a face.
- **RIVALS:** contracts give you a reason to play another way.
- **Brookhaven:** a free gift every day, just for looking in.

## The server makes sure

- It counts what it saw itself. There is no request that says "I did it".
- A day is `core.time() // 86400`. It begins at midnight, world time, and the saved day never goes back.
- A reward is marked as taken first, then given.
- What was finished and not collected is given when the next day begins.
- A code works once for each player and has a last day. After five wrong ones there is a minute of rest.

**In the save:** `{ day = 20833, have = { pick = 12 }, taken = { pick = true }, codes = { HELLO = true } }`.

## Build it

Every part of the game says what happened: `core.fire("picked", session, "apple", 1)`. Tasks listen with `core.on("picked", ...)`. `GameConfig.tasks` is a list. Each one has its words, an event, a number and a reward.

```lua
-- The tasks of today: the same on every server, and each one has its turn before any comes back.
local function today(all, count)
	local day, picked = core.time() // 86400, {}
	for place, one in all do
		if (place - 1 - day * count) % #all < count then
			table.insert(picked, one)
		end
	end
	return picked, day
end
```

- **Goals** are tasks without a day. For a big one, give a badge: `BadgeService:AwardBadgeAsync` in a `pcall`.
- **An event** for all servers at once needs no messages. `core.time() % 3600 < 300` is true everywhere in the first five minutes of each hour. For one evening or a season: [events](../../5-grow/events.md).
- **Codes** are written in `src/server/Game`. Count each one with `core.log("code", session, "HELLO")`, so you know later which video brought players.

## Numbers to start with

Three tasks a day: one takes two minutes, one five, one the whole visit. Seven daily gifts, each a little better, then from the start again.

## What goes wrong

- **A gift was paid ten times.** It was marked after paying, and ten wishes came in between.
- **At midnight somebody got the same day twice.** Their next server had a clock that was a second behind. Only a higher day is new.
- **A day away takes everything back to the start.** Let the row of gifts wait.
- **A badge failed once and never came.** Remember that it is owed, and try again on the next visit.
- **Players read the codes.** Everything in `GameConfig` is on their device.

## Test it

- Ten apples finish it, the eleventh changes nothing. Collect a hundred times at once: one reward.
- Collect one that is not finished, or not for today: nothing.
- `World.new({ cloud = cloud, start = first.time() + 86400 })`: new tasks, and yesterday's reward is there. A day earlier: nothing changes.
- A right code, the same one again, one that has ended, six wrong ones in a row.
