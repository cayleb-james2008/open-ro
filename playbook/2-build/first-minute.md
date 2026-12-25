# The first minute

**Open this when** you build a new game, or when players leave quickly.
**Done when** somebody who has never seen the game does the main thing, gets something for it and knows what comes next, all within a minute and without reading.

Most people who try a new game leave almost at once. Roblox counts who leaves within 60 seconds and shows such a game to fewer people. Nothing you build later matters as much as this.

## What has to happen

| By | The player |
| --- | --- |
| 0 seconds | can move, faces the thing to do, and nothing stands in front of it |
| 5 seconds | did the main thing once. It popped, made a sound, and a number went up |
| 20 seconds | sees what the number is for |
| 45 seconds | bought the first thing, and can see the difference |
| 60 seconds | sees the next thing they want |

## Rules

- **No character to walk with?** Then the first button glows, and nothing covers it.
- **Close by.** The first thing to do is within 60 studs of the spawn and in plain sight. A player walks 16 studs a second, so 15 seconds of walking is far too long.
- **One thing at a time.** One arrow, one goal on the screen, eight words at most. If the arrow already says it, no sign says it again.
- **Show it.** An arrow on the floor says more than a sentence. Never open with a page of text.
- **Do it, not read it.** A lesson is three or four steps that the player does, with a small "skip" for those who know such games.
- **Nothing goes wrong yet.** No enemy, no clock and no bad luck before the first step is done.
- **No interruptions.** No pop-up, no daily reward and no shop offer before the player has had some fun.
- **Easy to buy.** The first thing costs what a player earns in half a minute. Everybody gets it. More in [prices and rewards](economy-and-shop.md).
- **Once.** Somebody who comes back is not taught again. Write in their save which steps they did.

## Build it

In a game not made with Open-Ro, first search where its numbers and effects are. The names below are for games that are.

1. Put the spawn down and turn it to face the first thing to do.
2. Write the numbers in `src/shared/GameConfig.luau`.
3. Write what happens in `src/server/Game`. The game's own `README.md` shows how.
4. Answer every action within a tenth of a second: `core.effects.pop`, `core.effects.burst`, `core.effects.floatUp` and a sound. More in [effects](effects.md).
5. Put the goal on the screen with a bar that fills up.
6. Log each step with `core.log`, so you can see later where people stop.

## Play it like a stranger

Use only what a player has: walking, clicking and pressing. After every step take a picture.

```sh
./ro play
./ro studio start
./ro studio shot
./ro studio walk Workspace.FirstThing
./ro studio press E
./ro studio shot
./ro studio stop
```

Look at the first picture and forget what you know. What would you do? If the answer is not the main thing, fix that before anything else.

Then open every picture in order and write down the step, the second it happened and what you saw. Most mistakes sit between the first picture and the last: a message that covers what you just got, a sentence with an old number. Compare the seconds with the table at the top. The first line where you are late is the one to work on.

Does each player start in a place of their own, such as a garden? Start in every one and walk straight ahead. In one game two of them had a post in the way.

A test that says "the fight screen is open" can pass while the fight never starts. Check what the step is for: the coins went up, the tree stands there. Any error in the log counts as failed.

## Common mistakes

- The spawn faces a wall, or a sign covers the view.
- The first thing you can buy costs ten minutes of work.
- Something happens far away and the player never notices.
- Three things blink at the same time.
- It is explained in text and nobody reads it.

**Next:** [the world](world.md) and [screens](ui.md). Then, always: [make it as good as the best](../3-check/polish.md) before anybody else plays it.
