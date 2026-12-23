# Top lists

**Open this when** the best of everybody should be seen: most wins, shortest time, this week.
**Done when** a better result is on the list within three minutes, a worse one changes nothing, and the game goes on when Roblox does not answer.

## Look at

- **RIVALS:** it shows off your win streak, so one good evening counts.
- **Blade Ball:** "Shoot for the leaderboard or play casually".

## The server makes sure

- Every number comes from the save. No request has a score in it.
- Without a result nobody is listed, and nobody whose `session.canSave` is false.
- Lists take [whole numbers](https://create.roblox.com/docs/reference/engine/classes/OrderedDataStore) only. A time is kept in thousandths: 61.5 seconds are 61500.
- The best one stays.

**In the save:** the score. A weekly list needs its own, with the week.

## Build it

| Seen by | How |
| --- | --- |
| everybody on this server | A folder `leaderstats` in the player, with an `IntValue`. Roblox shows it |
| everybody who ever played | An ordered data store, shown on a sign or in a menu |
| everybody, in Roblox's own list | The same store. The person [switches it on](https://create.roblox.com/docs/players/leaderboards#configure-a-leaderboard-in-creator-hub) once |

```lua
-- Keeps the best one, also when an older number arrives late. `score` is a whole number.
local function write(list, id, score, lowWins)
	local ran, problem = pcall(function()
		local store = DataStoreService:GetOrderedDataStore(list)
		store:UpdateAsync(tostring(id), function(old)
			local better = not old or (if lowWins then score < old else score > old)
			return if better then score else nil -- nil changes nothing
		end)
	end)
	if not ran then
		warn(problem)
	end
	return ran -- false: try again with the next round
end
```

Keep ordered stores in a file of their own. Read with `store:GetSortedAsync(false, 50):GetCurrentPage()`, and `true` where the lowest wins. An entry has the user id as `key`, the number as `value`. For names, ask `UserService:GetUserInfosByUserIdsAsync(ids)` once and remember them. Both in a `pcall`. A list for this week has the week in its name, `(core.time() // 86400 + 3) // 7`, new every Monday.

## Numbers to start with

Write what changed every 60 seconds and when somebody leaves. Read every 120 seconds, once for everybody. 50 places, at most five lists: Roblox [limits](https://create.roblox.com/docs/cloud-services/data-stores/error-codes-and-limits) both.

## What goes wrong

- **Somebody without a time was in first place.** The missing time was counted as 1. No result, no entry.
- **An older number arrives later** and replaces the better one. That is why the code compares.
- **Every player has the list read for them,** until Roblox says no. Read once and share it.
- **Names stand next to the wrong scores.** Roblox answers in any order. Match them by `Id`.
- **Last week is wiped.** Never empty a list: a new week has a new name.
- **A mistake puts a trillion coins on top,** and they stay. Set the highest number that can be real.

## Test it

The tests have no ordered store yet. Add `GetOrderedDataStore` next to `GetDataStore` in `tests/standins/Cloud.luau`, with `UpdateAsync` and `GetSortedAsync` on a table.

- Better, worse, better: the best one stays. The same for times, where lower wins.
- A player without a result is not on it.
- Roblox does not answer: the old list stays, and the number arrives later.
- Sunday to Monday: the new list is empty, the old one is still there.
