--!strict
-- Copy to your game as EventList.luau. Times are UTC. The two weekly slots are a starting
-- point: move them to when your own players are on.
local EventSchedule = require("./EventSchedule")

local list: { EventSchedule.Def } = {
  -- Automatic admin events: they run by themselves every week.
  {
    id = "admin_saturday",
    title = "Saturday Admin Event",
    kind = "admin",
    weekly = { day = "Saturday", hour = 22 },
    duration = 30 * 60,
    beats = { { at = 0, name = "sky_change" }, { at = 25 * 60, name = "finale" } },
    effects = { luck = 2 },
    rewards = { join = { kind = "Title", id = "SaturdayRegular" } },
  },
  {
    id = "admin_wednesday",
    title = "Midweek Admin Event",
    kind = "admin",
    weekly = { day = "Wednesday", hour = 22 },
    duration = 20 * 60,
    pool = { "item_rain", "giant_boss", "double_drops" },
    rewards = { join = { kind = "Gems", amount = 50 } },
    beatEvery = 5 * 60,
    effects = { cash = 2 },
  },
  -- One per update: set `at` to the release time (os.time of that moment, UTC).
  {
    id = "update_example",
    title = "Update Party",
    kind = "update",
    at = 1798322400, -- 2026-12-26 22:00 UTC
    duration = 60 * 60,
    announce = { 3600, 600, 60 },
    effects = { cash = 2 },
    rewards = { gift = { kind = "Gems", amount = 100 } },
  },
}

return list
