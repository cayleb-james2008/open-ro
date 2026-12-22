# The daily round

**Open this when** you come back to a game, by yourself or because the person asked.
**Done when** `./ro today` has nothing left for you, and the person got one short message.

```sh
./ro today
```

It lists what needs doing, most important first, with the command for each. Do your list from the top. It covers the game, its page, its numbers, Discord and ads.

## If nothing is waiting

Make the game better. Always in this order:

1. **What the person said.** Their last words, and what is still open in `notes.md`.
2. **Broken.** Script errors that players ran into: `./ro stats`.
3. **Leaving.** The place where most people stop: [read the numbers](numbers.md).
4. **Seen.** Play the first five minutes yourself, on the phone's screen. Everything that made you wait, search or read twice.
5. **Asked for.** What several players want, from `./ro discord digest`. Somebody who would never play this kind of game does not decide where it goes.
6. **New.** One small thing from "Not in the first version" in `notes.md`.
7. **Prettier.** [Look and fix](../3-check/look.md) at the corner that got the least care.

One thing a day, finished and checked, is better than five half ones. Finished means: play it, fix what you find, then play it once more from the start. Before it goes to players: [is it ready?](../3-check/ready.md)

Every mistake that reached a player gets a test, so it cannot come back. The same one twice? Nothing new goes out until that test exists.

## The day after a new version

`./ro stats --days 1` before anything else. Any new script error, fewer minutes, fewer sales than on the same day a week ago? Go back first (`./ro publish --undo`), look for the reason after. More in [updates](updates.md).

## A good week

| Day | Do |
| --- | --- |
| Any day | Broken things first |
| Twice a week | One small, visible improvement |
| Friday or Saturday | The new version goes out, with a short post. Most people play at the weekend |
| Sunday | Look at the week: what got better, what did not, what is next |

Two big changes at the same time are a bad idea, because you never learn which one worked.

Once a month, look six weeks ahead:

- **What time of year is it then?** In December 2026, 101 of the 300 most played games had the season in their name. Begin two to three weeks before Halloween, Christmas or the summer: [events](events.md).
- **What does Roblox change?** Read [its announcements](https://devforum.roblox.com/c/updates/announcements/36) and write every date that touches the game into `notes.md`.

## The message

End with the note, and tell the person the same thing:

```sh
./ro today --note "The second island is open. 212 people played yesterday, 40 more than last Friday. Do you want the boat red or yellow?"
```

What changed, what players did, and one question at most. Numbers only if you have seen them. When nothing happened, say so in one line.

## Alone in the house

When the daily round runs while nobody is there:

- Stay inside the limits. No money beyond what was allowed.
- Do not publish something you could not test. Leave it ready and say so in the note.
- Never wait for an answer. Write the question in the note and go on with something else.
- No big change of direction. That is for the person to decide.
- Two tries that failed for the same reason are enough. Write down what you saw and do something else.

Set it up with `./ro schedule`, switch it off with `./ro schedule --off`.

Each round looks after one game: every game that is online and the one worked on last take turns.

A round the computer starts by itself (with claude or codex) can only change files in `my-games`. It cannot set a limit, connect an account or change the daily round. With codex it has no internet and no accounts either, so it only builds and checks. On a Mac it cannot start while the Open-Ro folder is in Desktop, Documents or Downloads.

When rounds fail, `./ro today` and `./ro start` say so. Tell the person, and help with it before anything else.