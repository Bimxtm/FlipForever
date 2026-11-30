-- FlipForever flight path finder (switch flightFinder).
-- Shows the flight masters you have not discovered yet in zones of your level on the world map
-- (grey taxi pins; click one and the arrow points there). /ff flights points the arrow at the nearest
-- one, and entering a zone with an undiscovered flight master names it once. Which flight paths you
-- know is read each time you open a flight master's map.
local FF = FlipForever
local FP = {}
FF.FlightPaths = FP

-- { name, uiMapID, x, y, faction (A, H or N for both), zone level }
FP.NODES = {
  { "Stormwind", 1453, 0.663, 0.621, "A", 1 }, { "Ironforge", 1455, 0.555, 0.478, "A", 1 },
  { "Rut'theran Village", 1438, 0.584, 0.940, "A", 1 }, { "Thelsamar", 1432, 0.339, 0.509, "A", 10 },
  { "Sentinel Hill", 1436, 0.566, 0.526, "A", 10 }, { "Auberdine", 1439, 0.363, 0.456, "A", 10 },
  { "Lakeshire", 1433, 0.306, 0.594, "A", 15 }, { "Stonetalon Peak", 1442, 0.364, 0.072, "A", 15 },
  { "Darkshire", 1431, 0.775, 0.443, "A", 18 }, { "Astranaar", 1440, 0.344, 0.480, "A", 20 },
  { "Menethil Harbor", 1437, 0.095, 0.597, "A", 20 }, { "Southshore", 1424, 0.493, 0.523, "A", 20 },
  { "Refuge Pointe", 1417, 0.458, 0.461, "A", 30 }, { "Nijel's Point", 1443, 0.647, 0.105, "A", 30 },
  { "Rebel Camp", 1434, 0.382, 0.040, "A", 30 }, { "Booty Bay", 1434, 0.275, 0.778, "A", 30 },
  { "Theramore", 1445, 0.675, 0.513, "A", 35 }, { "Aerie Peak", 1425, 0.111, 0.461, "A", 40 },
  { "Thalanaar", 1444, 0.895, 0.459, "A", 40 }, { "Feathermoon Stronghold", 1444, 0.302, 0.432, "A", 40 },
  { "Thorium Point", 1427, 0.379, 0.308, "A", 43 }, { "Nethergarde Keep", 1419, 0.655, 0.243, "A", 45 },
  { "Talrendis Point", 1447, 0.119, 0.776, "A", 45 }, { "Talonbranch Glade", 1448, 0.625, 0.242, "A", 48 },
  { "Moonglade", 1450, 0.481, 0.673, "A", 48 }, { "Morgan's Vigil", 1428, 0.843, 0.683, "A", 50 },
  { "Chillwind Camp", 1422, 0.429, 0.851, "A", 50 },
  { "Orgrimmar", 1454, 0.451, 0.639, "H", 1 }, { "Thunder Bluff", 1456, 0.470, 0.498, "H", 1 },
  { "Undercity", 1458, 0.633, 0.486, "H", 1 }, { "Crossroads", 1413, 0.515, 0.303, "H", 10 },
  { "The Sepulcher", 1421, 0.456, 0.426, "H", 10 }, { "Camp Taurajo", 1413, 0.444, 0.591, "H", 15 },
  { "Sun Rock Retreat", 1442, 0.451, 0.598, "H", 15 }, { "Splintertree Post", 1440, 0.732, 0.616, "H", 20 },
  { "Zoram'gar Outpost", 1440, 0.122, 0.338, "H", 20 }, { "Tarren Mill", 1424, 0.601, 0.186, "H", 20 },
  { "Freewind Post", 1441, 0.451, 0.491, "H", 25 }, { "Hammerfall", 1417, 0.731, 0.327, "H", 30 },
  { "Shadowprey Village", 1443, 0.216, 0.741, "H", 30 }, { "Grom'gol Base Camp", 1434, 0.325, 0.293, "H", 30 },
  { "Booty Bay", 1434, 0.269, 0.771, "H", 30 }, { "Kargath", 1418, 0.040, 0.448, "H", 35 },
  { "Stonard", 1435, 0.461, 0.548, "H", 35 }, { "Brackenwall Village", 1445, 0.356, 0.319, "H", 35 },
  { "Revantusk Village", 1425, 0.817, 0.818, "H", 40 }, { "Camp Mojache", 1444, 0.754, 0.443, "H", 40 },
  { "Thorium Point", 1427, 0.348, 0.309, "H", 43 }, { "Valormok", 1447, 0.220, 0.496, "H", 45 },
  { "Bloodvenom Post", 1448, 0.344, 0.539, "H", 48 }, { "Moonglade", 1450, 0.321, 0.666, "H", 48 },
  { "Flame Crest", 1428, 0.657, 0.242, "H", 50 },
  { "Ratchet", 1413, 0.631, 0.371, "N", 10 }, { "Gadgetzan", 1446, 0.510, 0.293, "N", 40 },
  { "Marshal's Refuge", 1449, 0.452, 0.058, "N", 48 }, { "Light's Hope Chapel", 1423, 0.816, 0.593, "N", 53 },
  { "Everlook", 1452, 0.623, 0.366, "N", 55 }, { "Cenarion Hold", 1451, 0.506, 0.345, "N", 55 },
}
FP.BELOW, FP.ABOVE = 10, 5 -- zone levels shown around yours

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function FP:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.flightFinder ~= false end

