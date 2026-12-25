# Inventory and pets

**Open this when** players carry items (tools, food, keys, drops) or hatch/equip pets that follow and buff them.
**Done when** every item exists in exactly one place under concurrent requests, pets follow smoothly on phones, and displayed egg odds match the server roll.

## 1. Items (single-location rule)

An item is either **on the ground**, **in a bag**, or **used up**. Remove from the old location **first**, with zero yields in between. If using fails, refund it.

```lua
local function use(session, name)
	local bag, effect = session.save.bag, effects[name]
	if not effect or (bag[name] or 0) < 1 then return false end
	bag[name] = if bag[name] > 1 then bag[name] - 1 else nil
	core.changed(session)
	local ran, worked = xpcall(effect, warn, session)
	if not (ran and worked) then
		bag[name] = (bag[name] or 0) + 1
		core.changed(session)
	end
	return ran and worked
end
```

- **Drops & prompts:** Never trust `ProximityPrompt.Triggered` alone — check `core.near(session, part, reach)` and bag capacity first. Cap dropped items per player (e.g., 20) and expire after 120s.
- **Required keys:** If the owner leaves or dies, respawn the key at its origin.
- **Starter limits:** 20 bag slots (5 shown in bottom bar via `ui.place("bottom")`), 10-stud pickup reach. Keep unknown saved items intact across updates.

## 2. Pets and eggs

- **Save shape:** `pets = { { id = 7, kind = "cat", level = 1, with = true } }`. Filter any player-given pet names through `TextService:FilterStringAsync`.
- **Single odds table:** UI signs and server rolls read the exact same `GameConfig.egg` table. Chances must sum to 100.
- **Order of checks:** near egg -> bag space available -> deduct price -> roll & grant. Never charge before checking room.
- **Robux eggs:** Only allow when `session.noLuck == false` and follow [economy-and-shop](../economy-and-shop.md#4-paid-random-items-random--true-odds).
- **Smooth following:** Put an attribute like `Pets = "cat,fox"` on the player; each client renders the following models with a gentle hop (zero per-frame server replication, zero collision).
- **Additive bonuses:** `0.1 + 0.2 = 0.3` (decide once and keep consistent). When fusing 3 into 1, prefer unequipped pets first.

## 3. Starter numbers & tests

3 equipped pets, 60 max; common +5%, rarest +25%; first egg ~2 minutes of earnings.
Tests: concurrent use+drop (only one succeeds); two players grabbing same drop; full bag / 1 coin short; 10,000 simulated egg rolls match percentages; reload preserves equipped pets.
