# How a game is put together

`./ro new "Game Name"` copies this folder to `my-games/<game>/project`. A new game starts empty: a green field, a place to arrive, good light and a settings button. Saving, buying, anti-cheat, menus and settings already work, so everything you add is the game.

| Folder | What it holds | Change it? |
| --- | --- | --- |
| `src/shared/GameConfig.luau` | Every number, name and item in the game | Yes, first |
| `src/server/Game` | The game's own rules | Yes, this is the game |
| `src/client/Game` | The game's own screens and effects | Yes, this is how it feels |
| `src/*/Core` | Saving, buying, anti-cheat, menus, sounds, stats | No. Fix a bug here, but do not grow it |
| `src/shared/ProductIds.luau` | The numbers Roblox gave to things for sale | Written by `./ro sell` |
| `assets/<service>` | What was kept from Studio. Each file appears inside Workspace, Lighting, StarterGui, ServerStorage or ReplicatedStorage | Yes |
| `tests` | Checks that run without Studio | Add one for every rule you write |

Give each part of the game its own file next to `init.luau`, and `require("@self/Hats")` it.

**The one rule: the player's device asks, the server decides.** A cheater can send anything. So the client only ever sends "I want to buy the red hat", never a price, a score or an amount.

## The server side

`src/server/Game/init.luau` returns one table. Everything in it is optional except `newSave`.

```lua
local core -- given to start. Requests need it too

return {
	newSave = function() return { coins = 0, version = 1 } end,   -- a brand new player
	fixSave = function(save) return save end,                     -- repair or upgrade an older save; nil = unreadable
	view = function(session) return { coins = session.save.coins } end, -- what this player's screen may know
	start = function(given) core = given end,                     -- build the world
	joined = function(session) end,                               -- their save has loaded
	left = function(session) end,                                 -- just before their save is written
	tick = function(seconds) end,                                 -- ten times a second
	requests = {                                                  -- the only things a client may ask for
		buyHat = { args = { "string" }, every = 0.3, run = function(session, hat) return true, "bought" end },
	},
	products = { coinPack = function(session) session.save.coins += 500 end }, -- can be bought again and again
	passes = { "vip" },                                           -- bought once; session.passes.vip is true
}
```

- **Requests.** `args` can be `string`, `number`, `integer`, `boolean`, `Vector3` or `Instance`; with a `?` behind it, it may be left out. Anything else, and anything sooner than `every` seconds, is dropped before `run`. The reason `run` returns becomes a message on that player's screen: a sentence as it is, or a word such as `notEnough` with its sentence in `GameConfig.messages`.
- **Products** are given once for each payment, and Roblox hears so only after the save. If the function stops with an error, the save is put back as it was.
- **Luck for money.** Some countries forbid it, and Roblox says so for each player. Write `random = true` next to the `key` of such a thing in `GameConfig.shop`, and the shop hides it from them. For luck that costs coins people can buy, begin the request with `if session.noLuck ~= false then return false, "noLuck" end`, and sell them the thing itself instead.
- **A session** is `{ player, id, save, passes, temp, canSave }`. `save` is kept for ever and holds numbers, words and tables. `temp` lasts until they leave. When `canSave` is false the player was told so, and nothing is sold to them.

