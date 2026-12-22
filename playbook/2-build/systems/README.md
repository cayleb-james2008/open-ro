# Systems

**Open this when** the game needs a part that is bigger than a button: rounds, enemies, pets, tasks, a top list.
**Done when** it works for one player and for two, a test sends it nonsense and nothing happens, and you played it on the phone screen.

You build each part yourself, for this one game, on its [starter](../../../starter/README.md).

| You need | Page |
| --- | --- |
| rounds, maps, votes, a winner | [Rounds](rounds.md) |
| things that hurt, move or vanish, checkpoints, a clock | [Obstacles](obstacles.md) |
| a place of your own, with machines or plants | [Land](land.md) |
| somebody who chases you, more of them every night | [Enemies](enemies.md) |
| towers, and creatures on a path | [Towers](towers.md) |
| swords, powers, fights between players | [Fighting](fighting.md) |
| a bag, tools, keys, things on the ground | [Items](items.md) |
| pets that walk along, eggs | [Pets](pets.md) |
| small tasks, a daily gift, codes, goals, events | [Tasks](tasks.md) |
| the best of everybody | [Top lists](top-lists.md) |
| somebody who says something, a story | [Talking](talking.md) |

`./ro study LINK` saves pictures and facts of the games named there. Take the idea, never the name, the map or the pictures ([study](../../1-idea/study.md)).

## The same way every time

1. **One sentence.** Write the rule in `notes.md`: "Whoever stands on the last tile wins." Two sentences are two parts.
2. **Numbers and names** go into `src/shared/GameConfig.luau`. Players can read that file, so codes and secrets stay in `src/server/Game`.
3. **The server.** One file next to `src/server/Game/init.luau`, like the one below.
4. **A test that fails.** `tests/chest.spec.luau`, run by `./ro check`. While you work on it, `./ro check --test chest` runs only that file. Break the rule on purpose, see it fail, repair it.
5. **The player's side.** One file in `src/client/Game`. It shows the view and sends wishes.
6. **How it feels.** Every action gets an answer within a tenth of a second: [effects](../effects.md), [moves](../animation.md).
7. **A phone.** Open each of its menus there: [screens](../screens.md).
8. **Play it** alone, then with two: `./ro play`, `./ro play --players 2`.

The next part begins when this one is fun.

```lua
-- src/server/Game/Chest.luau: a chest on the map gives coins once an hour.
local GameConfig = require(game:GetService("ReplicatedStorage").Shared.GameConfig)

local Chest = {}

function Chest.start(core)
	local about = GameConfig.chest -- { reward = 20, every = 3600, reach = 12 }
	local box = workspace.Map.Chest

	local function open(session)
		if not core.near(session, box, about.reach) then
			return false
		elseif core.time() < session.save.chestAt + about.every then
			return false, "Come back a little later."
		end
		session.save.chestAt = core.time() -- marked as taken first, then given
		session.save.coins += about.reward
		core.fire("earned", session, "coins", about.reward, "chest")
		core.changed(session)
		return true
	end

	core.use("chest", {
		requests = { openChest = { args = {}, every = 0.5, run = open } },
		view = function(session)
			return { readyAt = session.save.chestAt + about.every } -- on a screen: view.chest.readyAt
		end,
	})
end

return Chest
```

Start it in `start` of `init.luau`: `require("@self/Chest").start(core)`. New players need `coins = 0` and `chestAt = 0` in `newSave`. Another file there loads it with `require("./Chest")`.

## Which call does what

| For | Use |
| --- | --- |
| a wish from a player | `requests`, with `args` and `every`. Their device sends `core.ask("openChest")` |
| what their screen may know | `view`, and `core.changed(session)` after every change. Their device has `core.onView` |
| one moment on a screen | `core.tell` and `core.tellAll` |
| "are they really there?" | `core.near(session, place, reach)` |
| a clock | `tick`, ten times a second |
| a pause between two hits | `core.now()`, kept in `session.temp` |
| time that goes on while they are away | `core.time()`, kept in `session.save` |
| everybody, now and later | `core.each(fn)` and `core.on("joined", fn)` |
| one part that listens to another | `core.fire("picked", session, "apple", 1)` and `core.on("picked", fn)` |

## What goes wrong in every part

- **Something waits in `tick`.** All parts share this clock, so everything stands still. Loops and waits go into `task.spawn`.
- **One mistake ends a loop for good.** Run what can fail in `pcall`, `warn`, and go on.
- **A touch or a prompt is believed.** A cheater can [fire both from anywhere](https://create.roblox.com/docs/scripting/security/security-tactics). Measure with `core.near`.
- **It is paid twice.** Mark it in the save first, then give.
- **Somebody you moved stands at the spawn again.** Roblox puts a new body there [after `CharacterAdded`](https://create.roblox.com/docs/reference/engine/classes/Player#LoadCharacterAsync). Look again for half a second.
- **Something is missing on the map and nobody knows.** Check at the start and `warn` in a sentence: "There is no stage 4."
- **An update cleans up a save.** What the game no longer knows stays in there.

## When a test does not know a Roblox function

`Raycast is not a member of Workspace` means: the tests know only what the starter uses, so teach them. In `tests/World.luau`, above `objects.methods.Terrain`, add `objects.methods.Workspace = { Raycast = function() return nil end }`. Now nothing is ever in the way. Only the test of a wall says `world.objects.methods.Workspace.Raycast = function() return { Instance = "wall" } end`. `Humanoid` learns `MoveTo`, and a `TakeDamage` that lowers `Health`; `BasePart` learns `SetNetworkOwner`, `PathfindingService` learns `CreatePath`. For code on a player's device, add `methods.Workspace` in `tests/standins/Device.luau`. Names such as `RaycastParams` go into `tests/standins/Globals.luau`.

Nobody walks, falls or is pushed in these tests: look at that in Studio.
