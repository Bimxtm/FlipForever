-- FlipForever experience per hour (switch xpPerHour).
-- Builds on the session XP counted in Leveling.lua: how much of it came from quests (the experience a
-- turned-in quest gives) and how much from kills and the rest, how many kills and quests that took, and
-- at those averages how many more kills or quests the next level needs. /ff xp lists it; the Overview's
-- leveling line adds the quest share.
local FF = FlipForever
local XR = {}
FF.XpRate = XR

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function XR:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.xpPerHour ~= false end

function XR:Reset() self.questXP, self.quests, self.kills = 0, 0, 0 end
XR:Reset()

function XR:QuestDone(xp)
  xp = tonumber(plain(xp))
  if not xp or xp <= 0 then return end
  self.questXP = self.questXP + xp
  self.quests = self.quests + 1
end

function XR:Kill() self.kills = self.kills + 1 end

local function thousands(n)
  local s = tostring(math.floor(n + 0.5))
  local out = s:reverse():gsub("(%d%d%d)", "%1,"):reverse()
  return (out:gsub("^,", ""))
end

local function duration(secs)
  secs = math.floor(secs + 0.5)
  local h, m = math.floor(secs / 3600), math.floor((secs % 3600) / 60)
  if h > 0 then return FF:T("%d h %d min"):format(h, m) end
  return FF:T("%d min"):format(math.max(1, m))
end

-- this session: { total, questXP, otherXP, quests, kills, perHour, left, level }
function XR:Stats()
  local LV = FF.Leveling
  if LV and LV.Update then pcall(LV.Update, LV) end
  local total = LV and LV.gained or 0
  local q = math.min(self.questXP, total)
  local lvl = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local cur = tonumber(plain(UnitXP and UnitXP("player"))) or 0
  local max = tonumber(plain(UnitXPMax and UnitXPMax("player"))) or 0
  return {
    total = total, questXP = q, otherXP = total - q, quests = self.quests, kills = self.kills,
    perHour = LV and LV.PerHour and LV:PerHour() or nil, left = math.max(0, max - cur), level = lvl,
    secs = LV and LV.started and GetTime and (GetTime() - LV.started) or 0,
  }
end

-- the part added to the Overview's leveling line ("" when off or nothing gained yet)
function XR:Part()
  if not self:Enabled() then return "" end
  local s = self:Stats()
  if s.total <= 0 then return "" end
  return FF:T("%d%% from quests"):format(math.floor(s.questXP * 100 / s.total + 0.5))
end

-- /ff xp
function XR:Command()
  if not self:Enabled() then FF:Print(FF:T("Experience per hour is off (Settings, Features).")); return end
  local s = self:Stats()
  local cap = FF.Leveling and FF.Leveling.MAX_LEVEL or 60
  if s.level >= cap then FF:Print(FF:T("You are at the level cap.")); return end
  if s.total <= 0 then FF:Print(FF:T("No experience gained yet this session.")); return end
  local rate = s.perHour
  FF:Print(FF:T("Experience this session: %s in %s%s."):format(thousands(s.total), duration(s.secs),
    rate and FF:T(" - %s per hour"):format(thousands(rate)) or ""))
  local killAvg = s.kills > 0 and s.otherXP / s.kills or nil
  local questAvg = s.quests > 0 and s.questXP / s.quests or nil
  FF:Print(FF:T("From quests: %s (%d quest(s)); from kills and the rest: %s (%d kill(s))."):format(
    thousands(s.questXP), s.quests, thousands(s.otherXP), s.kills))
  if s.left > 0 then
    local parts = {}
    if rate then parts[#parts + 1] = FF:T("in %s at this pace"):format(duration(s.left / rate * 3600)) end
    if killAvg and killAvg > 0 then parts[#parts + 1] = FF:T("about %d kills"):format(math.ceil(s.left / killAvg)) end
    if questAvg and questAvg > 0 then parts[#parts + 1] = FF:T("about %d quests"):format(math.ceil(s.left / questAvg)) end
    if #parts > 0 then
      FF:Print(FF:T("Level %d: %s XP to go - %s."):format(s.level + 1, thousands(s.left), table.concat(parts, ", ")))
    end
  end
end

-- QUEST_TURNED_IN gives the quest's experience; every XP gain from a kill comes with CHAT_MSG_COMBAT_XP_GAIN
pcall(FF.On, FF, "QUEST_TURNED_IN", function(_, xp) XR:QuestDone(xp) end)
pcall(FF.On, FF, "CHAT_MSG_COMBAT_XP_GAIN", function() XR:Kill() end)
pcall(FF.On, FF, "PLAYER_LOGIN", function() XR:Reset() end)
