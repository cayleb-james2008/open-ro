--!strict
-- Data-driven achievements: the list is data, progress is one plain table inside the player's save.
-- Pure Luau (no Roblox services), so it runs in the game and under Lune.

export type Reward = { kind: string, amount: number?, id: string? }

export type Def = {
  id: string,
  name: string,
  description: string?,
  metric: string,
  target: number,
  reward: Reward?,
  badgeId: number?, -- optional Roblox badge
  autoClaim: boolean?, -- grant the reward the moment it unlocks
  hidden: boolean?, -- shown as "???" until unlocked
}

-- JSON safe: string keys only, so it can be saved in a DataStore as is.
export type State = {
  counters: { [string]: number },
  unlocked: { [string]: number }, -- id -> unix time
  claimed: { [string]: boolean },
  badged: { [string]: boolean },
}

export type Row = {
  id: string,
  name: string,
  description: string,
  progress: number,
  target: number,
  unlocked: boolean,
  claimed: boolean,
  claimable: boolean,
  reward: Reward?,
}

export type Grant = (reward: Reward, def: Def) -> boolean?

local Achievements = {}
local Catalog = {}
Catalog.__index = Catalog

export type Catalog = typeof(setmetatable({} :: { list: { Def }, byId: { [string]: Def } }, Catalog))

local function finite(n: any): boolean
  return type(n) == "number" and n == n and n > -math.huge and n < math.huge
end

-- Checks the whole list up front: a typo in the data fails at boot, not in front of a player.
function Achievements.new(defs: { Def }): Catalog
  local byId: { [string]: Def } = {}
  local badges: { [number]: string } = {}
  for index, def in defs do
    assert(type(def.id) == "string" and def.id ~= "", `achievement #{index} has no id`)
    assert(byId[def.id] == nil, `achievement id "{def.id}" is used twice`)
    assert(type(def.name) == "string" and def.name ~= "", `{def.id}: no name`)
    assert(type(def.metric) == "string" and def.metric ~= "", `{def.id}: no metric`)
    assert(finite(def.target) and def.target > 0, `{def.id}: target must be above 0`)
    local badge = def.badgeId
    if badge ~= nil then
      assert(finite(badge) and badge > 0 and badge % 1 == 0, `{def.id}: badgeId must be a badge's id`)
      assert(badges[badge] == nil, `{def.id}: badgeId already used by {badges[badge]}`)
      badges[badge] = def.id
    end
    byId[def.id] = def
  end
  return setmetatable({ list = defs, byId = byId }, Catalog)
end

-- Pass the saved table (or nil for a new player). Missing parts are added in place, so
-- the returned table is the one to keep in the save.
function Achievements.state(saved: any): State
  local state = if type(saved) == "table" then saved else {}
  for _, key in { "counters", "unlocked", "claimed", "badged" } do
    if type(state[key]) ~= "table" then
      state[key] = {}
    end
  end
  return state :: State
end

-- Unlocks everything the counters already cover. Call it on join too: an achievement added
-- in an update then unlocks for players who passed its target earlier.
function Catalog.evaluate(self: Catalog, state: State, now: number): { Def }
  local fresh: { Def } = {}
  for _, def in self.list do
    if state.unlocked[def.id] == nil and (state.counters[def.metric] or 0) >= def.target then
      state.unlocked[def.id] = now
      table.insert(fresh, def)
    end
  end
  return fresh
end

-- Count something that happened ("opened 1 egg").
function Catalog.add(self: Catalog, state: State, metric: string, amount: number, now: number): { Def }
  if not finite(amount) or amount <= 0 then
    return {}
  end
  state.counters[metric] = (state.counters[metric] or 0) + amount
  return self:evaluate(state, now)
end

-- Record a best or a total the game already tracks ("tower floor 40", "cards owned 12").
function Catalog.reach(self: Catalog, state: State, metric: string, value: number, now: number): { Def }
  if not finite(value) or value <= (state.counters[metric] or 0) then
    return {}
  end
  state.counters[metric] = value
  return self:evaluate(state, now)
end

-- Marks claimed before granting, so two claim requests cannot both pay. If the grant
-- errors or returns false the claim is put back.
function Catalog.claim(self: Catalog, state: State, id: string, grant: Grant): (boolean, string?)
  local def = self.byId[id]
  if def == nil then
    return false, "unknown"
  end
  if state.unlocked[id] == nil then
    return false, "locked"
  end
  if state.claimed[id] then
    return false, "claimed"
  end
  state.claimed[id] = true
  local reward = def.reward
  if reward ~= nil then
    local ran, granted = pcall(grant, reward, def)
    if not ran or granted == false then
      state.claimed[id] = nil
      return false, "grant_failed"
    end
  end
  return true, nil
end

-- Rows for the achievements screen, in list order.
function Catalog.view(self: Catalog, state: State): { Row }
  local rows: { Row } = {}
  for _, def in self.list do
    local unlocked = state.unlocked[def.id] ~= nil
    local claimed = state.claimed[def.id] == true
    local secret = def.hidden == true and not unlocked
    table.insert(rows, {
      id = def.id,
      name = if secret then "???" else def.name,
      description = if secret then "" else def.description or "",
      progress = if secret then 0 else math.min(state.counters[def.metric] or 0, def.target),
      target = def.target,
      unlocked = unlocked,
      claimed = claimed,
      claimable = unlocked and not claimed and def.reward ~= nil,
      reward = if secret then nil else def.reward,
    })
  end
  return rows
end

return Achievements
