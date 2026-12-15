---
type: workflow
status: active
updated: 2026-12-14
---

# Events: update events and automatic admin events

owner(2026-12-14): "Events setup for the next update + automatic admin events for people to look forward too." and, in the same brief to the worker: event-only rewards, a manual trigger limited to his user ids, no false or pushy countdowns, true odds when an event boosts luck on paid random items. Slot times and lengths below are `proposed(claude, 2026-12-14)`.

Modules: [`../modules/events/`](../modules/events/). Participation feeds [31 Achievements](31-achievements.md).

## What leading games do (looked at 2026-12-14)
From fan guides and Wikipedia, not seen in game by us; times move, so check before copying a slot.
- **Grow a Garden**: the developer runs a live "admin abuse" about an hour before the weekly Saturday update, plus a 30 minute midweek one. Sky changes, shops restock, rare mutations rain ([guide](https://mygagcalculator.com/grow-a-garden-admin-events-schedule)).
- **Steal a Brainrot**: twice a week (Tuesday "Taco Tuesday" and Saturday with the update), 30 to 45 minutes: item rains, lucky blocks, global luck, codes, the developer in chat ([guide](https://lootester.com/steal-a-brainrot-admin-abuse-guide)).
- The two ran theirs head to head in August 2025 and each passed 20 million players at once ([Wikipedia](https://en.wikipedia.org/wiki/Grow_a_Garden)).

What to take: a fixed weekly time people can plan around, one tied to the update, something new every few minutes, and a reward only for people who were there. Ours run by themselves, so a slot is never missed.

## 1. The standing schedule
Copy `EventList.example.luau` to `EventList.luau`.
- Two weekly `admin` events: Saturday 22:00 UTC (30 min) and Wednesday 22:00 UTC (20 min), away from the two giants' Saturday afternoon US slot. Move them once the game's own numbers show when players are on.
- `beats` fire at fixed seconds; `pool` + `beatEvery` pick a random-looking one. Every server computes the same moment and the same pick from server time, with no message between them.
- `effects` are multipliers the game reads (`luck`, `cash`, `drops`). The strongest live one wins; they do not stack.
- `rewards` can be claimed only while the event is live, once per player per run.

## 2. Every update gets one event
Add one `kind = "update"` entry with `at` = the release moment (unix seconds, UTC), its own reward, and the new content as its beats. Publish the build at least a day before `at`, so old servers have restarted and every server holds the same list. Old entries may stay; they never run again.

Outward posts need his yes first, as in [10 Update cadence](10-update-cadence.md): the Discord announcement, and a Roblox [Experience Event](https://create.roblox.com/docs/production/promotion/experience-events) (players press Notify Me). Draft both with the update.

## 3. Wire it
Modules go in `src/shared/OpenRo/` as in [31 step 3](31-achievements.md). Add `eventClaims = {}` to the profile template.

```lua
local EventSchedule = require(OpenRo.EventSchedule)
local events = require(OpenRo.EventService).new({
	schedule = EventSchedule.new(require(OpenRo.EventList)),
	ownerUserIds = OWNER_USER_IDS, -- the owner's Roblox account ids; empty means nobody
	hooks = {
		announce = function(def, occ, secondsLeft)
			Remotes.Notice:FireAllClients(`{def.title} starts in {EventSchedule.countdown(secondsLeft)}`)
		end,
		start = function(def, occ) Effects.open(def.id) end,
		beat = function(def, occ, name) Effects.run(name) end,
		stop = function(def, occ) Effects.close(def.id) end,
		state = function(snapshot) -- live events and the next one
			ReplicatedStorage:SetAttribute("OpenRoEvents", HttpService:JSONEncode(snapshot))
		end,
	},
})
events.start()
events.bindChat(game:GetService("TextChatService"))

-- When the player does the thing (here: was in the server during the event).
local function join(player, id)
	local profile = Data.profile(player)
	if profile then
		events.claim(profile.eventClaims, id, "join", function(reward)
			achievements.add(player, "admin_events", 1) -- once per run, not per rejoin
			return Rewards.give(player, reward)
		end)
	end
end
-- call join() for everyone in the start hook, and after a profile loads:
for _, live in events.live() do join(player, live.def.id) end

-- in the game's own roll or payout code
local luck = events.effect("luck")
```

The client reads the `OpenRoEvents` attribute and draws `EventSchedule.countdown(startsAt - workspace:GetServerTimeNow())` in a top banner; while live, the time left and what is boosted. Hooks run on their own thread, so an effect may wait. Call `stop` cleanup even if the effect already ended. A hook added for a new beat name is the only code an event needs.

## 4. Start or stop by hand
In chat, his accounts only: `/event start <id> [seconds of warning]` (default 60, at least 10) and `/event stop <id>`. It reaches every server: the change is stored in MemoryStore, a MessagingService message tells servers to read it, and each server also reads every 30 seconds in case the message is lost. `stop` with nothing live cancels that event's next run and the countdown moves to the one after. Cancelled or scheduled, a run cannot be started twice over.

## 5. Honest countdowns and odds
- A countdown only ever shows a run that is really scheduled. No restarting timers, no invented "ends soon", no "hurry" or "last chance" copy.
- If an event boosts luck on a **paid** random item (bought with Robux, or with currency that Robux can buy), the odds on screen must be the boosted ones, per outcome, adding to 100, before purchase ([Roblox policy](https://create.roblox.com/docs/production/monetization/paid-random-items)). Roll and display from the same table:
  ```lua
  local entries = EventSchedule.boost(Config.EGG, events.effect("luck")) -- rare rows marked boosted = true
  local shown = EventSchedule.percentages(entries) -- the odds panel
  local got = EventSchedule.pick(entries, rng:NextNumber()) -- the roll
  ```
  A game with its own luck formula builds the panel from that same formula. Refresh the panel when an event starts or ends.
- Keep the game's `PolicyService` check (`ArePaidRandomItemsRestricted`) on paid rolls.

## 6. Before it ships
- `lune run test_events.luau` in `modules/events`, plus the game's own test that loads its `EventList`.
- Engine check on the test game with [`roblox_cloud.py test`](23-update-run.md): the list loads and a manual start goes live.
- Play it: put a test entry a few minutes ahead, watch the banner count down, the event start, the reward arrive once, and the game go back to normal at the end. The chat command and the banner are only proven by a real player in Studio or live.
