-- FlipForever gathering skill-up guide (switch gatherGuide).
-- For Herbalism, Mining and Skinning: the herbs, ores or beasts that still give skill-ups at your skill
-- (orange and yellow first), the zones near your level where they are found, and their auction value.
-- When a new herb or ore comes within reach of your skill, one note names it. /ff gatherguide lists it all.
-- Skill levels are the classic ones; zones are the vanilla zones with their usual level ranges.
local FF = FlipForever
local GG = {}
FF.GatherGuide = GG

GG.ZONES_SHOWN = 3
GG.TARGETS = 3

-- zone level ranges
GG.ZONE_LEVELS = {
  ["Durotar"] = { 1, 10 }, ["Mulgore"] = { 1, 10 }, ["Tirisfal Glades"] = { 1, 10 }, ["Elwynn Forest"] = { 1, 10 },
  ["Dun Morogh"] = { 1, 10 }, ["Teldrassil"] = { 1, 10 }, ["The Barrens"] = { 10, 25 }, ["Westfall"] = { 10, 20 },
  ["Loch Modan"] = { 10, 20 }, ["Darkshore"] = { 10, 20 }, ["Silverpine Forest"] = { 10, 20 },
  ["Redridge Mountains"] = { 15, 25 }, ["Stonetalon Mountains"] = { 15, 27 }, ["Ashenvale"] = { 18, 30 },
  ["Duskwood"] = { 18, 30 }, ["Wetlands"] = { 20, 30 }, ["Hillsbrad Foothills"] = { 20, 30 },
  ["Thousand Needles"] = { 25, 35 }, ["Alterac Mountains"] = { 30, 40 }, ["Arathi Highlands"] = { 30, 40 },
  ["Desolace"] = { 30, 40 }, ["Stranglethorn Vale"] = { 30, 45 }, ["Badlands"] = { 35, 45 },
  ["Dustwallow Marsh"] = { 35, 45 }, ["Swamp of Sorrows"] = { 35, 45 }, ["Feralas"] = { 40, 50 },
  ["The Hinterlands"] = { 40, 50 }, ["Tanaris"] = { 40, 50 }, ["Searing Gorge"] = { 43, 50 },
  ["Azshara"] = { 45, 55 }, ["Blasted Lands"] = { 45, 55 }, ["Un'Goro Crater"] = { 48, 55 }, ["Felwood"] = { 48, 55 },
  ["Burning Steppes"] = { 50, 58 }, ["Western Plaguelands"] = { 51, 58 }, ["Eastern Plaguelands"] = { 53, 60 },
  ["Winterspring"] = { 55, 60 }, ["Silithus"] = { 55, 60 },
}

