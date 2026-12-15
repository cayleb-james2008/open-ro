--!strict
-- Server side: runs the schedule, fires the hooks, pays event-only rewards and lets the
-- owner start or stop an event in every server at once.

local EventSchedule = require("./EventSchedule")

export type Snapshot = {
  live: { { id: string, title: string, key: string, startsAt: number, endsAt: number } },
  next: { id: string, title: string, key: string, startsAt: number, endsAt: number }?,
}

export type Hooks = {
  announce: ((def: EventSchedule.Def, occ: EventSchedule.Occurrence, secondsLeft: number) -> ())?,
  start: ((def: EventSchedule.Def, occ: EventSchedule.Occurrence) -> ())?,
  beat: ((def: EventSchedule.Def, occ: EventSchedule.Occurrence, name: string) -> ())?,
  stop: ((def: EventSchedule.Def, occ: EventSchedule.Occurrence) -> ())?,
  state: ((snapshot: Snapshot) -> ())?, -- replicate this to clients for the countdown
}

export type Options = {
  schedule: EventSchedule.Schedule,
  ownerUserIds: { number }, -- only these may start or stop by hand
  hooks: Hooks?,
  -- Stand-ins for tests; the game leaves these out.
  clock: (() -> number)?,
  bus: { publish: () -> ...any, subscribe: (onPoke: () -> ()) -> ...any }?,
  store: { get: () -> any, update: (transform: (any) -> any) -> ...any }?,
}

local TOPIC = "OpenRoEvents"
local KEEP = 40 * 86400 -- seconds a manual start or cancel is remembered
local MIN_LEAD = 10 -- seconds of warning, so every server has it before it starts
local DEFAULT_LEAD = 60
local REFRESH = 30
local CLAIM_KEEP = 30 * 86400

local function robloxBus()
  local messaging = (game :: any):GetService("MessagingService")
  return {
    publish = function(): ...any
      messaging:PublishAsync(TOPIC, "changed")
    end,
    subscribe = function(onPoke: () -> ()): ...any
      messaging:SubscribeAsync(TOPIC, onPoke)
    end,
  }
end

local function robloxStore()
  local map = (game :: any):GetService("MemoryStoreService"):GetHashMap(TOPIC)
  return {
    get = function(): any
      return map:GetAsync("overrides")
    end,
    update = function(transform: (any) -> any): ...any
      map:UpdateAsync("overrides", transform, KEEP)
    end,
  }
end

local EventService = {}