| Call | What it does |
| --- | --- |
| `core.get(player)` | Their session, or nil until their save has loaded |
| `core.each(fn)` | Runs `fn(session)` for everyone who is ready |
| `core.changed(session)` | Sends them a fresh `view`. Call it after any change |
| `core.tell(session, kind, data)` / `core.tellAll(kind, data)` | One message to a screen. `toast`, `banner`, `sound`, `burst`, `floatUp` and `shake` work without code on the client: `core.tell(session, "toast", { text = "Welcome", color = "good" })` |
| `core.near(session, place, reach)` | True if they are alive and that close to a position, part or model |
| `core.log(name, session, data)` | A step from `GameConfig.steps`, or anything else to count. Money in `GameConfig.currencies` counts by itself through `earned` and `spent` |
| `core.on(name, fn)` / `core.fire(name, ...)` | Events. The core fires `joined`, `left` and `died` `(session)`, `bought(session, product)` and `pass(session, name, owned)`. Fire `earned` and `spent` yourself: `(session, what, amount, why)` |
| `core.use(name, { requests, view, tick })` | A part with its own requests, its own corner of the view (`view[name]`) and its own clock. Good for everything that is bigger than one file |
| `core.growth` | Optional retention/monetization helpers: `friendBoost(session, opts)`, `grantBuff(name, mult, seconds, giver)`, `buff(name)`, `buffMultiplier(name)`, `activeBuffs()`, and `experiment(session, key, default)` (`ConfigService` with safe fallback) |
| `core.random` / `core.now()` / `core.time()` | Chance / seconds since the server started / real-world time |

**The world** goes into one model called `Map` in Workspace, with a SpawnLocation in it. Build it in `start`, or in Studio and keep it with `./ro studio keep Workspace.Map`. The green field then stands aside. Nobody gets in before `start` is done, and it has 10 seconds: put loops in `task.spawn`. Players jump across 10 studs, or 8 when the other side is 6 higher.

## The client side

`src/client/Game/init.luau` returns `{ start = function(core) end }`.

| Call | What it does |
| --- | --- |
| `core.ask(name, ...)` | Sends a request |
| `core.onView(fn)` | Runs `fn(view, before)` now and for every fresh view |
| `core.onTell(kind, fn)` | Runs for each message of that kind |
| `core.device()` | `"phone"`, `"tablet"`, `"computer"` or `"tv"` |

Far parts are only on a player's device when they come near, so use `WaitForChild` or tags.

## Screens: `core.ui`

1. A maker takes the parent and a table: `ui.button(menu.body, { text = "Buy" })`. It returns the Instance, and a `set` function where something can change later.
2. Things stack by themselves in the order you make them. You never place anything by pixels.
3. A `color` is `"main"`, `"good"`, `"bad"`, `"gold"`, `"sky"`, `"plain"` or a Color3.
4. Every maker also understands `name`, `size`, `position`, `anchor`, `order` and `visible`.

| Call | Options | Second return |
| --- | --- | --- |
| `ui.text(parent, o)` | `text`, `look` = `"small"`, `"body"`, `"title"` or `"huge"`, `color`, `align`, `lines` = at most so many, then it gets smaller | |
| `ui.button(parent, o)` | `text`, `icon`, `color`, `press`, `disabled` | `set({ text, icon, color, disabled })` |
| `ui.panel(parent, o)` | `color`, `padding`, `align` = `"left"`, `"center"` or `"right"` | |
| `ui.row(parent, o)` / `ui.column(parent, o)` | `gap`, `align` | |
| `ui.grid(parent, o)` | `cell` = Vector2, `gap` | |
| `ui.card(parent, o)` | `icon`, `title`, `text`, `color`, `button` = the options of a button | `set({ title, text, button })` |
| `ui.icon(parent, o)` | `icon`, `color`, `pixels` | |
| `ui.bar(parent, o)` | `value`, `max`, `text`, `color` | `set(value, max, text)` |
| `ui.toggle(parent, o)` | `text`, `on`, `change` | `set(on)` |
| `ui.stepper(parent, o)` | `text`, `value` from 0 to 1, `change` | `set(value)` |
| `ui.counter(o)` | `icon`, `value`, `color`. A number at the top of the screen | `set(number)` |
| `ui.hudButton(o)` | `icon`, `text`, `color`, `press`. A button up there. A phone shows only its icon | as a button |

