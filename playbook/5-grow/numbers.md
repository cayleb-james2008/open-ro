# Read the numbers

**Open this when** the game is public and you want to know what to work on, or when somebody asks why nobody plays.
**Done when** you know the one weakest number, have one idea why, and changed one thing.

```sh
./ro stats
```

It compares the last seven days with the seven before, shows what similar games have when Roblox knows it, and ends with the weakest number. New numbers need about two days.

## Which one first

Always fix the earliest leak. More visitors do not help a game that everybody leaves.

| What you see | What it means | Work on |
| --- | --- | --- |
| Hardly any visitors at all | Few people may join | Who can play it: only friends, 16 and over, or everybody? [Go live](../4-launch/go-live.md) |
| Script errors | Something is broken for real people | That, today |
| Under 3 minutes in one visit | The start does not work | [The first minute](../2-build/first-minute.md) |
| A long visit, but few come back the next day | Fun once, no reason to return | [The one-day loop](../1-idea/core-loop.md) |
| They come back once, but not after a week | Nothing new to reach | More to unlock, [updates](updates.md) |
| Everything above is fine, few visitors | Nobody finds it | [The page](../4-launch/store-page.md), then [videos](../4-launch/videos.md), then [ads](../4-launch/roblox-ads.md) |
| They stay, but nobody buys | The shop is not useful or not seen | [Selling](../2-build/selling.md) |

Is a number good? Compare with similar games when `./ro stats` shows them, else with your own week before. As a rough feeling only: when more than 10 out of 100 new players come back the next day, a small new game is doing well.

## With few players

Under about 100 players a week every number jumps up and down by luck. Do not draw conclusions from it. Watch three real people play instead: that tells you more.

## Where do they stop?

`GameConfig.steps` lists what a new player does first, in order, and `core.log("first sale", session)` counts each of them once per player. Six are enough:

```lua
steps = { "came in", "first lemon", "first sale", "first upgrade", "second round", "new place" },
```

Only things nobody can skip, because a skipped one counts as done. Put this in before the game opens: what was not counted then is lost. The person sees it on [their games](https://create.roblox.com/dashboard/creations) under **Analytics**, **Funnel**. The biggest step down is where to look:

| Most stop before | Usually |
| --- | --- |
| The first thing to do | They do not see what to do, or something covers the screen |
| The first reward | It takes too long, or a phone cannot do it |
| The first upgrade | It costs too much, or nobody finds the shop |
| The second round | It is the same again, only slower |

Somebody asks "why do they stop at the bridge?" Answer from the numbers, say what they cannot show, then go and play that spot on a phone.

## Compare fairly

- Whole days, and Saturday with Saturday. Most people play then.
- Never across a new version. The day it came out belongs to neither side, so write that day in `notes.md`.
- Players from ads and videos leave sooner. When many of them came, look at the week before too.
- Fewer than last week, and you changed nothing? School began, a holiday ended, or a new game is taking everybody. Look how similar games are doing before you change anything.

## Then change one thing

1. Write in `notes.md`: the number, your guess why, the change, the day, and what the number should be in a week.
2. Change only that.
3. Look again after a week. Better: keep it. Worse: put it back. Write down which, and what you learned.

## Why does Roblox show it to nobody?

Roblox tries a game on its start page and watches what those people do ([how it works](https://create.roblox.com/docs/discovery)). What counts most:

1. They click it and really play.
2. They do not leave in the first minute, or in the first three.
3. They come back on other days, in the first week and up to day 28.
4. They stay long. Up to 60 minutes a day count.

After that: playing with friends, and buying. Players from ads or videos do not count, they only give the game a chance to be noticed. A bad start is not held against it, and an old game can grow again. What Roblox sees is under **Analytics**, **Acquisition**, **Home Recommendations**.

**A banner that says "reduced exposure"** on the game in Creator Hub means that Roblox holds it back: its name and pictures look too much like another game's, promise Robux, or show what is not in it. Change those first, then write to Roblox support. It can take two weeks to go away.

Without that banner the way up is always the same: a picture that is true, a good first minute, and a reason to come back.

Never buy visits, votes or fake players. Roblox notices, and the game is gone.