-- FlipForever world buff tracker (switch worldBuffs).
-- The world buffs each character has (Rallying Cry of the Dragonslayer, Warchief's Blessing, Spirit of
-- Zandalar, Songflower Serenade, the Dire Maul tribute buffs, Darkmoon fortunes) and when they end.
-- /ff wbuffs lists every character on this realm; the app shows them on its Dashboard; a warning when one
-- has 5 minutes left.
local FF = FlipForever
local WB = {}
FF.WorldBuffs = WB

WB.WARN = 300
-- spell id -> name (the name is the fallback for clients without spell ids)
WB.BUFFS = {
  [22888] = "Rallying Cry of the Dragonslayer",
  [16609] = "Warchief's Blessing",
  [24425] = "Spirit of Zandalar",
  [15366] = "Songflower Serenade",
  [22817] = "Fengus' Ferocity",
  [22818] = "Mol'dar's Moxie",
  [22820] = "Slip'kik's Savvy",
  [23768] = "Sayge's Dark Fortune of Damage",
  [23736] = "Sayge's Dark Fortune of Agility",
  [23766] = "Sayge's Dark Fortune of Intelligence",
  [23738] = "Sayge's Dark Fortune of Spirit",
  [23737] = "Sayge's Dark Fortune of Stamina",
  [23735] = "Sayge's Dark Fortune of Strength",
  [23767] = "Sayge's Dark Fortune of Armor",
  [23769] = "Sayge's Dark Fortune of Resistance",
}
local byName = {}
for _, n in pairs(WB.BUFFS) do byName[n] = true end

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function WB:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.worldBuffs ~= false end

-- the world buffs on you now: { { name, ends (unix time) } }, soonest end first
function WB:Read()
  local out = {}
  if not UnitAura then return out end
  local now, gt = time(), GetTime and GetTime() or 0
  for i = 1, 40 do
    local name, _, _, _, duration, expires, _, _, _, id = UnitAura("player", i, "HELPFUL")
    name = plain(name)
    if not name then break end
    id = tonumber(plain(id))
    local known = (id and self.BUFFS[id]) or (byName[name] and name)
    expires = tonumber(plain(expires)) or 0
    if known and expires > 0 then
      out[#out + 1] = { name = known, ends = now + math.floor(expires - gt) }
    end
  end
  table.sort(out, function(a, b) return a.ends < b.ends end)
  return out
end

function WB:Save()
  if not self:Enabled() or not (FF.Advisor and FF.Advisor.CharStore) then return nil end
  local list = self:Read()
  FF.Advisor:CharStore().worldBuffs = { list = list, t = time() }
  return list
end

local function left(secs)
  secs = math.max(0, math.floor(secs))
  local h, m = math.floor(secs / 3600), math.floor(secs % 3600 / 60)
  if h > 0 then return FF:T("%d h %d min"):format(h, m) end
  return FF:T("%d min"):format(math.max(1, m))
end

-- warn once per buff when it has WB.WARN seconds or less left; returns the warned names
function WB:Check(now)
  if not self:Enabled() then return nil end
  now = now or time()
  self.warned = self.warned or {}
  local out
  for _, e in ipairs(self:Save() or {}) do
    local rest = e.ends - now
    local key = e.name .. ":" .. e.ends
    if rest > 0 and rest <= self.WARN and not self.warned[key] then
      self.warned[key] = true
      out = out or {}
      out[#out + 1] = e.name
      FF:Print(FF:T("%s runs out in %s."):format(e.name, left(rest)))
    end
  end
  return out
end

-- characters on this realm with world buffs that have not ended: { { char, list } }, this one first
function WB:All(now)
  now = now or time()
  local db = FF.DB and FF:DB()
  local me = UnitName and plain(UnitName("player"))
  local out = {}
  for cname, info in pairs(db and db.chars or {}) do
    local live = {}
    for _, e in ipairs(type(info) == "table" and info.worldBuffs and info.worldBuffs.list or {}) do
      if (e.ends or 0) > now then live[#live + 1] = e end
    end
    if #live > 0 then out[#out + 1] = { char = cname, list = live } end
  end
  table.sort(out, function(a, b)
    if (a.char == me) ~= (b.char == me) then return a.char == me end
    return a.char < b.char
  end)
  return out
end

-- /ff wbuffs
function WB:Command()
  if not self:Enabled() then FF:Print(FF:T("The world buff tracker is off (Settings, Features).")); return end
  pcall(self.Save, self)
  local now = time()
  local all = self:All(now)
  if #all == 0 then FF:Print(FF:T("None of your characters on this realm has a world buff.")); return end
  for _, c in ipairs(all) do
    local parts = {}
    for _, e in ipairs(c.list) do parts[#parts + 1] = FF:T("%s (%s left)"):format(e.name, left(e.ends - now)) end
    FF:Print(c.char .. ": " .. table.concat(parts, ", "))
  end
end

local function save() if FlipForeverDB then pcall(WB.Save, WB) end end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "PLAYER_LOGOUT", save)
if C_Timer and C_Timer.NewTicker then
  C_Timer.NewTicker(30, function() if FlipForeverDB then pcall(WB.Check, WB) end end)
end
