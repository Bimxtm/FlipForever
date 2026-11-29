-- FlipForever rested XP tracker (switch restedXP).
-- Remembers each character's rested XP when you log out or it changes, and estimates it for alts
-- you are not playing: 5% of a level per 8 hours in an inn or city (a quarter of that outside),
-- up to 150% of a level. The Overview names who has the most rested XP and when it is full.
local FF = FlipForever
local R = {}
FF.Rested = R

R.MAX_LEVEL = 60
R.RATE = 0.05 / (8 * 3600) -- share of a level per second while resting
R.CAP = 1.5

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function R:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.restedXP ~= false end

-- save the playing character's rested XP
function R:Save()
  if not self:Enabled() or not FF.Advisor or not FF.Advisor.CharStore then return nil end
  local level = tonumber(plain(UnitLevel and UnitLevel("player"))) or 0
  local max = tonumber(plain(UnitXPMax and UnitXPMax("player"))) or 0
  if level <= 0 or max <= 0 then return nil end
  local e = {
    xp = tonumber(plain(GetXPExhaustion and GetXPExhaustion())) or 0,
    max = max,
    level = level,
    resting = (IsResting and plain(IsResting())) and true or false,
    t = time(),
  }
  FF.Advisor:CharStore().rested = e
  return e
end

-- the rested XP of a saved record now: share of a level (0 - 1.5), seconds until full
function R:Now(e, now)
  now = now or time()
  local share = (e.xp or 0) / math.max(1, e.max or 1)
  local rate = self.RATE * (e.resting and 1 or 0.25)
  share = math.min(self.CAP, share + math.max(0, now - (e.t or now)) * rate)
  return share, math.max(0, (self.CAP - share) / rate)
end

-- every character on this realm below the level cap, most rested first: { char, level, share, full }
function R:List(now)
  now = now or time()
  local out = {}
  for char, cs in pairs(FF:DB().chars or {}) do
    local e = type(cs) == "table" and cs.rested
    if type(e) == "table" and (e.level or 0) < self.MAX_LEVEL then
      local share, full = self:Now(e, now)
      out[#out + 1] = { char = char, level = e.level, share = share, full = full }
    end
  end
  table.sort(out, function(a, b)
    if a.share ~= b.share then return a.share > b.share end
    return a.char < b.char
  end)
  return out
end

-- one Overview line ("" when off or nothing known)
function R:Line(max)
  if not self:Enabled() then return "" end
  local list, parts = self:List(), {}
  for i, e in ipairs(list) do
    if i > (max or 3) then break end
    local when = e.full <= 0 and FF:T("full") or FF:T("full in %s"):format(FF.Cooldowns and FF.Cooldowns:Left(e.full) or (math.ceil(e.full / 3600) .. " h"))
    parts[#parts + 1] = ("%s %d%% (%s)"):format(e.char, math.floor(e.share * 100 + 0.5), when)
  end
  if #parts == 0 then return "" end
  return FF:T("Rested XP: ") .. table.concat(parts, "  ·  ")
end

local function save() pcall(R.Save, R) end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "PLAYER_UPDATE_RESTING", save)
pcall(FF.On, FF, "UPDATE_EXHAUSTION", save)
pcall(FF.On, FF, "PLAYER_LEVEL_UP", save)
pcall(FF.On, FF, "PLAYER_LOGOUT", save)
