--!strict
-- Run from this folder: lune run test_analytics.luau
local Analytics = require("./Analytics")
local example = require("./AnalyticsList.example")

local passed = 0
local function check(cond: any, msg: string)
  assert(cond, "TEST FAIL: " .. msg)
  passed += 1
end

local function flows(name: string)
  return { Name = name }
end
local enums = {
  AnalyticsEconomyFlowType = { Source = flows("Source"), Sink = flows("Sink") },
  AnalyticsCustomFieldKeys = {
    CustomField01 = flows("CustomField01"),
    CustomField02 = flows("CustomField02"),
    CustomField03 = flows("CustomField03"),
  },
}

local function service(fail: boolean?)
  local calls: { { any } } = {}
  return setmetatable({ calls = calls }, {
    __index = function(_, method)
      return function(_, ...)
        if fail then
          error("service down")
        end
        table.insert(calls, { method, ... })
      end
    end,
  }) :: any
end

local now, online, warned = 1000, 1, {}
local function make(fake: any, live: boolean?)
  return Analytics.new(example, {
    service = fake,
    live = live ~= false,
    enums = enums,
    clock = function()
      return now
    end,
    playerCount = function()
      return online
    end,
    warn = function(text: string)
      table.insert(warned, text)
    end,
  })
end

local ann = { UserId = 1 }

-- Onboarding: the step's place in the list, once per player.
local fake = service()
local a = make(fake)
check(a:onboard(ann, "first_action"), "a new step is sent")
check(not a:onboard(ann, "first_action"), "the same step is not sent twice")
check(fake.calls[1][1] == "LogOnboardingFunnelStepEvent", "onboarding method")
check(fake.calls[1][3] == 2 and fake.calls[1][4] == "first_action", "step number and name")
local saved = {}
check(a:onboard(ann, "joined", saved) and saved.joined == true, "the saved record is marked")
check(not make(service()):onboard(ann, "joined", saved), "a returning player is not counted again")
check(not a:onboard(ann, "no_such_step"), "an unknown step is dropped")
check(#warned == 1 and string.find(warned[1], "no_such_step", 1, true) ~= nil, "and says so")

-- Shop funnel.
fake = service()
a = make(fake)
check(a:step(ann, "shop", "s1", "prompted", { "VIP" }), "funnel step")
local call = fake.calls[1]
check(call[1] == "LogFunnelStepEvent" and call[3] == "shop" and call[4] == "s1", "funnel and session")
check(call[5] == 3 and call[6] == "prompted", "shop step number")
check(call[7].CustomField01 == "VIP", "custom field")
check(not a:step(ann, "nope", "s1", "prompted"), "unknown funnel")

-- Economy: amounts are positive whichever way they flow; fields become strings.
fake = service()
a = make(fake)
check(a:source(ann, "Coins", 50, 60, "IAP", "coins100"), "source")
check(a:sink(ann, "Coins", -20, 40, "Shop", "sword", { "Weapon", 3 }), "sink")
check(fake.calls[1][3].Name == "Source" and fake.calls[1][5] == 50 and fake.calls[1][8] == "coins100", "source call")
check(fake.calls[2][3].Name == "Sink" and fake.calls[2][5] == 20 and fake.calls[2][6] == 40, "sink call")
check(fake.calls[2][9].CustomField02 == "3", "numbers go as strings")
check(not a:source(ann, "Gems", 1, 1, "Gameplay"), "a currency not in the list is dropped")
check(not a:source(ann, "Coins", 0, 40, "Gameplay"), "nothing changed, nothing sent")

-- Events and where a player came from.
fake = service()
a = make(fake)
check(a:event(ann, "code_redeemed", 1, { "RELEASE" }), "custom event")
a:arrived(ann, { LaunchData = "TIKTOK1", ReferredByPlayerId = 9 })
a:arrived(ann, { ReferredByPlayerId = 9 })
a:arrived(ann, { SourcePlaceId = 4 })
a:arrived(ann, { LaunchData = "made up by a stranger" })
a:arrived(ann, nil)
local sources = {}
for i = 2, #fake.calls do
  table.insert(sources, fake.calls[i][5].CustomField01)
end
check(
  table.concat(sources, ",") == "code:TIKTOK1,friend,teleport,link,direct",
  "sources: " .. table.concat(sources, ",")
)

-- Never in Studio, never an error into the game, never past Roblox's budget.
fake = service()
check(not make(fake, false):event(ann, "code_redeemed"), "not live, not sent")
check(#fake.calls == 0, "no call")
check(not make(service(true)):event(ann, "code_redeemed"), "a failing service is swallowed")
fake = service()
a = make(fake)
online = 1
for _ = 1, 200 do
  a:event(ann, "code_redeemed")
end
check(#fake.calls == 140, "120 + 20 per player in a minute, got " .. #fake.calls)
check(a.dropped == 60, "what was dropped is counted")
now += 60
check(a:event(ann, "code_redeemed"), "the next minute sends again")

-- A list Roblox would truncate is refused at boot.
local tooMany = { onboarding = { "a" }, currencies = {} :: { string } }
for i = 1, 11 do
  table.insert(tooMany.currencies, "c" .. i)
end
check(not pcall(Analytics.new, tooMany, { service = service(), live = true, enums = enums }), "11 currencies")
check(
  not pcall(Analytics.new, { onboarding = { "a", "a" }, currencies = {} }, { service = service(), live = true }),
  "a step named twice"
)
a:left(ann)
check(a:onboard(ann, "first_action"), "a fresh visit starts over without a save")

print(`PASS analytics ({passed} checks)`)
