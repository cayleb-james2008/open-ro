# Items

**Open this when** players carry things: tools, food, keys, wood.
**Done when** a thing is always in exactly one place, whatever happens: a full bag, two hands on the same apple, somebody leaving with the only key.

## Look at

- **Piggy:** one tap picks something up, one tap uses it.
- **100 Days at Sea:** a harpoon hooks what floats by, so collecting is fun by itself.
- **The Forge:** what you find becomes something of your own.

## The server makes sure

- A thing is on the ground, in a bag or used up. It leaves the old place first, then it is put into the new one, and nothing waits in between.
- To pick it up: it is still there, they are near, it fits. What does not fit stays on the ground.
- To use it: it is taken out first. If it did not work, it goes back.
- What was dropped is there for everybody, and gone after two minutes.
- Keys, and whatever else the game needs, come back.

**In the save:** `bag = { apple = 3, torch = 1 }`.

## Build it

`GameConfig.items` has the name, the icon and how many fit. On the ground, a thing is a part with a `ProximityPrompt`. Its `Triggered` names a player: take `core.get(player)`, measure with `core.near`, then give.

```lua
-- Everything a player gets comes through here, so other parts hear of it. Gives back how many fit.
local function give(session, name, count)
	local bag, item = session.save.bag, GameConfig.items[name]
	local taken = if item then math.clamp(count, 0, item.most - (bag[name] or 0)) else 0
	if taken > 0 then
		bag[name] = (bag[name] or 0) + taken
		core.changed(session)
		core.fire("picked", session, name, taken) -- tasks.md counts with this
	end
	return taken
end
```

```lua
-- Out of the bag first. What happens after that may take a while, and nobody can use the same thing twice.
local function use(session, name)
	local bag, effect = session.save.bag, effects[name] -- effects.apple = function(session) ... return true end
	if not effect or (bag[name] or 0) < 1 then
		return false
	end
	bag[name] = if bag[name] > 1 then bag[name] - 1 else nil
	core.changed(session)
	local ran, worked = xpcall(effect, warn, session) -- a mistake in it is said, and stops nothing
	if not (ran and worked) then
		bag[name] = (bag[name] or 0) + 1 -- it did not work, so they get it back
		core.changed(session)
	end
	return ran and worked
end
```

You write `effects`, on the server. What they hold is welded to the hand there too, so everybody sees it. On the screen, up to five things are in `ui.place("bottom")`, the rest in a `ui.menu`.

## Numbers to start with

20 places, five of them on the screen. Dropped things stay for 120 seconds, at most 20 for each player. You reach 10 studs far.

## What goes wrong

- **Used and dropped in the same moment.** The code waited until the eating was over, and only then took the apple out.
- **Gems were picked up from 5000 studs away,** because the prompt was believed.
- **One player dropped a hundred things, and everybody else's were gone.** Count for each player.
- **What grows back came with less than before.** It remembered what was left there. Begin with the full number.
- **Things came back on a map that was gone.** See first if their place still exists.
- **The only key left with its owner.** When they leave or die, put it back where it was at the start.

## Test it

- Use and drop the same thing in one moment: only one of them works.
- Two players take the same thing: one has it.
- From far away, a name that does not exist, a number of minus one: nothing.
- The bag is nearly full: what fits goes in, the rest stays.
- A saved thing the game no longer knows stays in the save.
