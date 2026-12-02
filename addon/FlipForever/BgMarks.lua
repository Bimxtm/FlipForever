-- FlipForever battleground marks tracker (switch bgMarks).
-- The Warsong Gulch, Arathi Basin and Alterac Valley marks of honor each character holds (bags and bank),
-- the battlegrounds open to your level with their bracket, and the turn-ins the marks pay for.
-- /ff marks lists every character on this realm.
local FF = FlipForever
local BM = {}
FF.BgMarks = BM

-- { key, name, mark item, from level, bracket size }
BM.BGS = {
  { "wsg", "Warsong Gulch", 20558, 10, 10 },
  { "ab", "Arathi Basin", 20559, 20, 10 },
  { "av", "Alterac Valley", 20560, 51, 10 },
}
BM.TURNIN = 3   -- marks of one battleground per repeatable turn-in

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function BM:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.bgMarks ~= false end

-- marks this character holds now: { wsg, ab, av }
function BM:Read()
  local r = {}
  for _, b in ipairs(self.BGS) do
    r[b[1]] = GetItemCount and tonumber(plain(GetItemCount(b[3], true))) or 0
  end
  return r
end

function BM:Save()
  local me = UnitName and plain(UnitName("player"))
  if not me then return nil end
  local db = FF:DB()
  db.chars = db.chars or {}
  db.chars[me] = db.chars[me] or {}
  local r = self:Read()
  r.level = tonumber(plain(UnitLevel and UnitLevel("player"))) or nil
  r.t = time()
  db.chars[me].marks = r
  return r
end

-- the battlegrounds open at a level: { { name, low, high } }
function BM:Brackets(lvl)
  local out = {}
  for _, b in ipairs(self.BGS) do
    if lvl >= b[4] then
      local low, high
      if lvl >= 60 then low, high = 60, 60
      elseif b[1] == "av" then low, high = 51, 60
      else low = math.floor(lvl / 10) * 10; high = low + 9 end
      out[#out + 1] = { name = b[2], low = low, high = high }
    end
  end
  return out
end

-- turn-ins a record pays for: per battleground floor(marks / 3), and sets of one of each
function BM:TurnIns(r)
  local per, sets = {}, math.huge
  for _, b in ipairs(self.BGS) do
    local n = r[b[1]] or 0
    per[b[1]] = math.floor(n / self.TURNIN)
    sets = math.min(sets, n)
  end
  return per, sets == math.huge and 0 or sets
end

-- characters on this realm with marks saved: { { char, rec } }, this one first
function BM:All()
  local db = FF:DB()
  local me = UnitName and plain(UnitName("player"))
  local out = {}
  for cname, info in pairs(db.chars or {}) do
    local r = type(info) == "table" and info.marks
    if r and ((r.wsg or 0) + (r.ab or 0) + (r.av or 0) > 0 or cname == me) then out[#out + 1] = { char = cname, rec = r } end
  end
  table.sort(out, function(a, b)
    if (a.char == me) ~= (b.char == me) then return a.char == me end
    return a.char < b.char
  end)
  return out
end

-- /ff marks
function BM:Command()
  if not self:Enabled() then FF:Print(FF:T("The battleground marks tracker is off (Settings, Features).")); return end
  self:Save()
  local lvl = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local br = {}
  for _, b in ipairs(self:Brackets(lvl)) do br[#br + 1] = ("%s %d-%d"):format(FF:T(b.name), b.low, b.high) end
  if #br == 0 then
    FF:Print(FF:T("Battlegrounds open from level 10 (Warsong Gulch)."))
  else
    FF:Print(FF:T("Your battlegrounds: %s."):format(table.concat(br, ", ")))
  end
  for _, e in ipairs(self:All()) do
    local r = e.rec
    local per, sets = self:TurnIns(r)
    local turn = {}
    for _, b in ipairs(self.BGS) do
      if per[b[1]] > 0 then turn[#turn + 1] = ("%d %s"):format(per[b[1]], FF:T(b[2])) end
    end
    local extra = ""
    if #turn > 0 then extra = FF:T(" - turn-ins of 3: %s"):format(table.concat(turn, ", ")) end
    if sets > 0 then extra = extra .. FF:T("; %d set(s) of one of each"):format(sets) end
    FF:Print(FF:T("  %s%s: Warsong %d, Arathi %d, Alterac %d%s"):format(e.char,
      r.level and (" (" .. r.level .. ")") or "", r.wsg or 0, r.ab or 0, r.av or 0, extra))
  end
  FF:Print(FF:T("Marks are handed in at the battlemasters' camps: 3 of one battleground for bonus honor and reputation with it, one of each for honor and reputation with all three."))
end

local pending
local function save()
  if not (FlipForeverDB and BM:Enabled()) then return end
  if pending then return end
  pending = true
  local run = function() pending = nil; pcall(BM.Save, BM) end
  if C_Timer and C_Timer.After then C_Timer.After(2, run) else run() end
end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "BAG_UPDATE_DELAYED", save)
pcall(FF.On, FF, "BANKFRAME_OPENED", save)
