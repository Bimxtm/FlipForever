-- FlipForever raid and dungeon lockout tracker (switch lockoutTracker).
-- Remembers the instances each character is saved to and when they reset (from the game's raid info),
-- so /ff lockouts lists every character on this realm, and the app shows them on its Dashboard.
-- A short note when a character gets saved to a new instance.
local FF = FlipForever
local LO = {}
FF.Lockouts = LO

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function LO:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.lockoutTracker ~= false end

-- "2 d 5 h", "3 h 10 min", "12 min"
function LO:Left(secs)
  secs = math.max(0, math.floor(secs or 0))
  local d, h, m = math.floor(secs / 86400), math.floor(secs % 86400 / 3600), math.floor(secs % 3600 / 60)
  if d > 0 then return FF:T("%d d %d h"):format(d, h) end
  if h > 0 then return FF:T("%d h %d min"):format(h, m) end
  return FF:T("%d min"):format(math.max(1, m))
end

-- the game's lockouts now: { { name, id, reset (unix time), raid, done, total } }
function LO:Read()
  local out = {}
  if not (GetNumSavedInstances and GetSavedInstanceInfo) then return out end
  local now = time()
  for i = 1, tonumber(plain(GetNumSavedInstances())) or 0 do
    local name, id, reset, _, locked, _, _, isRaid, _, _, total, done = GetSavedInstanceInfo(i)
    name, reset = plain(name), tonumber(plain(reset))
    if name and reset and reset > 0 and plain(locked) ~= false then
      out[#out + 1] = { name = name, id = tonumber(plain(id)), reset = now + reset, raid = plain(isRaid) and true or false,
                        done = tonumber(plain(done)), total = tonumber(plain(total)) }
    end
  end
  table.sort(out, function(a, b) return a.reset < b.reset end)
  return out
end

-- save this character's lockouts; returns the names saved since the last record (a note for each)
function LO:Save()
  if not self:Enabled() or not (FF.Advisor and FF.Advisor.CharStore) then return nil end
  local store = FF.Advisor:CharStore()
  local before = {}
  for _, e in ipairs(store.lockouts and store.lockouts.list or {}) do
    if (e.reset or 0) > time() then before[e.name] = true end
  end
  local list = self:Read()
  local first = store.lockouts == nil
  store.lockouts = { list = list, t = time() }
  local new
  for _, e in ipairs(list) do
    if not before[e.name] and not first then
      new = new or {}
      new[#new + 1] = e.name
      FF:Print(FF:T("Saved to %s - it resets in %s (/ff lockouts)."):format(e.name, self:Left(e.reset - time())))
    end
  end
  return new
end

-- every character on this realm with a lockout that has not reset yet: { { char, list } }, this one first
function LO:All()
  local db = FF.DB and FF:DB()
  local me = UnitName and plain(UnitName("player"))
  local now, out = time(), {}
  for cname, info in pairs(db and db.chars or {}) do
    local live = {}
    for _, e in ipairs(type(info) == "table" and info.lockouts and info.lockouts.list or {}) do
      if (e.reset or 0) > now then live[#live + 1] = e end
    end
    if #live > 0 then out[#out + 1] = { char = cname, list = live } end
  end
  table.sort(out, function(a, b)
    if (a.char == me) ~= (b.char == me) then return a.char == me end
    return a.char < b.char
  end)
  return out
end

function LO:Line(e)
  local text = e.name
  if e.total and e.total > 0 and e.done then text = text .. FF:T(" (%d/%d bosses)"):format(e.done, e.total) end
  return text .. ": " .. FF:T("resets in %s"):format(self:Left(e.reset - time()))
end

-- /ff lockouts
function LO:Command()
  if not self:Enabled() then FF:Print(FF:T("The lockout tracker is off (Settings, Features).")); return end
  if RequestRaidInfo then pcall(RequestRaidInfo) end
  pcall(self.Save, self)
  local all = self:All()
  if #all == 0 then FF:Print(FF:T("None of your characters on this realm is saved to an instance.")); return end
  for _, c in ipairs(all) do
    local parts = {}
    for _, e in ipairs(c.list) do parts[#parts + 1] = self:Line(e) end
    FF:Print(c.char .. ": " .. table.concat(parts, "; "))
  end
end

pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function()
  if FlipForeverDB and LO:Enabled() and RequestRaidInfo then pcall(RequestRaidInfo) end
end)
pcall(FF.On, FF, "UPDATE_INSTANCE_INFO", function() if FlipForeverDB then pcall(LO.Save, LO) end end)
