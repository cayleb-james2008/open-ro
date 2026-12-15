--!strict
-- Event times worked out from server time alone, so every server starts the same event at
-- the same second without talking to each other. All times are UTC unix seconds.
-- Pure Luau, so it runs on server, client and under Lune.

export type Reward = { kind: string, amount: number?, id: string? }

export type Def = {
  id: string,
  title: string,
  kind: "admin" | "update",
  duration: number, -- seconds
  -- Exactly one of these three:
  weekly: { day: string, hour: number, minute: number? }?, -- UTC
  every: { seconds: number, offset: number? }?,
  at: number?, -- one start time (a new update's event)
  from: number?, -- weekly/every: no starts before this
  untilAt: number?, -- weekly/every: no starts at or after this
  announce: { number }?, -- seconds before the start; default 10 min and 1 min
  beats: { { at: number, name: string } }?, -- what happens at N seconds in
  pool: { string }?, -- random-looking beats, the same pick on every server
  beatEvery: number?,
  effects: { [string]: number }?, -- e.g. { luck = 2, cash = 3 }
  rewards: { [string]: Reward }?, -- only claimable while the event is live
}

export type Occurrence = { id: string, key: string, startsAt: number, endsAt: number }
export type Live = { def: Def, occ: Occurrence }
export type Overrides = {
  manual: { [string]: { startsAt: number, endsAt: number } }?,
  cancelled: { [string]: number }?, -- occurrence key -> its end
}
export type Beat = { at: number, name: string }

local DAYS = { Sunday = 0, Monday = 1, Tuesday = 2, Wednesday = 3, Thursday = 4, Friday = 5, Saturday = 6 }
local WEEK = 7 * 24 * 3600

local EventSchedule = {}
local Schedule = {}
Schedule.__index = Schedule

export type Schedule = typeof(setmetatable({} :: { list: { Def }, byId: { [string]: Def } }, Schedule))

local function occurrence(def: Def, startsAt: number): Occurrence
  return { id = def.id, key = `{def.id}@{startsAt}`, startsAt = startsAt, endsAt = startsAt + def.duration }
end

local function period(def: Def): (number?, number)
  local weekly = def.weekly
  if weekly then
    -- 1 January 1970 was a Thursday.
    local day = (DAYS :: any)[weekly.day]
    return WEEK, ((day - DAYS.Thursday) % 7) * 86400 + weekly.hour * 3600 + (weekly.minute or 0) * 60
  end
  local every = def.every
  if every then
    return every.seconds, every.offset or 0
  end
  return nil, 0
end

local function inBounds(def: Def, startsAt: number): boolean
  return (def.from == nil or startsAt >= def.from) and (def.untilAt == nil or startsAt < def.untilAt)
end

-- The scheduled run that is on at this moment, if any.
function EventSchedule.activeAt(def: Def, now: number): Occurrence?
  local length, offset = period(def)
  local startsAt: number
  if length then
    startsAt = offset + math.floor((now - offset) / length) * length
    if not inBounds(def, startsAt) then
      return nil
    end
  else
    startsAt = def.at :: number
  end
  if now >= startsAt and now < startsAt + def.duration then
    return occurrence(def, startsAt)
  end
  return nil
end

-- The next scheduled start strictly after now. A countdown is only ever built from this,
-- so it always points at something that will really happen.
function EventSchedule.nextAfter(def: Def, now: number): Occurrence?
  local length, offset = period(def)
  if not length then
    local at = def.at :: number
    return if at > now then occurrence(def, at) else nil
  end
  local n = math.floor((now - offset) / length) + 1
  if def.from then
    n = math.max(n, math.ceil((def.from - offset) / length))
  end
  local startsAt = offset + n * length
  return if inBounds(def, startsAt) then occurrence(def, startsAt) else nil
end

function EventSchedule.new(defs: { Def }): Schedule
  local byId: { [string]: Def } = {}
  for index, def in defs do
    assert(
      type(def.id) == "string" and def.id:match("^[%w_%-]+$"),
      `event #{index}: id must be letters, numbers, _ or -`
    )
    assert(byId[def.id] == nil, `event id "{def.id}" is used twice`)
    assert(type(def.title) == "string" and def.title ~= "", `{def.id}: no title`)
    assert(def.kind == "admin" or def.kind == "update", `{def.id}: kind must be "admin" or "update"`)
    assert(type(def.duration) == "number" and def.duration > 0, `{def.id}: duration must be above 0`)
    local timings = (if def.weekly then 1 else 0) + (if def.every then 1 else 0) + (if def.at then 1 else 0)
    assert(timings == 1, `{def.id}: set exactly one of weekly, every, at`)
    if def.weekly then
      assert((DAYS :: any)[def.weekly.day], `{def.id}: unknown day "{def.weekly.day}"`)
      assert(def.weekly.hour >= 0 and def.weekly.hour < 24, `{def.id}: hour must be 0-23 (UTC)`)
    end
    local length = period(def)
    if length then
      assert(def.duration < length, `{def.id}: lasts as long as its own repeat`)
    end
    if def.pool then
      assert(#def.pool > 0 and (def.beatEvery or 0) > 0, `{def.id}: a pool needs beatEvery`)
    end
    byId[def.id] = def
  end
  return setmetatable({ list = defs, byId = byId }, Schedule)
end

local function cancelled(overrides: Overrides?, key: string): boolean
  return overrides ~= nil and overrides.cancelled ~= nil and overrides.cancelled[key] ~= nil
end

-- Everything live right now: scheduled runs plus manual ones, minus cancelled ones.
function Schedule.active(self: Schedule, now: number, overrides: Overrides?): { Live }
  local live: { Live } = {}
  for _, def in self.list do
    local occ = EventSchedule.activeAt(def, now)
    if occ and cancelled(overrides, occ.key) then
      occ = nil
    end
    local manual = overrides and overrides.manual and overrides.manual[def.id]
    if not occ and manual and now >= manual.startsAt and now < manual.endsAt then
      local own =
        { id = def.id, key = `{def.id}@{manual.startsAt}`, startsAt = manual.startsAt, endsAt = manual.endsAt }
      if not cancelled(overrides, own.key) then
        occ = own
      end
    end
    if occ then
      table.insert(live, { def = def, occ = occ })
    end
  end
  return live
end

-- The next run of each event, soonest first.
function Schedule.upcoming(self: Schedule, now: number, overrides: Overrides?): { Live }
  local soon: { Live } = {}
  for _, def in self.list do
    local occ = EventSchedule.nextAfter(def, now)
    while occ and cancelled(overrides, occ.key) do
      occ = EventSchedule.nextAfter(def, occ.startsAt)
    end
    local manual = overrides and overrides.manual and overrides.manual[def.id]
    if manual and manual.startsAt > now and (not occ or manual.startsAt < occ.startsAt) then
      local key = `{def.id}@{manual.startsAt}`
      if not cancelled(overrides, key) then
        occ = { id = def.id, key = key, startsAt = manual.startsAt, endsAt = manual.endsAt }
      end
    end
    if occ then
      table.insert(soon, { def = def, occ = occ })
    end
  end
  table.sort(soon, function(a, b)
    return a.occ.startsAt < b.occ.startsAt
  end)
  return soon
end

-- The beats of one run in time order.
function EventSchedule.beats(def: Def, occ: Occurrence): { Beat }
  local beats: { Beat } = {}
  for _, beat in def.beats or ({} :: { Beat }) do
    table.insert(beats, { at = beat.at, name = beat.name })
  end
  local pool, step = def.pool, def.beatEvery
  if pool and step then
    local index = 0
    for at = 0, occ.endsAt - occ.startsAt - 1, step do
      index += 1
      -- Seeded by the start time: every server draws the same pick.
      local draw = ((occ.startsAt + index * 7919) % 2147483647 * 48271) % 2147483647
      table.insert(beats, { at = at, name = pool[draw % #pool + 1] })
    end
  end
  table.sort(beats, function(a, b)
    return a.at < b.at
  end)
  return beats
end

-- The strongest live multiplier for an effect, 1 when nothing boosts it. Events do not stack.
function EventSchedule.effect(live: { Live }, name: string): number
  local best = 1
  for _, entry in live do
    local value = entry.def.effects and entry.def.effects[name]
    if value and value > best then
      best = value
    end
  end
  return best
end

-- Luck and the odds shown to players. Roll with the SAME list you show, so the screen is true.
export type Entry = { id: string, weight: number, boosted: boolean? }

function EventSchedule.boost(entries: { Entry }, multiplier: number): { Entry }
  local out: { Entry } = {}
  for _, entry in entries do
    local weight = if entry.boosted then entry.weight * multiplier else entry.weight
    table.insert(out, { id = entry.id, weight = weight, boosted = entry.boosted })
  end
  return out
end

local function total(entries: { Entry }): number
  local sum = 0
  for _, entry in entries do
    sum += entry.weight
  end
  assert(sum > 0, "odds: no weight to roll")
  return sum
end

-- Real percentages of each outcome; they add up to 100.
function EventSchedule.percentages(entries: { Entry }): { { id: string, percent: number } }
  local sum = total(entries)
  local out = {}
  for _, entry in entries do
    table.insert(out, { id = entry.id, percent = entry.weight / sum * 100 })
  end
  return out
end

-- roll01 is a number in [0, 1), from the server's own Random.
function EventSchedule.pick(entries: { Entry }, roll01: number): string
  local left = roll01 * total(entries)
  local last = ""
  for _, entry in entries do
    if entry.weight > 0 then
      last = entry.id
      left -= entry.weight
      if left < 0 then
        return entry.id
      end
    end
  end
  return last
end

-- "2d 3h", "1h 05m", "4:09".
function EventSchedule.countdown(seconds: number): string
  local s = math.max(0, math.ceil(seconds))
  if s >= 86400 then
    return string.format("%dd %dh", s // 86400, s % 86400 // 3600)
  end
  if s >= 3600 then
    return string.format("%dh %02dm", s // 3600, s % 3600 // 60)
  end
  return string.format("%d:%02d", s // 60, s % 60)
end

return EventSchedule
