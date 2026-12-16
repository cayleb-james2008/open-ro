--!strict
-- Server side. One door to AnalyticsService: onboarding and shop funnels, currency in and out, custom events
-- and where each player came from. Names come from your list, so a typo is reported instead of becoming a new
-- chart. Sends only from a live server, never throws into the game, and stays inside Roblox's limits
-- (https://create.roblox.com/docs/production/analytics/event-types).

export type List = {
  onboarding: { string }, -- first-visit steps in order; rename or reorder only before launch
  funnels: { [string]: { string } }?, -- other funnels, for example shop
  currencies: { string }, -- at most 10
  events: { string }?, -- custom events
  codes: { string }?, -- launch codes a share link may carry
}

export type Options = {
  service: any, -- game:GetService("AnalyticsService")
  live: boolean, -- not RunService:IsStudio()
  enums: any?, -- Enum, unless a test passes a stand-in
  playerCount: (() -> number)?,
  clock: (() -> number)?,
  warn: ((text: string) -> ())?,
}

local ARRIVED = "player_arrived"

local Analytics = {}

local function indexed(names: { string }, what: string, limit: number): { [string]: number }
  assert(#names <= limit, `{what}: Roblox keeps at most {limit}, the list has {#names}`)
  local at = {}
  for index, name in names do
    assert(at[name] == nil, `{what}: {name} is listed twice`)
    at[name] = index
  end
  return at
end

function Analytics.new(list: List, options: Options)
  local enums: any = options.enums or (Enum :: any)
  local clock: () -> number = options.clock or os.clock
  local complain: (string) -> () = options.warn or function(text: string)
    warn(text)
  end
  local playerCount: () -> number = options.playerCount
    or function()
      return #(game :: any):GetService("Players"):GetPlayers()
    end

  local onboarding = indexed(list.onboarding, "onboarding steps", 100)
  local funnels: { [string]: { [string]: number } } = {}
  local funnelCount = 1 -- onboarding
  local listed: { [string]: { string } } = list.funnels or {}
  for name, steps in listed do
    funnels[name] = indexed(steps, `funnel {name}`, 100)
    funnelCount += 1
  end
  assert(funnelCount <= 10, "Roblox keeps at most 10 funnels")
  local currencies = indexed(list.currencies, "currencies", 10)
  local eventNames = table.clone(list.events or {})
  table.insert(eventNames, ARRIVED)
  local events = indexed(eventNames, "custom events", 100)
  local codes = indexed(list.codes or {}, "codes", 100)

  local analytics = { dropped = 0 }
  local seen: { [number]: { [string]: boolean } } = {}
  local windowStart, used = -math.huge, 0

  local function unknown(what: string, name: string): boolean
    complain(`analytics: {name} is not a listed {what}`)
    return false
  end

  -- One send, inside the 120 + 20 per player requests a minute Roblox takes.
  local function send(method: string, ...: any): boolean
    if not options.live then
      return false
    end
    local now = clock()
    if now - windowStart >= 60 then
      windowStart, used = now, 0
    end
    if used >= 120 + 20 * playerCount() then
      analytics.dropped += 1
      return false
    end
    used += 1
    local ok, failure = pcall(function(...)
      local service = options.service
      service[method](service, ...)
    end, ...)
    if not ok then
      complain(`analytics: {method} failed: {failure}`)
    end
    return ok
  end

  -- Up to three values, keyed the way Roblox wants them.
  local function fields(values: { any }?): { [string]: string }?
    if not values then
      return nil
    end
    local out = {}
    for index = 1, 3 do
      if values[index] ~= nil then
        out[enums.AnalyticsCustomFieldKeys[`CustomField0{index}`].Name] = tostring(values[index])
      end
    end
    return out
  end

  -- `done` is a table in the player's save, so a step counts once ever; without it, once a visit.
  function analytics:onboard(player: any, step: string, done: { [string]: boolean }?): boolean
    local index = onboarding[step]
    if not index then
      return unknown("onboarding step", step)
    end
    local record = done
    if not record then
      record = seen[player.UserId] or {}
      seen[player.UserId] = record
    end
    local marks = record :: { [string]: boolean }
    if marks[step] or not options.live then
      return false
    end
    marks[step] = true
    return send("LogOnboardingFunnelStepEvent", player, index, step)
  end

  -- A funnel that repeats, such as the shop: one sessionId for each visit to it.
  function analytics:step(player: any, funnel: string, sessionId: string, step: string, values: { any }?): boolean
    local steps = funnels[funnel]
    if not steps then
      return unknown("funnel", funnel)
    end
    local index = steps[step]
    if not index then
      return unknown(`step of {funnel}`, step)
    end
    return send("LogFunnelStepEvent", player, funnel, sessionId, index, step, fields(values))
  end

  local function economy(
    flow: string,
    player: any,
    currency: string,
    amount: number,
    balance: number,
    transaction: string,
    sku: string?,
    values: { any }?
  ): boolean
    if not currencies[currency] then
      return unknown("currency", currency)
    end
    if amount == 0 then
      return false
    end
    return send(
      "LogEconomyEvent",
      player,
      enums.AnalyticsEconomyFlowType[flow],
      currency,
      math.abs(amount),
      balance,
      transaction,
      sku,
      fields(values)
    )
  end

  -- `balance` is what the player holds afterwards. `transaction`: IAP, TimedReward, Onboarding, Shop,
  -- Gameplay or ContextualPurchase.
  function analytics:source(
    player: any,
    currency: string,
    amount: number,
    balance: number,
    transaction: string,
    sku: string?,
    values: { any }?
  ): boolean
    return economy("Source", player, currency, amount, balance, transaction, sku, values)
  end

  function analytics:sink(
    player: any,
    currency: string,
    amount: number,
    balance: number,
    transaction: string,
    sku: string?,
    values: { any }?
  ): boolean
    return economy("Sink", player, currency, amount, balance, transaction, sku, values)
  end

  function analytics:event(player: any, name: string, value: number?, values: { any }?): boolean
    if not events[name] then
      return unknown("custom event", name)
    end
    return send("LogCustomEvent", player, name, value or 1, fields(values))
  end

  -- Call once on join with player:GetJoinData(). LaunchData is typed by whoever made the link, so only listed
  -- codes are recorded by name.
  function analytics:arrived(player: any, join: any): boolean
    local data = join or {}
    local launch = data.LaunchData
    local source = "direct"
    if type(launch) == "string" and launch ~= "" then
      source = if codes[launch] then `code:{launch}` else "link"
    elseif (data.ReferredByPlayerId or 0) > 0 then
      source = "friend"
    elseif (data.SourcePlaceId or 0) > 0 then
      source = "teleport"
    end
    return analytics:event(player, ARRIVED, 1, { source })
  end

  function analytics:left(player: any)
    seen[player.UserId] = nil
  end

  return analytics
end

return Analytics