local function known()
  if not FF.Advisor or not FF.Advisor.CharStore then return {} end
  local cs = FF.Advisor:CharStore()
  cs.flights = cs.flights or {}
  return cs.flights
end

-- the part of a taxi node name before the comma ("Thelsamar, Loch Modan" -> "Thelsamar")
local function short(name) return (tostring(name):match("^([^,]+)") or tostring(name)) end

-- at a flight master: remember every flight path this character knows
function FP:ReadTaxi()
  if not NumTaxiNodes or not TaxiNodeName then return 0 end
  local k, n = known(), 0
  for i = 1, tonumber(plain(NumTaxiNodes())) or 0 do
    local name = plain(TaxiNodeName(i))
    local kind = TaxiNodeGetType and plain(TaxiNodeGetType(i))
    if name and kind ~= "NONE" and kind ~= "DISTANT" then
      k[short(name)] = true
      n = n + 1
    end
  end
  return n
end

-- undiscovered flight masters of your faction in zones of your level: { name, m, x, y, level }
function FP:Missing(level, faction)
  level = level or tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  faction = faction or plain(UnitFactionGroup and UnitFactionGroup("player"))
  local f = faction == "Alliance" and "A" or faction == "Horde" and "H" or nil
  local k, out = known(), {}
  if not f then return out end
  for _, n in ipairs(self.NODES) do
    if (n[5] == f or n[5] == "N") and not k[n[1]] and n[6] <= level + self.ABOVE and n[6] >= level - self.BELOW then
      out[#out + 1] = { name = n[1], m = n[2], x = n[3], y = n[4], level = n[6] }
    end
  end
  return out
end

-- map spots for the world map pins (QuestHelper draws them)
function FP:MapSpots()
  if not self:Enabled() then return {} end
  local out = {}
  for _, n in ipairs(self:Missing()) do
    out[#out + 1] = { m = n.m, x = n.x, y = n.y, kind = "flight", label = n.name, quest = { title = FF:T("Flight master not discovered yet") } }
  end
  return out
end

-- the nearest one: on your map first (by distance), otherwise the lowest zone level
function FP:Nearest(mapID, px, py)
  local best, bestD
  for _, n in ipairs(self:Missing()) do
    local d
    if mapID and n.m == mapID and px then d = (n.x - px) ^ 2 + (n.y - py) ^ 2 else d = 10 + n.level end
    if not bestD or d < bestD then best, bestD = n, d end
  end
  return best
end

-- /ff flights
function FP:Command()
  if not self:Enabled() then FF:Print(FF:T("The flight path finder is off (Settings, Features).")); return nil end
  local mapID, px, py
  if FF.Arrow and FF.Arrow.PlayerPos then mapID, px, py = FF.Arrow.PlayerPos() end
  local n = self:Nearest(mapID, px, py)
  if not n then FF:Print(FF:T("No undiscovered flight masters in zones of your level.")); return nil end
  local all = {}
  for _, e in ipairs(self:Missing()) do all[#all + 1] = e.name end
  FF:Print(FF:T("Flight masters not discovered yet: %s"):format(table.concat(all, ", ")))
  if FF.Arrow and FF.Arrow.SetTarget then FF.Arrow:SetTarget(n.m, n.x, n.y, FF:T("Flight master") .. " - " .. n.name) end
  return n
end

-- entering a zone: name its undiscovered flight master once per session
FP.told = {}
function FP:OnZone()
  if not self:Enabled() or not (C_Map and C_Map.GetBestMapForUnit) then return nil end
  local mapID = plain(C_Map.GetBestMapForUnit("player"))
  if not mapID then return nil end
  for _, n in ipairs(self:Missing()) do
    if n.m == mapID and not self.told[n.name] then
      self.told[n.name] = true
      local text = FF:T("Flight master not discovered yet in this zone: %s (/ff flights points the way)"):format(n.name)
      FF:Print(text)
      return text
    end
  end
  return nil
end

local function refresh() if FF.QuestHelper and FF.QuestHelper.RefreshAll then FF.QuestHelper:RefreshAll() end end
pcall(FF.On, FF, "TAXIMAP_OPENED", function() pcall(FP.ReadTaxi, FP); refresh() end)
pcall(FF.On, FF, "ZONE_CHANGED_NEW_AREA", function() pcall(FP.OnZone, FP) end)
pcall(FF.On, FF, "PLAYER_LEVEL_UP", refresh)
