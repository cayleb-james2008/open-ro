# Towers

**Open this when** players build things that shoot at creatures on a path.
**Done when** ten waves run smoothly on a phone, at least two ways of building win, and nobody gets a tower they did not pay for.

## Look at

- **Tower Defense Simulator:** friends hold out together, and beaten bosses open new towers.
- **Toilet Tower Defense:** you step on a platform and the match begins. Whoever likes goes on endlessly.
- **Reverse Tower Defense:** here you send the creatures.

## The server makes sure

- A creature is a number, a kind, its health and how far it has walked.
- A tower stands on the ground, beside the path, outside other towers, and is paid.
- Only its owner makes it better or sells it.
- It shoots at whoever in reach has walked the furthest, and only when it is ready.
- What gets through takes one from the base, once.
- Everybody gets the money for every creature, so nobody fights over the last shot.

**In the save:** coins won, towers opened, the best wave. The money of a match stays in a table by user id, also when they leave.

## Build it

Parts 1, 2, 3 on the map are the path. The server sends every device their positions, because far parts may be missing there.

```lua
-- Where a creature is after so many studs of path. The server and every device use this same function.
local function spot(points, walked)
	for index = 2, #points do
		local from, to = points[index - 1], points[index]
		local long = (to - from).Magnitude
		if walked < long then
			return from:Lerp(to, walked / long)
		end
		walked -= long
	end
	return points[#points], true -- it has reached the base
end
```

In `tick` every creature walks on by its speed. Send only news, in one `core.tellAll` for each tick: who started, changed speed, lost health or is gone. Every device draws them with the same function. Whoever comes in the middle gets the whole list once.

On a phone, the first touch shows the tower and how far it reaches, and a button confirms.

## Numbers to start with

100 coins at the beginning, the first tower costs 50, selling gives back 70%. First wave 8 creatures, then each time a quarter more and 18% stronger. 8 seconds between two waves. The base takes 20 hits.

## What goes wrong

- **Every creature is a character on the server.** Then each walks, falls and gets in the way. A number does not.
- **Two slowing towers stop the whole wave.** Only the strongest one counts.
- **A tower that waited fires ten times at once.** After each shot, `readyAt = core.now() + every`.
- **On a hill, a tower reaches less far.** Measure over the ground.
- **The tower lands under the finger.** Show it a little above.

## Test it

- On the path, inside another tower, without money, a kind that does not exist: nothing stands there, nothing is paid.
- Somebody else's tower: cannot be sold or made better.
- Sell twice: the money comes once.
- Leave and come back: the same money.
- A small program plays all waves with one kind of tower. None may win.
