# Pretend players

**Open this when** the first version is ready, before every release, and when you cannot see your own mistakes any more.
**Done when** each of them said what they felt, the three worst things are fixed, and the same players played the new version.

You built the game, so you know where to click. A player does not. Be somebody who has never seen it.

## How

Build the version you want to give to people and play exactly that one. If your app can start a second agent, give the job to a fresh one that can open pictures. It gets only the text below and the game's name, never your explanation. If it cannot, do it yourself: use only what is in the pictures, never what you know from the code.

> You are a player, not a developer. Do not read any code or notes. Only look at the pictures and act like this person: PASTE ONE PERSON FROM BELOW.
> Start with `./ro studio view phone` and `./ro studio start`. Then up to 30 times: take a picture with `./ro studio shot`, say in one sentence what you think and feel and what you want to do next, and do one thing with `./ro studio walk`, `click` or `press`. Wait a second before the next picture, so you see what it did.
> Stop at the moment this person would leave. Ten steps in a row without anything good is such a moment.
> At the end say: what the game is about, the best moment, every moment you were confused or bored, why you stopped, and if you would come back tomorrow. Name the picture for each point.

## Who

| Player | Leaves when |
| --- | --- |
| **Mia, 9**, first time on Roblox, plays on a phone. Reads three words at most and presses everything that shines | she does not know where to go |
| **Leo, 12**, plays on the bus with one thumb, two minutes at a time | nothing fun happened in the first minute, or a menu does not close |
| **Sam, 11**, has seen a hundred games like this one and wants something to happen now | it feels slow, silent or like all the others |
| **Nora, 15**, played it yesterday and comes back | she has to learn it again, or nothing is new |
| **Ali, 17**, sometimes buys something in games they like | it is not clear what they get, or it pushes them |

Take Mia and Leo every time. Add the others for a release. Nora needs a save from yesterday.

## A save to test with

Studio keeps no progress. To see the game of somebody who played yesterday, or who owns everything, let `newSave` hand it out, and only in Studio:

```lua
newSave = function()
	if game:GetService("RunService"):IsStudio() then
		return { coins = 5000, trees = 12, version = 1 } -- only to test with, take it out again
	end
	return { coins = 0, trees = 1, version = 1 }
end,
```

Never leave out that `if`. Forget it once, and every new player starts rich.

## What to do with the answers

1. `./ro studio log` first, before you press stop. One script error can explain ten complaints.
2. Did each player reach the main thing of the game? If nobody did, you learned nothing about the game itself. Fix the start and let them play again.
3. Write down only what was in the pictures. "I did not see a button" counts, "there is a button in the code" does not. Sort it: stuck, then confused, then bored, then ugly.
4. Check a complaint before you change the game. "The button does nothing" is often wrong: the picture came too early, or the click landed a few pixels below a small button. Press it yourself.
5. Fix the three worst and let the same players play again. Did they get further?

They cannot tell you if the game is too hard: an agent needs seconds for one step, so it loses every quick fight. They cannot tell you either if people will love it. Only real people can: invite up to ten friends before the release ([go live](../4-launch/go-live.md)), watch where they stop, and say nothing.

**Next:** [does it feel good?](feel.md) looks at each press. [Make it as good as the best](polish.md) scores and sorts everything you found.
