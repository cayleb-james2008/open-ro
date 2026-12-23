# Rounds

**Open this when** players play together for a few minutes, somebody wins, and it starts again.
**Done when** ten rounds run one after the other while people come, leave and lose, and nobody waits longer than 20 seconds.

## Look at

- **Murder Mystery 2:** three jobs in one round, and each job wins in its own way.
- **Natural Disaster Survival:** the same goal, another danger.
- **Dress To Impress:** everybody votes, so nobody only waits.

## The server makes sure

- There are four phases: waiting, lobby, round, results. One number counts down.
- Who plays is decided when the round begins. Only players whose save has loaded count: `core.each`.
- Whoever leaves is out and cannot win. Whoever comes back gets no new lives.
- It ends when the time is up or one is left. Somebody alone goes on until they are out.
- With equal points, all of them win.
- Everybody has one vote, for a map on offer. The last one counts.

**In the save:** `wins` and `played`, never the round itself.

## Build it

Maps are models: `./ro studio keep ServerStorage.Maps`. `core.use("rounds", part)` brings the clock, a request to vote, and a view with the phase, the seconds left, the maps and who is still in. Between two views the device counts by itself.

```lua
-- One number counts down. Nothing in here waits, so nothing can get stuck.
local NEXT = { waiting = "lobby", lobby = "round", round = "results", results = "lobby" }
local phase, left, busy = "waiting", 0, false

local function go(name)
	phase, left, busy = name, GameConfig.rounds[name] or 0, true
	task.spawn(function()
		local ran, problem = pcall(begin[name]) -- yours: copy the map, move everybody, pay the winners
		if not ran then
			warn(problem)
		end
		busy = false
		core.each(core.changed)
	end)
end

function part.tick(seconds)
	if busy then
		return -- the clock stands still while a map is being copied
	end
	left -= seconds
	local over = phase ~= "waiting" and left <= 0 -- asked first, so a mistake in `decided` cannot stop the clock
	if phase == "lobby" and not over and not enough() then
		go("waiting")
	elseif over or phase == "waiting" and enough() or phase == "round" and decided() then
		go(NEXT[phase])
	end
end
```

You write `begin` (a table with one function for each phase), `enough` (are enough players here?) and `decided` (is it over early?).

To move somebody: `player:RequestStreamAroundAsync(place, 3)`, then `character:PivotTo(CFrame.new(place))`. Without the 3 it may wait forever. To let them watch, point `player.ReplicationFocus` on the server and `CameraSubject` on their device at somebody who still plays.

## Day and night

A clock with two phases, in a file of its own. Other parts listen with `core.on("night", fn)` and `core.on("day", fn)`.

```lua
local Nights = {}

function Nights.start(core)
	local about = GameConfig.nights -- { day = 60, night = 40, change = 6 }, in seconds
	local phase, left, number = "day", about.day, 0

	local function turn()
		if phase == "day" then
			phase, left, number = "night", about.night, number + 1
			core.look.set("night", about.change)
		else
			phase, left = "day", about.day
			core.look.set(GameConfig.look, about.change)
		end
		core.fire(phase, number)
		core.each(core.changed)
	end

	core.use("nights", {
		view = function()
			return { phase = phase, left = left, number = number }
		end,
		tick = function(seconds)
			left -= seconds
			if left <= 0 then
				turn()
			end
		end,
	})
end

return Nights
```

## Numbers to start with

Lobby 12 seconds, round 60 to 120, results 6. At most three maps in a vote. One player is enough, because a new game is empty.

## What goes wrong

- **A mistake in your own code stops the rounds for good.** The `pcall` prevents that.
- **The time runs while the map is still being copied.** Then the round begins half over.
- **The old map goes first, and everybody falls.** Move them, and remove it two seconds later.
- **Stages remember the last round,** and nobody can finish the second race. Reset them when a round begins.
- **Somebody dies as the round ends** and wakes up on a map that is gone. Look at the phase whenever a body appears.

## Test it

- Two players and `world.step(400)`: several rounds, each with a winner.
- One leaves in the middle, then both, then one comes back.
- Your own code stops with an error: the next round still comes.
- A vote for a map that is not on offer, or in the middle of a round: nothing.
- Somebody arrives in the middle: they can watch, not win.
