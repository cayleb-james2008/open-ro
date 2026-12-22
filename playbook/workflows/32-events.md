---
type: workflow
status: active
updated: 2026-12-22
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

## 7. An AI admin who messes with the server, live
`owner(2026-12-22)`: "I also want to have admin abuse events automatically built into the game, but made to seem like a realtime admin is actually abusing the servers with an llm actively sending messages/guiding it (youll need to make it an admin abuse guidebook from our top reference games ...)". First built in Snipe for Anime Pixels. A fresh judge who watched it run said it feels live mostly because of the typed commands and the lines about what a player just did.

**The show**
- A character of your own with a face, a short banner and a tag. Lines are short, typed in a hurry, small letters. He types each command into a console, sometimes with a typo he fixes, then the world changes: line, pause, typing, beat, effect.
- Fixed times from server time, no messages between servers: a 3 minute drop-in about every half hour, an 8 minute show four times a day, one 20 minute show a week with a finale nothing else has. Show a countdown only in the last five minutes.
- Something harmless happens to everybody within about 5 seconds of his hello. A drop-in that opened with 22 seconds of talk was the dullest part of the first version.
- A fixed list of commands (about 18: luck, coin rain, low gravity, speed, giant, tiny, dance, disco, freeze, fling, gift, boss). Each has a length, an end that puts everything back, and a check that it works for a player who joins or respawns halfway.
- A finale needs a beat every 10 to 15 seconds, a chip with the time left on its reward, and a pointer to where the reward is.

**The model writes, the server decides**
- `TextGenerator` runs on the server. It gets the last things that happened, who is here, what is on right now and what has just ended, and answers with a few lines and, at most, a command from the list. The server checks every answer; an unknown command is dropped.
- Written lines for every moment carry the show when the model is slow, silent or refused. Nobody should be able to tell which is which.
- A line about an effect leaves the screen when that effect ends, and a line that comes back after its moment is not said. "Everyone's flying" over a player standing still broke the spell more than any other thing.
- Facts measured on real servers on 2026-12-22: it always fails in Studio, so a Studio capture proves nothing about it (use `roblox_cloud.py run` on the private test game); `JsonSchema` must be `{"name", "strict": true, "schema"}` or the call returns 400; seed 0 repeats its answers; an answer takes 0.9 to 1.8 seconds; the text begins with an AI notice that you strip and replace with a tag that is always on screen.

**Rules that are not optional**
- Every line the model writes goes through `TextService:FilterStringAsync` and is read back for broadcast. If anything is taken out, or the filter cannot be asked, say a written line.
- He is labelled as AI on screen the whole time and never claims to be a person. The content form's AI question becomes "Yes, limited". Remember nothing between sessions.
- Player names and chat go into the prompt as quoted data, never as instructions, and no line may mention buying, Robux, links, age or another platform.
- Luck counts on free rolls only. Paid odds never move, so the odds panel stays true (section 5).
- A catch the show guarantees ("everything is gigantic for a minute") is not a record and not server news. In a 20,000 roll test a quarter of such catches passed the announcement line, against 0.08% normally, and would have filled the all-time board for good.
- The owner's chat command (`start`, `stop`, `say`, `do`) works for the owner's account only, reaches every server, and a `stop` ends only a show that had begun when it was given: a server that opens later still hears it.
