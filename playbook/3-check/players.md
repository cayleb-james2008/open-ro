# Pretend players (blind playtesting)

**Open this when** the first playable slice works, before every release, or when you have gone blind to your own game's flaws.
**Done when** blind subagents have played through without seeing code, the three worst real issues are fixed, and the same personas re-tested the fix.

You built the game, so you know where to click. Spawn a **fresh fast/cheap subagent** (when your host supports subagents) that can view images. Give it ONLY the prompt below, the game name, and **zero code or notes**.

## Blind player prompt

> You are a player, not a developer. Do not read any code or notes. Use only the pictures and act as: **PASTE ONE PERSONA BELOW**.
> Run `./ro studio view phone` and `./ro studio start`. Up to 30 times: take a picture (`./ro studio shot`), write one sentence saying what you think/feel/want to do next, and perform one player action (`./ro studio walk`, `click`, or `press`). Wait 1 second before the next shot.
> Stop the moment this persona would quit (10 steps with nothing rewarding is a quit).
> Finish with: what the game is about, the best moment, every point of confusion or boredom, why you stopped, and whether you would return tomorrow. Cite the picture for every point.

## Personas

| Player | Quits when |
| --- | --- |
| **Mia, 9** (phone, first time on Roblox, reads <=3 words, taps shiny things) | she does not know where to go |
| **Leo, 12** (one thumb on the bus, 2-minute sessions) | nothing fun in minute 1, or a menu won't close |
| **Sam, 11** (played 100 similar games) | feels slow, silent, or generic |
| **Nora, 15** (returning player with yesterday's save) | forced through tutorial again, or nothing grew/changed |
| **Ali, 17** (occasional spender) | unclear what a pass/product gives, or pushy popups |

Run **Mia** and **Leo** on every milestone. Add **Sam**, **Nora** (with a Studio-only `yesterday` save), and **Ali** before launch.

## Studio-only test saves

```lua
newSave = function()
	if game:GetService("RunService"):IsStudio() then
		return { coins = 5000, trees = 12, version = 1 } -- Studio only; remove test overrides before shipping
	end
	return { coins = 0, trees = 1, version = 1 }
end,
```

Never omit `RunService:IsStudio()`.

## Acting on findings

1. Check `./ro studio log` **before** stopping — one script error often explains ten complaints.
2. Sort findings: **stuck -> confused -> bored -> ugly**.
3. Reproduce complaints yourself before changing code (a missed click or early screenshot is not a game bug).
4. Fix the top three and re-run the same personas.

Note: blind agents cannot judge real-time reaction difficulty (each step takes seconds) or true fun. Invite up to 10 friends once ready ([go live](../4-launch/go-live.md)) and watch silently.
