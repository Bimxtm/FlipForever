-- FlipForever elixir and flask timer (switch elixirTimer).
-- The elixirs, flasks and food buffs on you with the time each has left, and a warning when one has 2
-- minutes left while you are inside a dungeon or raid. /ff elixirs lists them.
local FF = FlipForever
local EL = {}
FF.Elixirs = EL

EL.WARN = 120
-- buff names that come from a consumable but do not say so in their name
EL.NAMES = {
  ["Well Fed"] = "food", ["Mana Regeneration"] = "food", ["Increased Stamina"] = "food", ["Increased Intellect"] = "food",
  ["Increased Agility"] = "food",
  ["Health II"] = "elixir", ["Greater Firepower"] = "elixir", ["Fire Power"] = "elixir", ["Shadow Power"] = "elixir",
  ["Frost Power"] = "elixir", ["Greater Agility"] = "elixir", ["Greater Intellect"] = "elixir", ["Greater Armor"] = "elixir",
  ["Rage of Ages"] = "elixir", ["Spirit of Boar"] = "elixir", ["Strike of the Scorpok"] = "elixir",
  ["Infallible Mind"] = "elixir", ["Spiritual Domination"] = "elixir", ["Juju Power"] = "elixir", ["Juju Might"] = "elixir",
  ["Winterfall Firewater"] = "elixir", ["Gift of Arthas"] = "elixir", ["Arcane Elixir"] = "elixir",
  ["Greater Arcane Elixir"] = "elixir", ["Lesser Agility"] = "elixir",
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function EL:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.elixirTimer ~= false end

-- what kind of consumable a buff name is: "flask", "elixir", "food" or nil
function EL:Kind(name)
  if not name then return nil end
  if name:find("^Flask of") then return "flask" end
  if self.NAMES[name] then return self.NAMES[name] end
  if name:find("Elixir") then return "elixir" end
  return nil
end

-- the consumable buffs on you now: { { name, kind, left (seconds) } }, soonest end first
function EL:Read()
  local out = {}
  if not UnitAura then return out end
  local gt = GetTime and GetTime() or 0
  for i = 1, 40 do
    local name, _, _, _, _, expires = UnitAura("player", i, "HELPFUL")
    name = plain(name)
    if not name then break end
    local kind = self:Kind(name)
    expires = tonumber(plain(expires)) or 0
    if kind and expires > 0 then out[#out + 1] = { name = name, kind = kind, left = math.floor(expires - gt), ends = expires } end
  end
  table.sort(out, function(a, b) return a.left < b.left end)
  return out
end

local function inside()
  if not IsInInstance then return false end
  local inInst, kind = IsInInstance()
  kind = plain(kind)
  return plain(inInst) and (kind == "party" or kind == "raid") or false
end

local function left(secs)
  secs = math.max(0, math.floor(secs))
  local h, m = math.floor(secs / 3600), math.floor(secs % 3600 / 60)
  if h > 0 then return FF:T("%d h %d min"):format(h, m) end
  if m > 0 then return FF:T("%d min"):format(m) end
  return FF:T("%d sec"):format(secs)
end

-- inside a dungeon or raid: warn once per buff when it has EL.WARN seconds or less left; returns the warned names
function EL:Check()
  if not self:Enabled() or not inside() then return nil end
  self.warned = self.warned or {}
  local out
  for _, e in ipairs(self:Read()) do
    local key = e.name .. ":" .. math.floor(e.ends)
    if e.left > 0 and e.left <= self.WARN and not self.warned[key] then
      self.warned[key] = true
      out = out or {}
      out[#out + 1] = e.name
      FF:Print(FF:T("%s runs out in %s - time to drink or eat again."):format(e.name, left(e.left)))
    end
  end
  return out
end

-- /ff elixirs
function EL:Command()
  if not self:Enabled() then FF:Print(FF:T("The elixir and flask timer is off (Settings, Features).")); return end
  local list = self:Read()
  if #list == 0 then FF:Print(FF:T("No elixir, flask or food buff on you.")); return end
  local parts = {}
  for _, e in ipairs(list) do parts[#parts + 1] = FF:T("%s (%s, %s left)"):format(e.name, FF:T(e.kind), left(e.left)) end
  FF:Print(FF:T("Active: %s."):format(table.concat(parts, ", ")))
end

if C_Timer and C_Timer.NewTicker then
  C_Timer.NewTicker(15, function() if FlipForeverDB then pcall(EL.Check, EL) end end)
end
