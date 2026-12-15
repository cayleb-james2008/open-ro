--!strict
-- Server side: counts progress, pays rewards, awards Roblox badges. Put it next to
-- Achievements in ServerScriptService or ReplicatedStorage.

local Achievements = require("./Achievements")

export type Options = {
  catalog: Achievements.Catalog,
  -- The player's saved achievements table (inside their profile), or nil before it has loaded.
  state: (player: any) -> any,
  -- Give the reward into the player's save. Must not yield. Return false to refuse.
  grant: (player: any, reward: Achievements.Reward, def: Achievements.Def) -> boolean?,
  onUnlock: ((player: any, def: Achievements.Def) -> ())?, -- toast, sound
  badges: any?, -- BadgeService unless a test passes a stand-in
  spawn: ((fn: () -> ()) -> ())?,
  clock: (() -> number)?,
}

local AchievementService = {}

function AchievementService.new(options: Options)
  local catalog = options.catalog
  local badges = options.badges
  local clock: () -> number = options.clock or function()
    return os.time()
  end
  local spawn = options.spawn or function(fn: () -> ())
    task.spawn(fn)
  end
  local pending: { [string]: boolean } = {}
  local service = {}

  local function stateOf(player: any): Achievements.State?
    local saved = options.state(player)
    return if type(saved) == "table" then Achievements.state(saved) else nil
  end

  -- Badge calls yield and can fail. A badge is only marked once Roblox confirms it, so
  -- a failed award is tried again the next time the player joins.
  local function award(player: any, state: Achievements.State, def: Achievements.Def)
    local badgeId = def.badgeId
    if badgeId == nil or state.badged[def.id] then
      return
    end
    local key = `{player.UserId}:{def.id}`
    if pending[key] then
      return
    end
    pending[key] = true
    spawn(function()
      local api = badges or (game :: any):GetService("BadgeService")
      local checked: boolean, has: any = pcall(function(): any
        return api:UserHasBadgeAsync(player.UserId, badgeId)
      end)
      if checked and has then
        state.badged[def.id] = true
      else
        local ran: boolean, awarded: any = pcall(function(): any
          return api:AwardBadgeAsync(player.UserId, badgeId)
        end)
        if ran and awarded then
          state.badged[def.id] = true
        end
      end
      pending[key] = nil
    end)
  end

  local function claim(player: any, state: Achievements.State, id: string): (boolean, string?)
    return catalog:claim(state, id, function(reward, def)
      return options.grant(player, reward, def)
    end)
  end

  local function unlocked(player: any, state: Achievements.State, fresh: { Achievements.Def })
    for _, def in fresh do
      if def.autoClaim then
        claim(player, state, def.id)
      end
      award(player, state, def)
      if options.onUnlock then
        local ran, err = coroutine.resume(coroutine.create(options.onUnlock :: any), player, def)
        if not ran then
          warn(`[achievements] onUnlock: {err}`)
        end
      end
    end
  end

  -- After the profile has loaded: unlock what an update added, pay automatic rewards that
  -- failed earlier, and award any badge still owed.
  function service.load(player: any)
    local state = stateOf(player)
    if not state then
      return
    end
    unlocked(player, state, catalog:evaluate(state, clock()))
    for _, def in catalog.list do
      if state.unlocked[def.id] ~= nil then
        if def.autoClaim and not state.claimed[def.id] then
          claim(player, state, def.id)
        end
        award(player, state, def)
      end
    end
  end

  function service.add(player: any, metric: string, amount: number)
    local state = stateOf(player)
    if state then
      unlocked(player, state, catalog:add(state, metric, amount, clock()))
    end
  end

  function service.reach(player: any, metric: string, value: number)
    local state = stateOf(player)
    if state then
      unlocked(player, state, catalog:reach(state, metric, value, clock()))
    end
  end

  -- Safe to call straight from a remote: the id is checked and nothing else is trusted.
  function service.claim(player: any, id: unknown): (boolean, string?)
    local state = stateOf(player)
    if not state then
      return false, "not_loaded"
    end
    if type(id) ~= "string" then
      return false, "unknown"
    end
    return claim(player, state, id)
  end

  function service.view(player: any): { Achievements.Row }
    local state = stateOf(player)
    return if state then catalog:view(state) else {}
  end

  return service
end

return AchievementService
