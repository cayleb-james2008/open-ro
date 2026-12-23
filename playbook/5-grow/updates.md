# Change a game that is live

**Open this when** you change a game that real people play.
**Done when** the new version is out, nobody lost anything, and you know how to go back.

## How often, and what

Of the 300 most played games on 22 December 2026, 59% had changed something within a day and 94% within a week.

- **Small things any day.** Several together, mistakes first.
- **One new thing with a name every week,** or every two weeks if that is what the person can keep up. Enough for about an hour of new play. How to plan it: [events](events.md).

What comes next, in this order: what breaks, the step where most people stop (`./ro stats`), what many players ask for, new ideas. The best new thing makes tomorrow different from today: a trader with other goods each day, weather, a boss at a fixed time. The same thing with a bigger number is used up in a day.

## Before

- **Old saves still load.** People have hours in there. Only ever add to a save. Never rename a part of it, never take one out, never change its meaning. When it has to change, raise `version` in `newSave` and turn the old one into the new one in `fixSave`. Write a test that loads an old save.
- **Old and new run side by side** for a while, because servers only change when they are empty. So names of requests, items and things for sale stay the same.
- **Things that were paid for stay,** also when they are no longer sold.
- **Big and risky?** Give it a version of its own with nothing else in it. Then going back takes away that one thing and nothing people already liked.
- Then [is it ready?](../3-check/ready.md)

## Out

```sh
./ro publish --note "second island"
```

Best on a Friday afternoon, never when nobody will look at it for a day. People who are playing keep the old version until their server is empty. Everybody should get it now? `./ro publish --restart` gives them ten minutes and then moves them over.

## After

Look after an hour and the next day:

```sh
./ro stats --days 1
```

Compare a whole day with the same day a week ago, never a morning with an evening.

Something broke? `./ro publish --undo` first, look for the reason after. It brings the version from before back and moves everybody who is playing to it. It does not bring back old saves, so the old version has to understand what the new one saved. This is why you only add.

Then write what happened in `notes.md`, and add a test that would have caught it.

## Tell people

- **In the game:** one short message the first time they come back. Whoever wants more finds a list in the menu, with dates. Nobody knows what "version 63" is.
- **On the page:** `[UPDATE]` in the name, one or two wide pictures of the new thing, the last lines of the text. The tag comes off when it is no longer new.
- **[Discord](../4-launch/discord.md):** what is new, one picture, one question.
- **On Roblox:** the person opens **Engagement**, **Events & Updates**, **Create Event or Update**. An update is one line of up to 60 letters to everybody who wants news from the game, once in three days. For something big, an [event](events.md) people can say yes to before it starts.

## The hourglass

Before a big update, some of the biggest games turn their icon dark and put an hourglass and the time left on it. 4 of 60 did on that day: `24 HOURS`, `4 HOURS`, `15 MIN`, `NOW`. It brings people back at the right minute.

- Only when the new thing really comes at that time. A clock that lies works once.
- Make all of them before, and the new normal icon too: `./ro page picture icon hourglass-24.png`. Roblox looks at every picture first, so do not wait for the last minute.
- Only as many as you will be there to change. `24 HOURS` and then the new icon is enough.
- `NOW` comes down the same evening.

## Keep the promise

A small thing every week keeps more people than a huge one every three months. Only announce what is finished.

## Coming from Roblox

| From | What changes | Is your game affected? |
| --- | --- | --- |
| December 2026 | Some phones show an ad before a free game starts | `core` waits until the player is really there. Do the same in your own code: nothing dangerous starts before that |
| 21 January 2027 | One of Roblox's answers about passes no longer contains the number | `core` already uses its own |
| 18 February 2027 | Player characters get new joints in older games too | Only if your code looks for `Motor6D` in a player's character |