| Call | What it does |
| --- | --- |
| `ui.menu({ title, icon, color, size, button, build, opened })` | A window, and its button at the top unless `button = false`. `size` is `"small"`, `"medium"` or `"large"`. `build(body)` runs once, `opened(body)` every time. Returns `{ open(), close(), toggle(), isOpen(), body, button, setButton }` |
| `ui.settings` / `ui.shop` | Two menus that are ready. The shop shows what `GameConfig.shop` lists as soon as it can be bought |
| `ui.toast(text, { color, icon, seconds, sound })` | A short message. They queue |
| `ui.banner(title, text, { color, seconds })` | A big moment across the screen |
| `ui.place(where)` | A safe spot of your own: `"top"`, `"left"`, `"right"` or `"bottom"`. On a phone `left` is on the right too |
| `ui.short(number)` | `1250000` becomes `"1.25M"` |
| `ui.theme` / `ui.themes` / `ui.setTheme(name)` | The colors in use, the names, and changing them while playing |

Themes: `bubble`, `jungle`, `space`, `spooky`, `blocks`. Set one in `GameConfig.theme`.

Icons: `coin gem star heart bolt gear bag close plus minus check lock arrow up trophy gift music sound clock person map info leaf sword shield flame`. The number of a picture on Roblox works too.

Everything is named after its words: `./ro studio click LocalPlayer.PlayerGui.Hud.Buttons.Shop`, then `Menus.Shop.vip.Buy`. In tests, `person.find` searches inside descendants, so `Menus.Upgrades.juicer.Buy` works without `.Body.`.

## Effects, sounds and light

`where` and `at` are a position, a part, a model or something on the screen.

| Call | What it does |
| --- | --- |
| `core.effects.pop(thing)` | It jumps a little |
| `core.effects.burst(where, { color, count })` | Bright bits fly out |
| `core.effects.floatUp(where, text, { color })` | A number rises and fades |
| `core.effects.shake(strength)` | A gentle shake, from 0 to 1 |
| `core.sounds.play(name, { at, speed, volume })` | A sound from `GameConfig.sounds` |
| `core.sounds.music(name)` | A song from `GameConfig.songs`. Without a name it stops |
| `core.look.set(mood, seconds)` | `sunny sunset night spooky candy underwater winter space`. On the server for everybody, on a client for that player |

All of it follows the player's settings for volume and less movement. Buttons, menus and messages have their sounds already.

## Tests

`./ro check` runs every `tests/*.spec.luau`: the real server and the real screens, on a clock that only moves when you say so. `tests/World.luau` starts the game and lets players join, leave and save, on its own clock. What one player can see and press is in `tests/standins/Screen.luau` (`press`, `tap`, `words`, `await`, `problems`), and `tests/standins/Device.luau` adds `key`, `ask`, `view` and `resize`.

Assertions in `tests/check.luau`: `check.that(ok, why)`, `check.same(got, wanted, why)`, `check.quiet(world, why)`, `check.warned(world, words, why)`, `check.reads(person, words, why)`, and `check.screen(person, why)`.

Roblox globals like `Vector3` and `Color3` are injected into game scripts, not into `.spec.luau` files. If a spec needs one, load it directly: `local Vector3 = require("@lune/roblox").Vector3`.

```lua
local World = require("./World")
local check = require("./check")("hats")

local world = World.new() -- your game as it is
local person = world.join(1001, { device = "phone" }) -- or "tablet", "computer", "tv"
world.step(2) -- two seconds go by, in no time
world.session(person).save.coins = 60

person.press("Hud.Buttons.Hats") -- fails when something is in the way
world.step(0.5)
check.screen(person, "nothing is cut off, too small or under a thumb")
person.press("Menus.Hats.red.Buy")
world.step(1)
check.same(world.session(person).save.coins, 10, "a hat costs 50")

person.ask("buyHat", "red") -- a cheater sends whatever they like
world.step(1)
check.same(world.session(person).save.coins, 10, "nonsense changes nothing")
check.quiet(world, "no error and no warning")
return check.finish()
```
