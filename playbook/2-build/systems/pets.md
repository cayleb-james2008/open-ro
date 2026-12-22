# Pets

**Open this when** players collect friends that follow them and help a little.
**Done when** a new player has a first pet within the first visit, it walks along smoothly on a phone, and the chances on the sign are the real ones.

## Look at

- **Adopt Me!:** you adopt a pet, raise it and look after it.
- **Pet Simulator 99:** the pets help you earn, and there is always another one to find.
- **Bee Swarm Simulator:** every bee has a character and a talent of its own.

## The server makes sure

- An egg opens when they are near, have room for one more, and pay. In this order.
- The server decides what hatches. The screen only shows it.
- Only pets they own walk along, and at most three.
- Bonuses are added, never multiplied: 0.1 and 0.2 make 0.3.

**In the save:** `pets = { { id = 7, kind = "cat", level = 1, with = true } }`. A name given by a player goes through [Roblox's filter](../../3-check/safe.md#what-players-write).

## Build it

```lua
-- GameConfig.egg = { { kind = "cat", chance = 70 }, { kind = "fox", chance = 25 }, { kind = "dragon", chance = 5 } }
-- The sign at the egg reads this list too, so what it says is always true.
local function hatch()
	local roll = core.random:NextNumber() * 100
	for _, one in GameConfig.egg do
		roll -= one.chance
		if roll < 0 then
			return one.kind
		end
	end
	return GameConfig.egg[1].kind
end
```

Who walks with whom is an attribute on the player, such as `Pets = "cat,fox"`. Every device reads it and draws the models behind that player in each frame, with a small hop. Nothing else is sent, and nobody trips over them. How they look: [characters](../characters.md).

**Eggs and real money.** Eggs earned by playing are the better way. If one costs Robux, or coins that can be bought, there are [strict rules](../selling.md#things-bought-with-luck). It may open only when `session.noLuck == false`: then Roblox has said that this player may.

## Numbers to start with

Three walk along, 60 in all. A common one gives 5% more, the rarest 25%. The first egg costs what two minutes of playing earn. Three of the same become one of the next level.

## What goes wrong

- **They paid, and there was no room.** Look for room before you take the price.
- **Is 30% more 0.3 or 1.3?** Two parts of a game understood it differently. Decide once: a bonus is what is added.
- **Three became one, and the pet at their side was gone.** Use those that stay at home.
- **The sign says something else than the code.** Both have to read one list.
- **The game no longer has a pet.** It stays in the save and at home, and nothing breaks.

## Test it

- Open 10,000 eggs with the real code: each kind comes about as often as the sign says, and the chances add up to 100.
- No room, or one coin too few: nothing is paid.
- Somebody else's pet, a fourth one, the same one twice: nothing.
- A hundred wishes for an egg at once: each one that opens is paid.
- Leave and come back: the same ones walk along.
