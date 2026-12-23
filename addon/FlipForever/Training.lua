-- FlipForever training cost planner (switch trainingPlanner).
-- The gold your next levels' class spells and profession ranks will cost, so you can save ahead.
-- Class spells: read from your class trainer's window (cost and level of each spell you have not learned;
-- refreshed every time you open it or buy something). Before you have opened one, an estimate per level.
-- Profession ranks: Journeyman, Expert and Artisan for the professions you have, once their level is near.
-- A note at a level-up when your gold falls short of that visit; /ff training [levels] lists it.
local FF = FlipForever
local TR = {}
FF.Training = TR

TR.LEVELS = 10
TR.MAX_LEVEL = 60
-- profession rank -> cost in copper (from memory, not verified on this client)
TR.RANK_COST = { Journeyman = 50000, Expert = 100000, Artisan = 500000 }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function TR:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.trainingPlanner ~= false end

local function me() return UnitName and plain(UnitName("player")) or "?" end
local function level() return tonumber(plain(UnitLevel and UnitLevel("player"))) or 1 end

-- this character's unlearned class spells: { { n = name, r = rank, l = level, c = cost } } (nil = never read)
function TR:Spells()
  local db = FF:DB()
  db.training = db.training or {}
  return db.training[me()]
end

-- read the open class trainer (profession trainers are left out)
function TR:Record()
  if not (GetNumTrainerServices and GetTrainerServiceInfo and GetTrainerServiceCost) then return nil end
  if IsTradeskillTrainer and plain(IsTradeskillTrainer()) then
    if FF.Professions then FF.Professions:ReadTrainer() end
    return nil
  end
  local list = {}
  for i = 1, tonumber(plain(GetNumTrainerServices())) or 0 do
    local name, rank, kind = GetTrainerServiceInfo(i)
    name, rank, kind = plain(name), plain(rank), plain(kind)
    if name and (kind == "available" or kind == "unavailable") then
      local cost = tonumber(plain(GetTrainerServiceCost(i))) or 0
      local lvl = GetTrainerServiceLevelReq and tonumber(plain(GetTrainerServiceLevelReq(i))) or level()
      list[#list + 1] = { n = name, r = rank ~= "" and rank or nil, l = lvl, c = cost }
    end
  end
  local db = FF:DB()
  db.training = db.training or {}
  db.training[me()] = list
  return list
end

-- estimated class training at one level (vanilla trainers teach on even levels), in copper
function TR:Estimate(lvl)
  if lvl % 2 == 1 or lvl < 2 then return 0 end
  return 50 * lvl * lvl
end

-- profession ranks you will need: { { prof, rank, level, cost } } with level <= upTo
function TR:Ranks(upTo)
  local out, PC = {}, FF.ProfCap
  if not (PC and PC.Professions) then return out end
  for _, p in ipairs(PC:Professions()) do
    local max = p.max
    while PC.NEXT[max] do
      local n = PC.NEXT[max]
      if n[3] > upTo then break end
      if not (PC.SPECIAL[p.name] and PC.SPECIAL[p.name][max]) then
        out[#out + 1] = { prof = p.name, rank = n[1], level = n[3], cost = self.RANK_COST[n[1]] or 0 }
      end
      max = n[2]
    end
  end
  table.sort(out, function(a, b)
    if a.level ~= b.level then return a.level < b.level end
    return a.prof < b.prof
  end)
  return out
end

-- the plan up to level upTo: { levels = { [lvl] = { cost, spells, estimate } }, ranks, spells, total, exact }
function TR:Plan(upTo)
  local cur = level()
  upTo = math.min(upTo or (cur + self.LEVELS), self.MAX_LEVEL)
  local list = self:Spells()
  local plan = { levels = {}, ranks = self:Ranks(upTo), spells = 0, total = 0, exact = list ~= nil, from = cur, to = upTo }
  local function add(lvl, cost, n, est)
    local e = plan.levels[lvl] or { cost = 0, spells = 0 }
    plan.levels[lvl] = e
    e.cost, e.spells, e.estimate = e.cost + cost, e.spells + n, est
    plan.spells, plan.total = plan.spells + cost, plan.total + cost
  end
  if list then
    for _, s in ipairs(list) do
      if s.l <= upTo then add(math.max(s.l, cur), s.c, 1, false) end
    end
  else
    for lvl = cur + 1, upTo do
      local c = self:Estimate(lvl)
      if c > 0 then add(lvl, c, 0, true) end
    end
  end
  for _, r in ipairs(plan.ranks) do plan.total = plan.total + r.cost end
  return plan
end

-- what a visit at this level costs (spells and ranks you can learn now)
function TR:Visit()
  local cur = level()
  local plan = self:Plan(cur)
  local e = plan.levels[cur]
  local cost = e and e.cost or 0
  if not plan.exact then cost = self:Estimate(cur) end
  for _, r in ipairs(plan.ranks) do cost = cost + r.cost end
  return cost, plan.exact
end

-- level-up: a note when your gold falls short of the visit
function TR:LevelUp(newLevel)
  if not self:Enabled() then return end
  local lvl = tonumber(plain(newLevel)) or level()
  if lvl >= self.MAX_LEVEL + 1 then return end
  local cost, exact = self:Visit()
  local money = GetMoney and tonumber(plain(GetMoney())) or 0
  if cost > 0 and money < cost then
    FF:Print(FF:T("Training at level %d costs %s%s; you have %s, %s short (/ff training)."):format(
      lvl, exact and "" or FF:T("about "), FF:Money(cost), FF:Money(money), FF:Money(cost - money)))
  end
end

-- /ff training [levels]
function TR:Command(rest)
  if not self:Enabled() then FF:Print(FF:T("The training cost planner is off (Settings, Features).")); return end
  local cur = level()
  if cur >= self.MAX_LEVEL and #self:Ranks(cur) == 0 then FF:Print(FF:T("You are at the level cap; nothing left to train.")); return end
  local n = tonumber(rest and rest:match("(%d+)")) or self.LEVELS
  local plan = self:Plan(cur + math.max(1, math.min(n, self.MAX_LEVEL)))
  local money = GetMoney and tonumber(plain(GetMoney())) or 0
  FF:Print(FF:T("Training up to level %d: %s%s in total (%s class spells, %s profession ranks); you have %s."):format(
    plan.to, plan.exact and "" or FF:T("about "), FF:Money(plan.total), FF:Money(plan.spells),
    FF:Money(plan.total - plan.spells), FF:Money(money)))
  for lvl = cur, plan.to do
    local e = plan.levels[lvl]
    if e and e.cost > 0 then
      if e.estimate then
        FF:Print(FF:T("  Level %d: about %s"):format(lvl, FF:Money(e.cost)))
      else
        FF:Print(FF:T("  Level %d: %s (%d spell(s))%s"):format(lvl, FF:Money(e.cost), e.spells,
          lvl == cur and FF:T(" - ready now") or ""))
      end
    end
  end
  for _, r in ipairs(plan.ranks) do
    FF:Print(FF:T("  %s %s (level %d): %s"):format(r.prof, r.rank, r.level, FF:Money(r.cost)))
  end
  if not plan.exact then FF:Print(FF:T("Spell costs are estimates until you open your class trainer.")) end
  if money < plan.total then FF:Print(FF:T("Save %s more to cover it all."):format(FF:Money(plan.total - money))) end
end

local function safe(fn, ...) if FlipForeverDB and TR:Enabled() then pcall(fn, TR, ...) end end
pcall(FF.On, FF, "TRAINER_SHOW", function() safe(TR.Record) end)
pcall(FF.On, FF, "TRAINER_UPDATE", function() safe(TR.Record) end)
pcall(FF.On, FF, "PLAYER_LEVEL_UP", function(lvl)
  if C_Timer and C_Timer.After then C_Timer.After(1, function() safe(TR.LevelUp, lvl) end) else safe(TR.LevelUp, lvl) end
end)
