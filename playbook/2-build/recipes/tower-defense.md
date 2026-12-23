# Tower defense

**Open this when** the player builds things that shoot at whatever comes along a path.
**Done when** the first tower stands within 20 seconds, the first three waves cannot be lost by somebody who tries, and at least two different ways of building win.

| | |
| --- | --- |
| Thirty seconds | A wave comes, something gets through, you have money for one thing: a new tower here, or a better one there |
| One visit | One match won or nearly won, and a new tower to try |
| Tomorrow | A harder map, or the same one with a rule that changes everything |

## Build it

1. [Towers](../systems/towers.md): first creatures that walk along the path to your base, then one tower that shoots, then buying, making better and selling. The server decides every hit.
2. Later, [tasks](../systems/tasks.md): a goal for each match, such as "nothing gets through in wave three".
3. Later, [top lists](../systems/top-lists.md): the furthest wave.

## First minute

- From where you arrive you see the whole path, with its beginning and its end.
- You have money for two towers. A glowing spot shows where the first one fits.
- The first creatures come after ten seconds.

## Numbers to start with

| | |
| --- | --- |
| A match | 10 waves, 6 to 8 minutes |
| Towers | 3 kinds: quick and weak, slow and strong, one that slows them down |
| Creatures | 4 kinds: normal, fast, tough, and one big one at the end |
| Base | may be hit 20 times |
| Between two waves | 8 seconds, and a button to start right away |

Let a small program play the ten waves with each kind of tower alone. No single kind may win.

## Usual mistakes

- One tower is best at everything.
- You wait for the wave and can do nothing. Leave building open the whole time.
- On a phone the tower lands beside the finger. Show it first, then let the player confirm.
- You do not see how far a tower reaches.
- Everything explodes and nobody sees the path any more.

## Make it yours

Your towers are animals and get hungry. You are a tower yourself and can stand somewhere. What you build bends the path.
