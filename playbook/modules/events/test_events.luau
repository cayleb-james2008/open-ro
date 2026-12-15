--!strict
-- Run from this folder: lune run test_events.luau
local serde = require("@lune/serde")
local datetime = require("@lune/datetime")
local EventSchedule = require("./EventSchedule")
local EventService = require("./EventService")
local example = require("./EventList.example")

local passed = 0
local function check(cond: any, msg: string)
  assert(cond, "TEST FAIL: " .. msg)
  passed += 1
end

local function utc(month: number, day: number, hour: number, minute: number?): number
  return datetime.fromUniversalTime({
    year = 2026,
    month = month,
    day = day,
    hour = hour,
    minute = minute or 0,
    second = 0,
  }).unixTimestamp
end

local defs: { EventSchedule.Def } = {
  {
    id = "sat",
    title = "Saturday",
    kind = "admin",
    weekly = { day = "Saturday", hour = 22 },
    duration = 1800,
    beats = { { at = 0, name = "open" }, { at = 600, name = "boss" } },
    effects = { luck = 2 },
    rewards = { join = { kind = "Gems", amount = 10 } },
  },
  {
    id = "mini",
    title = "Mini",
    kind = "admin",
    every = { seconds = 14400 },
    duration = 300,
    pool = { "a", "b", "c" },
    beatEvery = 60,
    effects = { luck = 1.5 },
  },
  { id = "party", title = "Party", kind = "update", at = utc(12, 26, 18), duration = 3600 },
}
local schedule = EventSchedule.new(defs)
EventSchedule.new(example)
check(example[3].at == utc(12, 26, 22), "the example's date matches its comment")

local function rejects(bad: { any }, msg: string)
  check(not pcall(EventSchedule.new, bad), msg)
end
rejects({ { id = "x", title = "X", kind = "admin", duration = 60 } }, "no timing is refused")
rejects(
  { { id = "x", title = "X", kind = "admin", duration = 60, at = 1, every = { seconds = 100 } } },
  "two timings are refused"
)
rejects(
  { { id = "x", title = "X", kind = "admin", duration = 60, weekly = { day = "Caturday", hour = 1 } } },
  "bad day"
)
rejects({ { id = "x", title = "X", kind = "admin", duration = 100, every = { seconds = 100 } } }, "no gap between runs")
rejects({ defs[1], defs[1] }, "duplicate id")

-- Time math. 19 December 2026 is a Saturday.
local sat = utc(12, 19, 22)
check(EventSchedule.activeAt(defs[1], sat - 1) == nil, "not on a second early")
local first = EventSchedule.activeAt(defs[1], sat)
check(first and first.startsAt == sat and first.key == `sat@{sat}`, "starts on the second")
check(EventSchedule.activeAt(defs[1], sat + 1799.5), "on to the last second")
check(EventSchedule.activeAt(defs[1], sat + 1800) == nil, "over at the end")
local following = EventSchedule.nextAfter(defs[1], sat)
check(following and following.startsAt == sat + 7 * 86400, "next week")
local upcoming = EventSchedule.nextAfter(defs[1], sat - 30)
check(upcoming and upcoming.startsAt == sat, "counts down to the right Saturday")
local bounded: EventSchedule.Def = {
  id = "w",
  title = "W",
  kind = "update",
  weekly = { day = "Saturday", hour = 22 },
  duration = 60,
  from = sat,
  untilAt = sat + 86400,
}
local b = EventSchedule.nextAfter(bounded, sat - 30 * 86400)
check(b and b.startsAt == sat, "nothing before from")
check(
  EventSchedule.nextAfter(bounded, sat) == nil and EventSchedule.activeAt(bounded, sat + 7 * 86400) == nil,
  "nothing after untilAt"
)

