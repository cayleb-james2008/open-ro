--!strict
-- Run from this folder: lune run test_achievements.luau
local serde = require("@lune/serde")
local Achievements = require("./Achievements")
local AchievementService = require("./AchievementService")
local example = require("./AchievementList.example")

local passed = 0
local function check(cond: any, msg: string)
  assert(cond, "TEST FAIL: " .. msg)
  passed += 1
end

local defs: { Achievements.Def } = {
  {
    id = "first",
    name = "First",
    metric = "opens",
    target = 1,
    reward = { kind = "Gems", amount = 5 },
    autoClaim = true,
  },
  { id = "ten", name = "Ten", metric = "opens", target = 10, reward = { kind = "Gems", amount = 50 }, badgeId = 111 },
  { id = "floor", name = "Floor", metric = "floor", target = 20, hidden = true },
}
local catalog = Achievements.new(defs)
Achievements.new(example)

local function rejects(bad: { any }, msg: string)
  check(not pcall(Achievements.new, bad), msg)
end
rejects({ defs[1], defs[1] }, "duplicate id is refused")
rejects({ { id = "a", name = "A", metric = "m", target = 0 } }, "target 0 is refused")
rejects({ { id = "a", name = "A", metric = "m", target = 1, badgeId = -1 } }, "bad badge id is refused")
rejects({ defs[2], { id = "b", name = "B", metric = "m", target = 1, badgeId = 111 } }, "shared badge id is refused")

-- Stand-ins at the outside edge only: the badge service and the reward wallet.
local owned: { [string]: boolean } = {}
local awards = 0
local badgesDown = false
local badges = {}
function badges.UserHasBadgeAsync(_self: any, userId: number, badgeId: number): boolean
  if badgesDown then
    error("503")
  end
  return owned[`{userId}:{badgeId}`] == true
end
function badges.AwardBadgeAsync(_self: any, userId: number, badgeId: number): boolean
  if badgesDown then
    error("503")
  end
  awards += 1
  owned[`{userId}:{badgeId}`] = true
  return true
end

local profiles: { [number]: any } = { [7] = {} }
local gems = 0
local walletOpen = true
local toasts: { string } = {}
local function newService()
  return AchievementService.new({
    catalog = catalog,
    state = function(player)
      return profiles[player.UserId]
    end,
    grant = function(_player, reward)
      if not walletOpen then
        return false
      end
      gems += reward.amount or 0
      return true
    end,
    onUnlock = function(_player, def)
      table.insert(toasts, def.id)
    end,
    badges = badges,
    spawn = function(fn)
      fn()
    end,
    clock = function()
      return 1000
    end,
  })
end
local service = newService()
local player = { UserId = 7 }

service.add({ UserId = 99 }, "opens", 1)
check(service.claim({ UserId = 99 }, "first") == false, "nothing happens before a profile loads")

service.add(player, "opens", 0 / 0)
service.add(player, "opens", -5)
service.add(player, "opens", math.huge)
check(profiles[7].counters.opens == nil, "bad amounts are ignored")

service.add(player, "opens", 1)
check(gems == 5 and toasts[1] == "first", "auto claim pays once on unlock")
check(service.claim(player, "first") == false, "cannot claim twice")
check(service.claim(player, "ten") == false, "cannot claim a locked goal")
check(service.claim(player, "nope") == false, "unknown id")
check(service.claim(player, { "ten" }) == false, "a table from a client is refused")

badgesDown = true
service.add(player, "opens", 9)
check(profiles[7].unlocked.ten == 1000, "ten unlocked")
check(awards == 0 and not profiles[7].badged.ten, "failed badge is not marked")

walletOpen = false
local ok, why = service.claim(player, "ten")
check(not ok and why == "grant_failed" and not profiles[7].claimed.ten, "refused grant stays claimable")
walletOpen = true
check(service.claim(player, "ten"), "claim pays")
check(gems == 55, "paid exactly once")

-- Rejoin: the save round-trips through JSON and the owed badge is awarded.
profiles[7] = serde.decode("json", serde.encode("json", profiles[7]))
badgesDown = false
service = newService()
service.load(player)
check(awards == 1 and profiles[7].badged.ten, "owed badge awarded on the next join")
service.load(player)
check(awards == 1 and gems == 55, "nothing paid or awarded again")

service.reach(player, "floor", 12)
service.reach(player, "floor", 8)
check(profiles[7].counters.floor == 12, "reach keeps the best")
local rows = service.view(player)
check(rows[3].name == "???" and rows[3].progress == 0, "hidden goal stays hidden")
service.reach(player, "floor", 25)
rows = service.view(player)
check(rows[3].name == "Floor" and rows[3].unlocked and rows[3].progress == 20, "shown once unlocked")

-- A goal added by an update unlocks for someone who already passed it.
local updated = Achievements.new({ defs[1], { id = "five", name = "Five", metric = "opens", target = 5 } })
local state = Achievements.state(profiles[7])
local fresh = updated:evaluate(state, 2000)
check(#fresh == 1 and fresh[1].id == "five", "update goals unlock retroactively")

print(string.format("[test_achievements] PASS (%d assertions)", passed))
