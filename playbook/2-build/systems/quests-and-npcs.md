# Quests, tasks, codes and NPCs

**Open this when** players need daily tasks, goals, gift codes, scheduled hourly events, or branching dialogue with NPCs.
**Done when** a new player completes a first task naturally, returning players never lose streaks unfairly, and every dialogue branch validates cleanly on the server.

## 1. Tasks, goals, daily gifts & codes

- **Server observes directly:** No client request says "I finished task X." Other modules call `core.fire("picked", session, "apple", 1)` and tasks listen with `core.on`.
- **Day calculation:** `core.time() // 86400`. Only advance when the new day is **strictly greater** than the saved day (avoids double-claims across slightly skewed servers).
- **Claim order:** Mark claimed **first**, then pay. Auto-grant completed-but-unclaimed tasks when the day rolls over. Missing a day pauses a daily-gift streak rather than wiping it.
- **Daily rotation:**
```lua
local function today(all, count)
	local day, picked = core.time() // 86400, {}
	for place, one in all do
		if (place - 1 - day * count) % #all < count then table.insert(picked, one) end
	end
	return picked, day
end
```
- **Badges:** Call `BadgeService:AwardBadgeAsync` inside `pcall`; record owed badges in the save to retry on next join if Roblox fails.
- **Codes:** Store in `src/server/Game` (never `GameConfig`, which players can read). Track each code once per player, enforce expiry, rate-limit after 5 wrong guesses (60s cooldown), and log with `core.log("code", session, "HELLO")`.
- **Synchronized events:** `core.time() % 3600 < 300` activates the first 5 minutes of every hour across all servers with zero messaging.

Starter pace: 3 daily tasks (2m, 5m, full visit), 7-day cycling gift.

## 2. NPC dialogue

- Keep dialogue tables in `src/server/Game` so spoilers stay off clients. Assert at startup that every branch target exists.
- Track active NPC conversation and incrementing `turn` ID in `session.temp`. Client replies with `{ turn, answerIndex }` — ignores stale double-taps.
- Re-check requirements (e.g., item ownership) when the answer arrives. Mark one-time gifts in the save before granting.
- Start via `ProximityPrompt` within 10 studs (`core.near`); check twice a second in `tick` and close beyond 16 studs, on death, or on leave. Max 4 short options for phones.

## 3. Tests

Task completes exactly at target; 100 simultaneous claims pay once; day rollover grants yesterday's reward and backwards clock does nothing; valid/duplicate/expired/rate-limited codes; every dialogue branch reachable; double-tap stale `turn` rejected; walk-away closes talk.
