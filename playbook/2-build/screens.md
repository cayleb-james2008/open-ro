# Screens and menus

**Open this when** you add a button, a menu or a number to the screen.
**Done when** you opened every menu on a phone, looked at it, and `./ro studio screen` finds nothing.

Most people play on a phone. Design for the phone and the computer is the easy case.

## Two seconds

Look at the picture for two seconds, then away. What is this screen for, what do I press, which number matters? If you cannot say, take something away before you make anything bigger. A coin and "50" is read faster than "This costs 50 coins".

## Decide what is always there

The number that matters, the goal, and at most five buttons. Three kinds of money are the most anybody can follow. Everything else lives in a menu. Each thing you add makes the others harder to see.

| Place | Use it for |
| --- | --- |
| Top | Numbers and menu buttons. On a phone at most one thin line below them (`ui.place("top")`, up to 30 high, about 200 wide): it then sits in Roblox's strip. Anything taller covers the game. An empty label takes room too: hide it with `Visible = false` |
| Middle | Nothing. That is the game |
| Bottom left | Nothing. A thumb walks there |
| Bottom right | Nothing. The jump button is there |
| Left or right edge | One or two big action buttons, through `ui.place` |

## Build it with `core.ui`

It already takes care of small screens, rounded corners, thumb-sized buttons, sounds, closing and moving with a controller. The full list is in the game's `README.md`. Add things in the order you want them and never place anything by pixels. No part for what you need? See [screens of your own](own-screens.md).

```lua
local shop = core.ui.menu({ title = "Trees", icon = "bag", size = "medium", build = function(body)
	core.ui.card(body, {
		icon = "coin", title = "Fast tree", text = "Lemons twice as fast",
		button = { text = "50 coins", color = "main", press = function() core.ask("buyTree", "fast") end },
	})
end })
```

## Words

- A button is a verb and a price: "Buy, 50 coins". One or two words fit almost everywhere.
- Say what it does for the player: "Run faster", not "Speed +2".
- Big numbers get short: `ui.short(1250000)` gives "1.25M".
- No sentence on the screen while playing is longer than eight words.
- Translation makes text longer. Leave a third of the space free.
- One thing has one name and one picture everywhere: in the lesson, on the counter and in the shop.

## One main button

Each menu has one button in the main color. The rest are plain.

## Think of every state

A card can be: affordable, too expensive, already yours, locked, or empty because there is nothing yet. Each one looks different and says what to do. Too expensive says how much is missing. Locked says how to open it.

- Color is never the only sign. Red for "too expensive" also needs the number that is missing.
- The state people forget is the middle one. Look at the screen of somebody who played for ten minutes, not only at a new save and a full one.

## Make it look like this game

Pick the theme in `GameConfig.theme` that fits the world, then change its colors to match. Keep one style of icon, one style of corner and three colors at most. A dark metal menu in a candy world looks like two games.

These give away a menu that nobody designed. Take them out:

- purple light on everything, or a glowing edge around everything
- see-through glass, and boxes inside boxes inside boxes
- emoji instead of icons, and tiny words in capitals
- a different color for every row

## Check it

`./ro play` only sees the first screen (with `--save NAME` also a later one, see [look and fix](../3-check/look.md)), so open every menu yourself:

```sh
./ro studio view phone
./ro studio start
./ro studio click LocalPlayer.PlayerGui.Hud.Buttons.Shop
./ro studio shot
./ro studio screen
```

`./ro studio screen` lists what is cut off, too small to read, too small to press, or under a thumb, and price labels in the world that sit in the ground or behind a button. Fix all of it.

Then open the picture and write down everything that is wrong: cut off, on top of each other, an empty half, a wall of text. Fix it and take the picture again until the list is empty. A test can look at a smaller phone for you: `world.join(1001, { device = "small" })`, then `check.screen`.

**Next:** [does it feel good?](../3-check/feel.md)
