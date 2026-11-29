-- FlipForever weapon skill tracker (switch weaponSkill).
-- Warns when the skill of a weapon you wear falls 25 or more points behind its cap, and once a day
-- names the weapon types your class can still learn with the weapon masters of your faction.
-- Skills are found by their proficiency spell, so it works in every game language.
local FF = FlipForever
local W = {}
FF.WeaponSkill = W

W.BEHIND = 25
-- weapon type -> proficiency spell
W.SPELL = {
  dagger = 1180, fist = 15590, axe1 = 196, axe2 = 197, mace1 = 198, mace2 = 199, sword1 = 201, sword2 = 202,
  polearm = 200, staff = 227, bow = 264, crossbow = 5011, gun = 266, thrown = 2567,
}
W.NAMES = {
  dagger = "Daggers", fist = "Fist Weapons", axe1 = "One-Handed Axes", axe2 = "Two-Handed Axes",
  mace1 = "One-Handed Maces", mace2 = "Two-Handed Maces", sword1 = "One-Handed Swords", sword2 = "Two-Handed Swords",
  polearm = "Polearms", staff = "Staves", bow = "Bows", crossbow = "Crossbows", gun = "Guns", thrown = "Thrown",
}
-- what each class can learn at a weapon master
W.CLASS = {
  WARRIOR = { "dagger", "fist", "axe1", "axe2", "mace1", "mace2", "sword1", "sword2", "polearm", "staff", "bow", "crossbow", "gun", "thrown" },
  PALADIN = { "axe1", "axe2", "mace1", "mace2", "sword1", "sword2", "polearm" },
  HUNTER = { "dagger", "fist", "axe1", "axe2", "sword1", "sword2", "polearm", "staff", "bow", "crossbow", "gun", "thrown" },
  ROGUE = { "dagger", "fist", "mace1", "sword1", "bow", "crossbow", "gun", "thrown" },
  PRIEST = { "dagger", "mace1", "staff" },
  SHAMAN = { "dagger", "fist", "axe1", "axe2", "mace1", "mace2", "staff" },
  MAGE = { "dagger", "sword1", "staff" },
  WARLOCK = { "dagger", "sword1", "staff" },
  DRUID = { "dagger", "fist", "mace1", "mace2", "staff" },
}
-- weapon masters: name, city, what they teach
W.MASTERS = {
  Alliance = {
    { "Woo Ping", "Stormwind", { crossbow = true, polearm = true, staff = true, sword1 = true, sword2 = true } },
    { "Ilyenia Moonfire", "Darnassus", { bow = true, dagger = true, fist = true, staff = true, thrown = true } },
    { "Bixi Wobblebonk", "Ironforge", { crossbow = true, dagger = true, thrown = true } },
    { "Buliwyf Stonehand", "Ironforge", { fist = true, gun = true, axe1 = true, axe2 = true, mace1 = true, mace2 = true } },
  },
  Horde = {
    { "Hanashi", "Orgrimmar", { bow = true, axe1 = true, axe2 = true, staff = true, thrown = true } },
    { "Sayoc", "Orgrimmar", { bow = true, dagger = true, fist = true, axe1 = true, axe2 = true, thrown = true } },
    { "Ansekhwa", "Thunder Bluff", { gun = true, mace1 = true, mace2 = true, staff = true } },
    { "Archibald", "Undercity", { crossbow = true, dagger = true, sword1 = true, sword2 = true, polearm = true } },
  },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function W:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.weaponSkill ~= false end

function W:Class()
  if not UnitClass then return nil end
  local _, c = UnitClass("player")
  return plain(c)
end

local function known(spell)
  if IsSpellKnown then return plain(IsSpellKnown(spell)) and true or false end
  if IsPlayerSpell then return plain(IsPlayerSpell(spell)) and true or false end
  return false
end

-- skill lines by (localized) name: name -> rank, max
local function skillLines()
  local out = {}
  if not (GetNumSkillLines and GetSkillLineInfo) then return out end
  for i = 1, GetNumSkillLines() or 0 do
    local name, isHeader, _, rank, _, _, maxRank = GetSkillLineInfo(i)
    name = plain(name)
    if name and not plain(isHeader) then out[name] = { tonumber(plain(rank)) or 0, tonumber(plain(maxRank)) or 0 } end
  end
  return out
end

-- item subclass of a weapon -> weapon type
W.SUBCLASS = { [0] = "axe1", [1] = "axe2", [2] = "bow", [3] = "gun", [4] = "mace1", [5] = "mace2", [6] = "polearm",
  [7] = "sword1", [8] = "sword2", [10] = "staff", [13] = "fist", [15] = "dagger", [16] = "thrown", [18] = "crossbow" }

-- the weapon types you wear (main hand, off hand, ranged)
function W:Equipped()
  local out = {}
  if not (GetInventoryItemID and GetItemInfoInstant) then return out end
  for _, slot in ipairs({ 16, 17, 18 }) do
    local id = plain(GetInventoryItemID("player", slot))
    if id then
      local _, _, _, _, _, classID, subID = GetItemInfoInstant(id)
      local kind = plain(classID) == 2 and self.SUBCLASS[plain(subID)]
      if kind then out[kind] = true end
    end
  end
  return out
end

-- weapon skills of the weapons you wear that are behind: { { kind, name, rank, max } }
function W:Behind()
  local lines, out, worn = skillLines(), {}, self:Equipped()
  for kind, spell in pairs(self.SPELL) do
    if worn[kind] and known(spell) then
      local name = GetSpellInfo and plain(GetSpellInfo(spell)) or FF:T(self.NAMES[kind])
      local s = name and lines[name]
      if s and s[2] > 0 and s[2] - s[1] >= self.BEHIND then
        out[#out + 1] = { kind = kind, name = name, rank = s[1], max = s[2] }
      end
    end
  end
  table.sort(out, function(a, b) return (a.max - a.rank) > (b.max - b.rank) end)
  return out
end

-- weapon types your class can still learn, with the masters of your faction who teach them
-- -> { kinds }, { "Name (City)" }
function W:Learnable()
  local kinds, masters = {}, {}
  local list = self.CLASS[self:Class() or ""]
  if not list then return kinds, masters end
  for _, k in ipairs(list) do if not known(self.SPELL[k]) then kinds[#kinds + 1] = k end end
  local faction = UnitFactionGroup and plain(UnitFactionGroup("player"))
  for _, m in ipairs(self.MASTERS[faction or ""] or {}) do
    for _, k in ipairs(kinds) do
      if m[3][k] then masters[#masters + 1] = ("%s (%s)"):format(m[1], FF:T(m[2])) break end
    end
  end
  return kinds, masters
end

W.warned = {} -- skill -> cap it was warned at
function W:Check(daily)
  if not self:Enabled() then return nil end
  local lines = {}
  local behind = {}
  for _, b in ipairs(self:Behind()) do
    if self.warned[b.kind] ~= b.max then
      self.warned[b.kind] = b.max
      behind[#behind + 1] = ("%s %d/%d"):format(b.name, b.rank, b.max)
    end
  end
  if #behind > 0 then lines[#lines + 1] = FF:T("Weapon skill behind your level: %s. Fight with it on easy enemies to catch up."):format(table.concat(behind, ", ")) end
  if daily and FF.Advisor and FF.Advisor.CharStore then
    local store, day = FF.Advisor:CharStore(), date("%Y-%m-%d")
    local level = tonumber(plain(UnitLevel and UnitLevel("player"))) or 0
    if store.weaponTip ~= day and level >= 10 then
      local kinds, masters = self:Learnable()
      if #kinds > 0 and #masters > 0 then
        store.weaponTip = day
        local names = {}
        for _, k in ipairs(kinds) do names[#names + 1] = FF:T(self.NAMES[k]) end
        lines[#lines + 1] = FF:T("Weapons you can still learn: %s. Weapon masters: %s."):format(table.concat(names, ", "), table.concat(masters, ", "))
      end
    end
  end
  if #lines == 0 then return nil end
  for _, l in ipairs(lines) do FF:Print(l) end
  return table.concat(lines, "\n")
end

pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function()
  if C_Timer and C_Timer.After then C_Timer.After(8, function() pcall(W.Check, W, true) end) else pcall(W.Check, W, true) end
end)
pcall(FF.On, FF, "PLAYER_EQUIPMENT_CHANGED", function(slot)
  if slot == 16 or slot == 17 or slot == 18 then pcall(W.Check, W) end
end)
pcall(FF.On, FF, "PLAYER_LEVEL_UP", function()
  if C_Timer and C_Timer.After then C_Timer.After(3, function() pcall(W.Check, W) end) else pcall(W.Check, W) end
end)