local START = { "Durotar", "Mulgore", "Tirisfal Glades", "Elwynn Forest", "Dun Morogh", "Teldrassil" }
local function z(...)
  local out = {}
  for _, v in ipairs({ ... }) do
    if type(v) == "table" then for _, n in ipairs(v) do out[#out + 1] = n end else out[#out + 1] = v end
  end
  return out
end

-- { name, skill, item, zones }
GG.DATA = {
  Mining = {
    { "Copper", 1, 2770, z(START, "The Barrens", "Westfall", "Loch Modan", "Darkshore", "Silverpine Forest") },
    { "Tin", 65, 2771, z("The Barrens", "Westfall", "Redridge Mountains", "Loch Modan", "Stonetalon Mountains", "Ashenvale",
      "Wetlands", "Hillsbrad Foothills", "Duskwood", "Silverpine Forest") },
    { "Silver", 75, 2775, z("Redridge Mountains", "Stonetalon Mountains", "Ashenvale", "Wetlands", "Hillsbrad Foothills", "Duskwood") },
    { "Iron", 125, 2772, z("Arathi Highlands", "Desolace", "Stranglethorn Vale", "Badlands", "Dustwallow Marsh", "Thousand Needles",
      "Alterac Mountains", "Swamp of Sorrows", "Hillsbrad Foothills") },
    { "Gold", 155, 2776, z("Arathi Highlands", "Desolace", "Stranglethorn Vale", "Badlands", "Tanaris", "The Hinterlands") },
    { "Mithril", 175, 3858, z("Tanaris", "Feralas", "The Hinterlands", "Searing Gorge", "Badlands", "Azshara", "Blasted Lands",
      "Stranglethorn Vale", "Felwood") },
    { "Truesilver", 230, 7911, z("Tanaris", "Feralas", "The Hinterlands", "Searing Gorge", "Azshara", "Un'Goro Crater") },
    { "Small Thorium", 245, 10620, z("Un'Goro Crater", "Felwood", "Winterspring", "Burning Steppes", "Western Plaguelands",
      "Eastern Plaguelands", "Silithus", "Azshara", "Blasted Lands") },
    { "Rich Thorium", 275, 10620, z("Un'Goro Crater", "Winterspring", "Eastern Plaguelands", "Burning Steppes", "Silithus") },
  },
  Herbalism = {
    { "Peacebloom", 1, 2447, z(START, "The Barrens", "Westfall", "Darkshore", "Loch Modan", "Silverpine Forest") },
    { "Silverleaf", 1, 765, z(START, "The Barrens", "Westfall", "Darkshore", "Loch Modan", "Silverpine Forest") },
    { "Earthroot", 15, 2449, z(START, "The Barrens", "Westfall", "Loch Modan", "Darkshore", "Silverpine Forest") },
    { "Mageroyal", 50, 785, z("The Barrens", "Westfall", "Darkshore", "Loch Modan", "Silverpine Forest", "Redridge Mountains") },
    { "Briarthorn", 70, 2450, z("The Barrens", "Westfall", "Darkshore", "Silverpine Forest", "Redridge Mountains",
      "Stonetalon Mountains", "Ashenvale", "Duskwood", "Loch Modan") },
    { "Stranglekelp", 85, 3820, z("Westfall", "The Barrens", "Darkshore", "Wetlands", "Stranglethorn Vale") },
    { "Bruiseweed", 100, 2453, z("The Barrens", "Stonetalon Mountains", "Ashenvale", "Redridge Mountains", "Duskwood", "Wetlands",
      "Hillsbrad Foothills") },
    { "Wild Steelbloom", 115, 3355, z("Stonetalon Mountains", "Thousand Needles", "Arathi Highlands", "Badlands",
      "Stranglethorn Vale", "Desolace", "Duskwood", "Wetlands") },
    { "Grave Moss", 120, 3369, z("Duskwood", "Desolace", "Arathi Highlands", "Wetlands") },
    { "Kingsblood", 125, 3356, z("Ashenvale", "Stonetalon Mountains", "Duskwood", "Hillsbrad Foothills", "Wetlands",
      "Stranglethorn Vale", "Thousand Needles", "Desolace", "Arathi Highlands") },
    { "Liferoot", 150, 3357, z("Wetlands", "Hillsbrad Foothills", "Arathi Highlands", "Stranglethorn Vale", "Dustwallow Marsh",
      "Swamp of Sorrows", "Desolace") },
    { "Fadeleaf", 160, 3818, z("Stranglethorn Vale", "Swamp of Sorrows", "Arathi Highlands", "Badlands", "Dustwallow Marsh") },
    { "Goldthorn", 170, 3821, z("Stranglethorn Vale", "Arathi Highlands", "Dustwallow Marsh", "Feralas", "The Hinterlands",
      "Swamp of Sorrows") },
    { "Khadgar's Whisker", 185, 3358, z("Arathi Highlands", "Stranglethorn Vale", "Dustwallow Marsh", "The Hinterlands",
      "Feralas", "Swamp of Sorrows") },
    { "Wintersbite", 195, 3819, z("Alterac Mountains") },
    { "Firebloom", 205, 4625, z("Searing Gorge", "Badlands", "Tanaris", "Blasted Lands") },
    { "Purple Lotus", 210, 8831, z("Feralas", "Tanaris", "The Hinterlands", "Azshara", "Stranglethorn Vale", "Ashenvale") },
    { "Arthas' Tears", 220, 8836, z("Western Plaguelands", "Eastern Plaguelands", "Felwood") },
    { "Sungrass", 230, 8838, z("Feralas", "The Hinterlands", "Azshara", "Un'Goro Crater", "Felwood", "Silithus",
      "Western Plaguelands", "Eastern Plaguelands", "Blasted Lands") },
    { "Blindweed", 235, 8839, z("Swamp of Sorrows", "Un'Goro Crater") },
    { "Ghost Mushroom", 245, 8845, z("The Hinterlands", "Un'Goro Crater") },
    { "Gromsblood", 250, 8846, z("Felwood", "Desolace", "Blasted Lands", "Ashenvale") },
    { "Golden Sansam", 260, 13464, z("Feralas", "The Hinterlands", "Azshara", "Un'Goro Crater", "Felwood", "Burning Steppes",
      "Eastern Plaguelands") },
    { "Dreamfoil", 270, 13463, z("Un'Goro Crater", "Felwood", "Azshara", "Silithus", "Western Plaguelands",
      "Eastern Plaguelands", "Burning Steppes", "Winterspring") },
    { "Mountain Silversage", 280, 13465, z("Winterspring", "Un'Goro Crater", "Burning Steppes", "Azshara", "Silithus", "Felwood",
      "Eastern Plaguelands") },
    { "Plaguebloom", 285, 13466, z("Western Plaguelands", "Eastern Plaguelands", "Felwood") },
    { "Icecap", 290, 13467, z("Winterspring") },
    { "Black Lotus", 300, 13468, z("Burning Steppes", "Winterspring", "Silithus", "Eastern Plaguelands") },
  },
}

-- leather by beast level: { up to level, name, item }
GG.LEATHER = { { 20, "Light Leather", 2318 }, { 30, "Medium Leather", 2319 }, { 40, "Heavy Leather", 4234 },
               { 50, "Thick Leather", 4304 }, { 63, "Rugged Leather", 8170 } }

function GG:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.gatherGuide ~= false end

-- skill-up colour of a node needing `req` at skill `skill`: orange, yellow, green, grey (nil = too low)
function GG:Color(req, skill)
  if skill < req then return nil end
  if skill < req + 25 then return "orange" end
  if skill < req + 50 then return "yellow" end
  if skill < req + 100 then return "green" end
  return "grey"
end

-- skinning skill needed for a beast of a level
function GG:SkinReq(level)
  if level <= 10 then return 1 end
  if level <= 20 then return (level - 10) * 10 end
  return level * 5
end

-- zones near a player level from a list, closest first
function GG:NearZones(zones, level)
  local list = {}
  for _, name in ipairs(zones) do
    local r = self.ZONE_LEVELS[name]
    if r then
      local d = level < r[1] and (r[1] - level) or (level > r[2] and (level - r[2]) or 0)
      list[#list + 1] = { name = name, min = r[1], max = r[2], d = d }
    end
  end
  table.sort(list, function(a, b)
    if a.d ~= b.d then return a.d < b.d end
    if a.max ~= b.max then return a.max > b.max end
    return a.name < b.name
  end)
  local out = {}
  for i = 1, math.min(self.ZONES_SHOWN, #list) do
    local e = list[i]
    out[i] = e.d > 0 and ("%s (%d-%d)"):format(e.name, e.min, e.max) or e.name
  end
  return out
end

local function price(id)
  local v = id and FF.PriceOf and FF:PriceOf(id) or 0
  return (v and v > 0) and v or nil
end

-- the herbs or ores giving skill-ups: { name, color, req, zones, value }, best first (highest need)
function GG:Targets(prof, skill, level)
  local out = {}
  for _, d in ipairs(self.DATA[prof] or {}) do
    local c = self:Color(d[2], skill)
    if c and c ~= "grey" then
      out[#out + 1] = { name = d[1], color = c, req = d[2], zones = self:NearZones(d[4], level), value = price(d[3]) }
    end
  end
  table.sort(out, function(a, b) return a.req > b.req end)
  while #out > self.TARGETS do table.remove(out) end
  return out
end

-- skinning: beast levels that give skill-ups and can be skinned, the zones for them, the leather
function GG:Skinning(skill, level)
  local lo, hi
  for L = 1, 63 do
    local c = self:Color(self:SkinReq(L), skill)
    if c and c ~= "grey" then lo = lo or L; hi = L end
  end
  if not lo then return nil end
  local zones = {}
  for name, r in pairs(self.ZONE_LEVELS) do
    if r[2] >= lo and r[1] <= hi then zones[#zones + 1] = name end
  end
  table.sort(zones)
  local leather
  for _, l in ipairs(self.LEATHER) do if hi <= l[1] then leather = l; break end end
  return { lo = lo, hi = hi, zones = self:NearZones(zones, math.max(lo, math.min(hi, level))),
           leather = leather and leather[2], value = leather and price(leather[3]) }
end

-- gathering professions you have: { name, rank }
function GG:Mine()
  local out = {}
  local AD = FF.Advisor
  for _, p in ipairs(AD and AD:Professions() or {}) do
    if p.name == "Mining" or p.name == "Herbalism" or p.name == "Skinning" then out[#out + 1] = p end
  end
  return out
end

function GG:Lines(level)
  level = level or tonumber(UnitLevel and UnitLevel("player")) or 1
  local lines = {}
  for _, p in ipairs(self:Mine()) do
    if p.name == "Skinning" then
      local s = self:Skinning(p.rank, level)
      if s then
        lines[#lines + 1] = FF:T("Skinning %d: beasts level %d-%d - %s%s"):format(p.rank, s.lo, s.hi, table.concat(s.zones, ", "),
          s.leather and (" - " .. s.leather .. (s.value and (" " .. FF:Money(s.value)) or "")) or "")
      end
    else
      local t = self:Targets(p.name, p.rank, level)
      if #t == 0 then
        lines[#lines + 1] = FF:T("%s %d: nothing left that gives skill-ups."):format(p.name, p.rank)
      else
        lines[#lines + 1] = ("%s %d:"):format(FF:T(p.name), p.rank)
        for _, e in ipairs(t) do
          lines[#lines + 1] = ("  %s (%s) - %s%s"):format(e.name, FF:T(e.color), table.concat(e.zones, ", "),
            e.value and (" - " .. FF:Money(e.value)) or "")
        end
      end
    end
  end
  return lines
end

-- a note when the best herb or ore for your skill changes (a new one came within reach)
GG.best = {}
function GG:Check()
  if not self:Enabled() then return nil end
  local level = tonumber(UnitLevel and UnitLevel("player")) or 1
  local notes = {}
  for _, p in ipairs(self:Mine()) do
    if p.name ~= "Skinning" then
      local t = self:Targets(p.name, p.rank, level)[1]
      local name = t and t.name
      if self.best[p.name] ~= nil and name and name ~= self.best[p.name] then
        notes[#notes + 1] = FF:T("%s %d: %s now gives skill-ups - %s."):format(p.name, p.rank, name, table.concat(t.zones, ", "))
      end
      self.best[p.name] = name or false
    end
  end
  for _, n in ipairs(notes) do FF:Print(n) end
  return #notes > 0 and table.concat(notes, " ") or nil
end

-- /ff gatherguide
function GG:Command()
  if not self:Enabled() then FF:Print(FF:T("The gathering skill-up guide is off (Settings, Features).")); return end
  local lines = self:Lines()
  if #lines == 0 then FF:Print(FF:T("You have no gathering profession (Herbalism, Mining or Skinning).")); return end
  FF:Print(FF:T("Gathering skill-ups:"))
  for _, l in ipairs(lines) do FF:Print("  " .. l) end
end

pcall(FF.On, FF, "SKILL_LINES_CHANGED", function() pcall(GG.Check, GG) end)