function EventService.new(options: Options)
  local schedule = options.schedule
  local hooks: Hooks = options.hooks or {}
  local clock = options.clock or function(): number
    return (workspace :: any):GetServerTimeNow()
  end
  local bus = options.bus or robloxBus()
  local store = options.store or robloxStore()
  local owners: { [number]: boolean } = {}
  for _, userId in options.ownerUserIds do
    owners[userId] = true
  end

  local overrides: EventSchedule.Overrides = { manual = {}, cancelled = {} }
  local running: { [string]: { def: EventSchedule.Def, occ: EventSchedule.Occurrence, beat: number } } = {}
  local announced: { [string]: { [number]: boolean } } = {}
  local lastState = ""
  local service = {}

  -- Hooks run on their own thread, so one that waits (an item rain) does not stall the clock.
  local function call(name: string, fn: any, ...: any)
    if fn then
      local ran, err = coroutine.resume(coroutine.create(fn), ...)
      if not ran then
        warn(`[events] {name} hook: {err}`)
      end
    end
  end

  local function brief(entry: EventSchedule.Live)
    return {
      id = entry.def.id,
      title = entry.def.title,
      key = entry.occ.key,
      startsAt = entry.occ.startsAt,
      endsAt = entry.occ.endsAt,
    }
  end

  function service.live(): { EventSchedule.Live }
    return schedule:active(clock(), overrides)
  end

  function service.snapshot(): Snapshot
    local now = clock()
    local live = {}
    for _, entry in schedule:active(now, overrides) do
      table.insert(live, brief(entry))
    end
    local soonest = schedule:upcoming(now, overrides)[1]
    return { live = live, next = if soonest then brief(soonest) else nil }
  end

  function service.effect(name: string): number
    return EventSchedule.effect(service.live(), name)
  end

  -- One tick. A server that boots mid-event starts it at once and joins the current beat.
  function service.step()
    local now = clock()
    local on: { [string]: boolean } = {}
    for _, entry in schedule:active(now, overrides) do
      local key = entry.occ.key
      on[key] = true
      local run = running[key]
      if not run then
        run = { def = entry.def, occ = entry.occ, beat = 0 }
        running[key] = run
        call("start", hooks.start, entry.def, entry.occ)
      end
      local beats = EventSchedule.beats(entry.def, entry.occ)
      local due = run.beat
      while beats[due + 1] and beats[due + 1].at <= now - entry.occ.startsAt do
        due += 1
      end
      if due > run.beat then
        run.beat = due
        call("beat", hooks.beat, entry.def, entry.occ, beats[due].name)
      end
    end
    for key, run in running do
      if not on[key] then
        running[key] = nil
        call("stop", hooks.stop, run.def, run.occ)
      end
    end
    for _, entry in schedule:upcoming(now, overrides) do
      local left = entry.occ.startsAt - now
      local marks: { number } = entry.def.announce or { 600, 60 }
      local told = announced[entry.occ.key] or {}
      local due = false
      for _, mark in marks do
        if left <= mark and not told[mark] then
          told[mark] = true
          due = true
        end
      end
      if due then
        announced[entry.occ.key] = told
        call("announce", hooks.announce, entry.def, entry.occ, math.ceil(left))
      end
    end
    local snapshot = service.snapshot()
    local seen = if snapshot.next then snapshot.next.key else ""
    for _, live in snapshot.live do
      seen ..= "|" .. live.key
    end
    if seen ~= lastState then
      lastState = seen
      call("state", hooks.state, snapshot)
    end
  end

  -- Reads manual starts and cancels. A failed read keeps what this server already knows.
  function service.refresh()
    local ran, saved = pcall(store.get)
    if ran then
      local data = if type(saved) == "table" then saved else {}
      overrides = { manual = data.manual or {}, cancelled = data.cancelled or {} }
    else
      warn(`[events] could not read manual events: {saved}`)
    end
  end

  -- "start" runs an event by hand after a short lead; "stop" ends or cancels one.
  function service.trigger(userId: number, action: string, id: string, leadSeconds: number?): (boolean, string)
    if not owners[userId] then
      return false, "not_allowed"
    end
    local def = schedule.byId[id]
    if not def then
      return false, "unknown_event"
    end
    if action ~= "start" and action ~= "stop" then
      return false, "unknown_action"
    end
    local now = clock()
    local lead = leadSeconds or DEFAULT_LEAD
    if not (lead >= MIN_LEAD and lead <= 86400) then
      return false, "bad_lead"
    end
    local result = "failed"
    local ran, err = pcall(store.update, function(saved: any): any
      local data: any = if type(saved) == "table" then saved else {}
      local manual, cancelled = data.manual or {}, data.cancelled or {}
      for other, window in manual do
        if window.endsAt <= now then
          manual[other] = nil
        end
      end
      for key, ends in cancelled do
        if ends <= now then
          cancelled[key] = nil
        end
      end
      local current: EventSchedule.Overrides = { manual = manual, cancelled = cancelled }
      local occ: EventSchedule.Occurrence? = nil
      for _, entry in schedule:active(now, current) do
        if entry.def.id == id then
          occ = entry.occ
        end
      end
      for _, entry in schedule:upcoming(now, current) do
        if not occ and entry.def.id == id then
          occ = entry.occ
        end
      end
      if action == "stop" then
        if not occ then
          result = "nothing_to_stop"
          return nil
        end
        cancelled[occ.key] = occ.endsAt
        manual[id] = nil
      else
        local startsAt = math.floor(now + lead)
        local endsAt = startsAt + def.duration
        -- One run of an event at a time, so its rewards cannot be claimed twice over.
        if occ and occ.startsAt < endsAt then
          result = "already_on_or_due"
          return nil
        end
        manual[id] = { startsAt = startsAt, endsAt = endsAt }
      end
      result = "ok"
      return { manual = manual, cancelled = cancelled }
    end)
    if not ran then
      warn(`[events] {action} {id}: {err}`)
      return false, "store_failed"
    end
    if result ~= "ok" then
      return false, result
    end
    service.refresh()
    -- If this poke is lost, other servers still pick the change up on their next read.
    local sent, why = pcall(bus.publish)
    if not sent then
      warn(`[events] publish: {why}`)
    end
    return true, "ok"
  end

  -- "/event start <id> [seconds]" or "/event stop <id>"
  function service.command(userId: number, message: string): (boolean, string)
    local words = string.split(message, " ")
    local lead = if words[4] then tonumber(words[4]) else nil
    if words[4] and not lead then
      return false, "bad_lead"
    end
    return service.trigger(userId, words[2] or "", words[3] or "", lead)
  end

  -- Event-only reward. `claims` is a table in the player's save. It pays once per player
  -- per run, only while that run is live. The game decides whether the player earned it.
  function service.claim(
    claims: { [string]: number },
    id: string,
    rewardId: string,
    grant: (reward: EventSchedule.Reward) -> boolean?
  ): (boolean, string?)
    local now = clock()
    for key, ended in claims do
      if ended < now - CLAIM_KEEP then
        claims[key] = nil
      end
    end
    for _, entry in schedule:active(now, overrides) do
      if entry.def.id == id then
        local reward = entry.def.rewards and entry.def.rewards[rewardId]
        if not reward then
          return false, "unknown_reward"
        end
        local key = `{entry.occ.key}:{rewardId}`
        if claims[key] then
          return false, "claimed"
        end
        claims[key] = entry.occ.endsAt
        local ran, granted = pcall(grant, reward)
        if not ran or granted == false then
          claims[key] = nil
          return false, "grant_failed"
        end
        return true, nil
      end
    end
    return false, "not_live"
  end

  -- Adds the owner's /event chat command. Other players typing it get nothing.
  function service.bindChat(textChatService: any, reply: ((userId: number, ok: boolean, why: string) -> ())?)
    local command = Instance.new("TextChatCommand")
    command.Name = "OpenRoEventCommand"
    command.PrimaryAlias = "/event"
    command.Parent = textChatService
    command.Triggered:Connect(function(source: TextSource, message: string)
      if not owners[source.UserId] then
        return
      end
      local ok, why = service.command(source.UserId, message)
      call("reply", reply, source.UserId, ok, why)
    end)
  end

  function service.start()
    service.refresh()
    task.spawn(function()
      local ran, err = pcall(bus.subscribe, service.refresh)
      if not ran then
        warn(`[events] subscribe: {err}`)
      end
    end)
    task.spawn(function()
      local since = 0
      while true do
        service.step()
        since += task.wait(1)
        if since >= REFRESH then
          since = 0
          service.refresh()
        end
      end
    end)
  end

  return service
end

return EventService