local occ = EventSchedule.activeAt(defs[2], 14400 * 100)
assert(occ)
local one, two = EventSchedule.beats(defs[2], occ), EventSchedule.beats(defs[2], occ)
check(#one == 5 and serde.encode("json", one) == serde.encode("json", two), "every server draws the same beats")
local seen: { [string]: boolean } = {}
for run = 1, 30 do
  local each = EventSchedule.activeAt(defs[2], 14400 * run)
  assert(each)
  for _, beat in EventSchedule.beats(defs[2], each) do
    seen[beat.name] = true
  end
end
check(seen.a and seen.b and seen.c, "the pool varies between runs")

-- Odds shown equal odds rolled, checked against many real rolls.
local entries = { { id = "common", weight = 98 }, { id = "rare", weight = 2, boosted = true } }
local boosted = EventSchedule.boost(entries, 3)
local percent = EventSchedule.percentages(boosted)
check(math.abs(percent[2].percent - 6 / 104 * 100) < 1e-9, "3x luck on 2 in 100 is 6 in 104, not 6 in 100")
check(math.abs(percent[1].percent + percent[2].percent - 100) < 1e-9, "adds up to 100")
local rares = 0
for i = 0, 103999 do
  if EventSchedule.pick(boosted, i / 104000) == "rare" then
    rares += 1
  end
end
check(math.abs(rares / 104000 * 100 - percent[2].percent) < 0.01, "rolls match the shown odds")
check(entries[2].weight == 2, "boost does not change the game's table")

check(
  EventSchedule.countdown(249) == "4:09"
    and EventSchedule.countdown(3900) == "1h 05m"
    and EventSchedule.countdown(183600) == "2d 3h",
  "countdown text"
)
check(EventSchedule.countdown(-4) == "0:00", "never negative")

-- Two servers sharing one clock, one memory store and one message bus.
local now = utc(12, 18, 12)
local shared: any = nil
local storeDown = false
local store = {
  get = function(): any
    if storeDown then
      error("memory store down")
    end
    return if shared then serde.decode("json", shared) else nil
  end,
  update = function(transform: (any) -> any)
    if storeDown then
      error("memory store down")
    end
    local nextValue = transform(if shared then serde.decode("json", shared) else nil)
    if nextValue ~= nil then
      shared = serde.encode("json", nextValue)
    end
  end,
}
local listeners: { () -> () } = {}
local dropMessages = false
local function server(log: { string })
  local bus = {
    publish = function()
      if not dropMessages then
        for _, poke in listeners do
          poke()
        end
      end
    end,
    subscribe = function(poke: () -> ())
      table.insert(listeners, poke)
    end,
  }
  local service = EventService.new({
    schedule = schedule,
    ownerUserIds = { 42 },
    clock = function()
      return now
    end,
    bus = bus,
    store = store,
    hooks = {
      announce = function(def, _, left)
        table.insert(log, `soon:{def.id}:{left}`)
      end,
      start = function(def)
        table.insert(log, `start:{def.id}`)
      end,
      beat = function(def, _, name)
        table.insert(log, `beat:{def.id}:{name}`)
      end,
      stop = function(def)
        table.insert(log, `stop:{def.id}`)
      end,
    },
  })
  bus.subscribe(service.refresh)
  service.refresh()
  return service
end
local function has(log: { string }, line: string): number
  local n = 0
  for _, entry in log do
    if entry == line then
      n += 1
    end
  end
  return n
end

local logA: { string }, logB: { string } = {}, {}
local a, c = server(logA), server(logB)

now = sat - 600
a.step()
a.step()
now = sat - 60
a.step()
check(has(logA, "soon:sat:600") == 1 and has(logA, "soon:sat:60") == 1, "each warning once, with the true time left")
now = sat
a.step()
c.step()
a.step()
check(has(logA, "start:sat") == 1 and has(logB, "start:sat") == 1, "both servers start on the same second")
check(has(logA, "beat:sat:open") == 1, "opening beat")
check(a.effect("luck") == 2 and a.effect("cash") == 1, "effects of what is live")
local logLate: { string } = {}
local late = server(logLate)
now = sat + 700
late.step()
a.step()
check(has(logLate, "beat:sat:boss") == 1 and has(logLate, "beat:sat:open") == 0, "a late server joins the current beat")
check(has(logA, "beat:sat:boss") == 1, "second beat")

local claims: { [string]: number } = {}
local gems = 0
local function pay(reward: EventSchedule.Reward): boolean
  gems += reward.amount or 0
  return true
end
check(a.claim(claims, "sat", "join", pay), "claim while live")
check(a.claim(claims, "sat", "join", pay) == false, "once per run")
check(c.claim(claims, "sat", "join", pay) == false, "the save blocks it on another server too")
check(a.claim(claims, "sat", "nope", pay) == false, "unknown reward")
now = sat + 1800
a.step()
check(has(logA, "stop:sat") == 1 and a.effect("luck") == 1, "ends on time")
check(a.claim(claims, "sat", "join", pay) == false and gems == 10, "no event reward after the window")
now = sat + 7 * 86400
local other: { [string]: number } = {}
check(a.claim(claims, "sat", "join", pay) and gems == 20, "claimable again next week")
check(a.claim(other, "sat", "join", function()
  return false
end) == false and next(other) == nil, "refused grant stays claimable")

-- Manual trigger: the owner only.
now = utc(12, 21, 12)
logA, logB = {}, {}
listeners = {}
a, c = server(logA), server(logB)
check(a.command(7, "/event start sat") == false and shared == nil, "a player cannot start an event")
check(select(2, a.trigger(42, "start", "nope")) == "unknown_event", "unknown event")
check(select(2, a.trigger(42, "start", "sat", 1)) == "bad_lead", "needs a warning time")
check(select(2, a.command(42, "/event start sat soon")) == "bad_lead", "lead must be a number")
check(a.command(42, "/event start sat 30"), "owner starts it")
check(c.snapshot().next and (c.snapshot().next :: any).startsAt == now + 30, "the other server heard: same start time")
check(select(2, a.trigger(42, "start", "sat")) == "already_on_or_due", "no second run on top")
now += 30
a.step()
c.step()
check(has(logA, "start:sat") == 1 and has(logB, "start:sat") == 1, "manual event starts everywhere together")
dropMessages = true
check(a.command(42, "/event stop sat"), "owner stops it")
a.step()
c.step()
check(has(logA, "stop:sat") == 1 and has(logB, "stop:sat") == 0, "a lost message leaves the other server running")
c.refresh()
c.step()
check(has(logB, "stop:sat") == 1, "until its next read")
dropMessages = false

-- Cancel the next scheduled run: the countdown moves on, it does not lie.
check((a.snapshot().next :: any).id ~= "sat" or (a.snapshot().next :: any).startsAt == utc(12, 26, 22), "setup")
check(a.command(42, "/event stop sat"), "cancel the coming Saturday")
local nextSat = nil
for _, entry in schedule:upcoming(now, store.get()) do
  if entry.def.id == "sat" then
    nextSat = entry.occ.startsAt
  end
end
check(nextSat == utc(1, 2, 22) + 365 * 86400, "cancelled run is skipped")
now = utc(12, 26, 22)
table.clear(logA)
a.step()
check(has(logA, "start:party") == 0 and has(logA, "start:sat") == 0, "cancelled run never starts")

storeDown = true
check(select(2, a.trigger(42, "start", "mini")) == "store_failed", "store outage is reported")
a.refresh()
now = utc(1, 2, 22) + 365 * 86400
a.step()
check(has(logA, "start:sat") == 1, "scheduled events keep running through a store outage")

-- A hook that waits (a long item rain) must not hold up the clock.
local order: { string } = {}
local busy = EventService.new({
  schedule = EventSchedule.new({ defs[1] }),
  ownerUserIds = {},
  clock = function()
    return now
  end,
  bus = { publish = function() end, subscribe = function() end },
  store = store,
  hooks = {
    start = function()
      coroutine.yield()
      table.insert(order, "never resumed")
    end,
    beat = function()
      table.insert(order, "beat")
    end,
  },
})
now = utc(1, 9, 22) + 365 * 86400
busy.step()
check(table.concat(order, ",") == "beat", "a waiting hook does not block the next one")

print(string.format("[test_events] PASS (%d assertions)", passed))
