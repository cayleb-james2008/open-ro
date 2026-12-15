--!strict
-- Copy to your game as AchievementList.luau and edit. One row per goal; ids never change
-- once players have them. Leave badgeId off until the badge exists.
local Achievements = require("./Achievements")

local list: { Achievements.Def } = {
  -- First session: these should land in the first few minutes.
  {
    id = "first_open",
    name = "First Pull",
    metric = "opens",
    target = 1,
    reward = { kind = "Gems", amount = 25 },
    autoClaim = true,
  },
  { id = "opens_100", name = "Open 100", metric = "opens", target = 100, reward = { kind = "Gems", amount = 100 } },
  {
    id = "opens_10000",
    name = "Open 10,000",
    metric = "opens",
    target = 10000,
    reward = { kind = "Title", id = "Collector" },
  },
  -- A best the game already tracks: feed it with service.reach.
  { id = "floor_20", name = "Reach floor 20", metric = "floor", target = 20, reward = { kind = "Gems", amount = 50 } },
  -- Event participation, counted from the event's onStart hook.
  {
    id = "admin_events_5",
    name = "Join 5 admin events",
    metric = "admin_events",
    target = 5,
    reward = { kind = "Title", id = "Regular" },
  },
}

return list
