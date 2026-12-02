-- FlipForever honor tracker (switch honorTracker).
-- Remembers each character's honorable kills and honor this week, its PvP rank and the progress toward the
-- next one, and when the weekly honor reset comes. /ff honor lists every character on this realm with PvP
-- activity; the app shows them on its Dashboard. A note when a character reaches a new rank.
local FF = FlipForever
local HO = {}
FF.Honor = HO

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

local function num(v) return tonumber(plain(v)) or 0 end

function HO:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.honorTracker ~= false end

-- rank name for a rank id (5 = first rank); nil without a rank
function HO:RankName(id)
  if not id or id < 5 then return nil end
  local name = GetPVPRankInfo and plain(GetPVPRankInfo(id))
  return name or FF:T("Rank %d"):format(id - 4)
end

-- the game's numbers now: { hk, honor (this week), todayHK, rank, rankName, progress (0-1), lastWeekHK, lastWeekHonor, reset }
function HO:Read()
  local r = {}
  if GetPVPThisWeekStats then
    local hk, honor = GetPVPThisWeekStats()
    r.hk, r.honor = num(hk), num(honor)
  end
  if GetPVPSessionStats then r.todayHK = num((GetPVPSessionStats())) end
  if GetPVPLastWeekStats then
    local hk, _, honor = GetPVPLastWeekStats()
    r.lastHK, r.lastHonor = num(hk), num(honor)
  end
  r.rank = UnitPVPRank and num(UnitPVPRank("player")) or 0
  r.rankName = self:RankName(r.rank)
  r.progress = GetPVPRankProgress and math.min(1, math.max(0, num(GetPVPRankProgress()))) or 0
  if C_DateAndTime and C_DateAndTime.GetSecondsUntilWeeklyReset then
    local left = tonumber(plain(C_DateAndTime.GetSecondsUntilWeeklyReset()))
    if left and left > 0 then r.reset = time() + left end
  end
  return r
end

-- save this character's numbers; returns the new rank name when the rank went up since the last record
function HO:Save()
  if not self:Enabled() or not (FF.Advisor and FF.Advisor.CharStore) then return nil end
  local store = FF.Advisor:CharStore()
  local before = store.honor
  local r = self:Read()
  r.t = time()
  store.honor = r
  if before and r.rank > (before.rank or 0) and r.rankName then
    FF:Print(FF:T("New PvP rank: %s (/ff honor)."):format(r.rankName))
    return r.rankName
  end
  return nil
end

local function left(secs)
  secs = math.max(0, math.floor(secs))
  local d, h = math.floor(secs / 86400), math.floor(secs % 86400 / 3600)
  if d > 0 then return FF:T("%d d %d h"):format(d, h) end
  return FF:T("%d h %d min"):format(h, math.floor(secs % 3600 / 60))
end

-- one line for a character's record (a week that has reset since shows as a new week)
function HO:Line(r)
  local now = time()
  local fresh = r.reset and r.reset <= now
  local parts = {}
  if r.rankName then
    parts[#parts + 1] = FF:T("%s, %d%% to the next rank"):format(r.rankName, math.floor((r.progress or 0) * 100))
  else
    parts[#parts + 1] = FF:T("no rank yet")
  end
  if fresh then
    parts[#parts + 1] = FF:T("new week since %s"):format(date and date("%d %b", r.reset) or "")
  else
    parts[#parts + 1] = FF:T("this week %d honorable kills, %d honor"):format(r.hk or 0, r.honor or 0)
    if r.reset then parts[#parts + 1] = FF:T("reset in %s"):format(left(r.reset - now)) end
  end
  return table.concat(parts, "; ")
end

-- characters on this realm with a rank or kills: { { char, rec } }, this one first
function HO:All()
  local db = FF.DB and FF:DB()
  local me = UnitName and plain(UnitName("player"))
  local out = {}
  for cname, info in pairs(db and db.chars or {}) do
    local r = type(info) == "table" and info.honor
    if r and ((r.rank or 0) >= 5 or (r.hk or 0) > 0 or (r.lastHK or 0) > 0) then out[#out + 1] = { char = cname, rec = r } end
  end
  table.sort(out, function(a, b)
    if (a.char == me) ~= (b.char == me) then return a.char == me end
    return a.char < b.char
  end)
  return out
end

-- /ff honor
function HO:Command()
  if not self:Enabled() then FF:Print(FF:T("The honor tracker is off (Settings, Features).")); return end
  pcall(self.Save, self)
  local all = self:All()
  if #all == 0 then FF:Print(FF:T("None of your characters on this realm has honorable kills or a PvP rank yet.")); return end
  for _, c in ipairs(all) do FF:Print(c.char .. ": " .. self:Line(c.rec)) end
end

local function save() if FlipForeverDB then pcall(HO.Save, HO) end end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "PLAYER_PVP_KILLS_CHANGED", save)
pcall(FF.On, FF, "PLAYER_PVP_RANK_CHANGED", save)
