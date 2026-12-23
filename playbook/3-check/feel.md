# Does it feel good?

**Open this when** everything works and you want to call it finished, or somebody says "I don't get it" or "it's boring".
**Done when** somebody who knows nothing about the game answered every question below from the pictures alone, and every no is fixed.

A game can have every feature you planned while the player has no idea what is going on. You built it, so your own answers do not count. Give the pictures to a fresh agent and tell it nothing else. If you cannot start one, judge only what is in the picture.

## One press, two pictures

Do this for every button and every action of the first ten minutes.

```sh
./ro studio view phone
./ro studio start
./ro studio shot
./ro studio click LocalPlayer.PlayerGui.Hud.Buttons.Shop
./ro studio shot
```

- Take the second picture right after the press. First switch off what runs by itself, such as an automatic fight, or the picture shows things the press did not do. Play once more with everything on, because what starts by itself can spoil a moment.
- Press the way a player does: `click`, `press`, `walk`. Never start the action from code. That makes a dead button look alive.
- Write down what the game really did. Then give the fresh agent the two pictures and this:

> You have never seen this game. The first picture is just before one press, the second just after it. Use only what you see. Write "cannot tell" when the pictures do not show it.
> What just happened? What did the player get or lose? What would you do next?

Three right answers are a yes.

For a big moment run `./ro studio video --seconds 5` in the background and press while it records. Then look at it a tenth of a second at a time: the free program ffmpeg turns it into pictures. No video? Take three pictures right after each other.

## The questions

| Look at | How to test it | A yes |
| --- | --- | --- |
| The first screen | The first picture after `start` | It shows what the game is and what to do first. Only one thing asks for attention |
| Every press | Two pictures | All three answers are right |
| A press that cannot work: too expensive, locked, too far away | Two pictures | It says why and what is missing. If nothing changes, players think the game is broken |
| The next goal | A picture after 1, 5 and 10 minutes | What to go for, how far it is, and what you get for it |
| A big moment: a win, a new level, a rare find, a new place | Video | It fills the screen or a wide strip, says its name and stays about a second. Small things stay small |
| Paying a lot, or starting over | A picture before you say yes | What you give up and what you keep |
| Losing | Lose on purpose, one picture | Why it happened, and one thing that helps next time |
| Doing it again | The main action, twenty times in a row | It answers at once every time, and no window or message keeps coming back |
| Waiting | Count the seconds with nothing to do | Never more than ten in the first ten minutes |
| Coming back | A picture after `start` with a [save from yesterday](players.md#a-save-to-test-with) | Something grew or is new, and nobody gets the first lesson again |
| The words | Read each one aloud | A ten-year-old knows them all: "Big hits +50%", not "critical overdrive" |

## What an answer is worth

- A no is a hint. Look yourself before you change anything: maybe the click missed the button, or the picture came too early.
- A yes is worth less. We showed the same pictures twice, and 5 of 15 answers came out different. Ask two fresh agents and believe the stricter one.

## Then fix it

Start at the top of the table: whoever is lost on the first screen never sees the rest. After a change, take the same pictures again.

- A press without an answer: [effects and sound](../2-build/effects.md)
- Lost at the start: [the first minute](../2-build/first-minute.md)
- No idea what comes next: [what the player does](../1-idea/core-loop.md)
- Too much, too small, too many words: [screens](../2-build/screens.md)
- Too slow, or everything is cheap: [prices and rewards](../2-build/economy.md)

**Next:** let [pretend players](players.md) play all of it.
