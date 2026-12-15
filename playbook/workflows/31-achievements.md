---
type: workflow
status: active
updated: 2026-12-14
---

# Achievements

owner(2026-12-14): "we need achievements and achievement workflows built into our games and open-ro workflows". Every game ships them. The rest of this file is `proposed(claude, 2026-12-14)`.

Modules: [`../modules/achievements/`](../modules/achievements/). Events that feed them: [32 Events](32-events.md).

## What leading games do (looked at 2026-12-14)
Badge lists and award counts come from Roblox's public badges API (`badges.roblox.com/v1/universes/<id>/badges`). Look again before designing a new game's list.

| Game | Badges | Shape |
|---|---|---|
| 99 Nights in the Forest | 52 | survival ladder (10, 20 ... 100 days), then one set per skill (Firemaking I to IV), plus a few secret names |
| Fisch | 66 | catch ladder (50 to 10,000) and a collection badge per area, then "Everything" |
| Grow a Garden | 22 | first purchases and first rare finds; its larger in-game achievement list pays XP and adds an event set ([wiki](https://growagarden.fandom.com/wiki/Achievements), not checked in game) |
| Anime Vanguards | 10 | rare feats and "met the developer" |
| Blox Fruits | 2 | the two world unlocks only |
| Steal a Brainrot | 0 | none |

So badges are optional to a hit. The part that carries play is the in-game list: a ladder on the core action, a collection goal per area, and a few secrets.

## 1. Write the list
Copy `AchievementList.example.luau` to `AchievementList.luau`. One row per goal. Ids never change once players have them.
- First session: two or three that land in the first minutes, `autoClaim = true`.
- A long ladder on the core action (open, catch, fight) and one on the best reached (floor, stage). Targets come from the [economy](01-economy-and-balance.md) pacing, so the top one is weeks away.
- A collection goal per area or set, a few `hidden` ones, and `admin_events` participation.
- Rewards are things the game already has: currency, a title, a cosmetic. A reward that is a random roll is still earned free, so it needs no purchase, and never costs Robux to claim.
- Every update adds goals for its new content. Players already past a target unlock it on their next join.

## 2. Badges (optional, free only)
- Roblox gives **5 free badges per game per day** (GMT); each one over that costs 100 Robux ([docs](https://create.roblox.com/docs/production/publishing/badges)). Never create a sixth and never confirm a Robux prompt. Need more: make them on later days.
- Spend them on moments worth showing on a profile: the first rare find, finishing a ladder, a secret, an event.
- Icon: 512x512, cropped to a circle, made by [02 Art](02-art-pipeline.md) and checked by `content-safety`.
- Put the id in `badgeId`. A goal without one works the same; add the id later and owners are awarded on their next join.

## 3. Wire it
Copy every non-example, non-test `.luau` from `modules/achievements` (and `modules/events`) into one folder, `src/shared/OpenRo/`, together with your two lists. The modules require each other by `./Name`, so keep them side by side. A game that already has its own achievements keeps its ids and saved claims: map them into the list and feed its totals with `reach`, or leave it and add only events.

Save data: add `achievements = {}` to the profile template (without it nothing is counted).

```lua
local OpenRo = game:GetService("ReplicatedStorage").Shared.OpenRo
local Achievements = require(OpenRo.Achievements)
local achievements = require(OpenRo.AchievementService).new({
	catalog = Achievements.new(require(OpenRo.AchievementList)),
	state = function(player)
		local profile = Data.profile(player) -- your saved profile, nil until loaded
		return profile and profile.achievements
	end,
	grant = function(player, reward) -- must not yield; false keeps it claimable
		return Rewards.give(player, reward)
	end,
	onUnlock = function(player, def)
		Remotes.Toast:FireClient(player, def.name)
	end,
})

achievements.load(player) -- once, after the profile loads
achievements.add(player, "opens", 1) -- where the thing happens, on the server
achievements.reach(player, "floor", profile.towerBest) -- totals the game already tracks
```

Remotes: `achievements.claim(player, id)` is safe to call with whatever the client sent; `achievements.view(player)` returns the rows for the screen. Rate-limit both like your other remotes. Count only things the server saw.

## 4. The screen
One button on the HUD with a red dot when something can be claimed. A list with a progress bar per goal, the reward shown on the row, Claim and Claim All, and a toast on unlock. Check phone and desktop ([13 UI](13-ui-taste-and-presets.md)).

## 5. Before it ships
- `lune run test_achievements.luau` in `modules/achievements`, plus the game's own test that loads its list.
- Real play: a new save gets its first unlock in the first minutes, claim pays once, rejoin keeps it, a phone can reach the claim button.
- Badges are only proven in a live server by a real player: check the profile after the first release and say so until then.
