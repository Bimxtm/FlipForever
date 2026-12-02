-- FlipForever dungeon entrance finder (switch entranceFinder).
-- /ff entrance <dungeon> points the arrow at the dungeon's entrance and says how to get there, with a
-- short path for the hard-to-find ones. /ff entrance alone lists the dungeons for your level.
-- Coordinates are on the zone's map (0-100), written from general knowledge of the classic world.
local FF = FlipForever
local EN = {}
FF.Entrance = EN

-- { name, short names, from, to, zone, x, y, path }
EN.LIST = {
  { "Ragefire Chasm", { "rfc" }, 13, 18, "Orgrimmar", 52, 49,
    "In the Cleft of Shadow in Orgrimmar; the meeting stone is in the cleft too." },
  { "The Deadmines", { "deadmines", "vc" }, 15, 22, "Westfall", 42.6, 71.8,
    "In Moonbrook: enter the mine behind the large house on the south side of the village, then follow the tunnel down." },
  { "Wailing Caverns", { "wc" }, 17, 24, "The Barrens", 46, 36,
    "West of the Crossroads, in the oasis below the cliffs: climb the path onto the skull-shaped hill and go down through the cave mouth; the instance is deep inside the cave." },
  { "Shadowfang Keep", { "sfk" }, 20, 26, "Silverpine Forest", 44.8, 67.8,
    "The castle above Pyrewood Village; the road up starts south-west of the village." },
  { "Blackfathom Deeps", { "bfd" }, 22, 28, "Ashenvale", 14.2, 14.0,
    "On the Zoram Strand coast: the entrance is in the flooded ruins, partly under water." },
  { "The Stockade", { "stocks", "stockade" }, 25, 29, "Stormwind City", 40.5, 55.8,
    "By the canal in Stormwind City, at the prison gate with the city guards in front." },
  { "Gnomeregan", { "gnomer" }, 29, 38, "Dun Morogh", 24.5, 39.5,
    "West of Ironforge in Dun Morogh: the entrance is past the gnome camp at the foot of the mountain." },
  { "Razorfen Kraul", { "rfk" }, 29, 38, "The Barrens", 42.3, 89.9,
    "At the far south of the Barrens, among the thorn mounds west of the road to Thousand Needles." },
  { "Scarlet Monastery", { "sm" }, 30, 46, "Tirisfal Glades", 84.5, 30.5,
    "North-east Tirisfal: follow the road past the Scarlet camp to the monastery; four wings share the courtyard." },
  { "Razorfen Downs", { "rfd" }, 37, 46, "The Barrens", 49, 93,
    "At the border of the Barrens and Thousand Needles, east of the road down into the Needles." },
  { "Uldaman", { "uld", "ulda" }, 36, 51, "Badlands", 44.6, 12.1,
    "North Badlands: the entrance is in the cave at the back of the excavation site." },
  { "Zul'Farrak", { "zf" }, 40, 54, "Tanaris", 38.7, 20.0,
    "North-west Tanaris: the troll city behind the gate in the dunes, west of Gadgetzan." },
  { "Maraudon", { "mara" }, 45, 55, "Desolace", 29.1, 62.5,
    "Desolace, south of the centaur villages: go down into the canyon; the purple and orange paths lead to the two outer parts, which join inside." },
  { "Sunken Temple", { "st", "temple", "atal'hakkar" }, 50, 60, "Swamp of Sorrows", 69.6, 53.5,
    "In the lake of the Swamp of Sorrows: swim to the ruins in the middle and take the spiral stairs down to the bottom." },
  { "Blackrock Depths", { "brd" }, 52, 60, "Searing Gorge", 35.4, 84.4,
    "Blackrock Mountain, between Searing Gorge and Burning Steppes: inside the mountain, take the chain down to the lower doors." },
  { "Blackrock Spire", { "brs", "lbrs", "ubrs" }, 55, 60, "Searing Gorge", 35.4, 84.4,
    "Blackrock Mountain: inside the mountain, climb the chains and ramps up to the upper doors." },
  { "Dire Maul", { "dm" }, 55, 60, "Feralas", 59, 44,
    "Central Feralas: the ruined city on the plateau; the entrances to its three wings are around the courtyard." },
  { "Scholomance", { "scholo" }, 58, 60, "Western Plaguelands", 69.4, 73.2,
    "On Caer Darrow, the island in Darrowmere Lake: swim or wade over and go down into the keep's crypt." },
  { "Stratholme", { "strat" }, 58, 60, "Eastern Plaguelands", 31, 15,
    "North-west Eastern Plaguelands, past Terrordale: the main gate leads to the living side; the service entrance to the undead side is on the city's east." },
}

-- zones these entrances use; map names seen while playing come first
EN.MAPS = {
  ["Orgrimmar"] = 1454, ["Westfall"] = 1436, ["The Barrens"] = 1413, ["Silverpine Forest"] = 1421, ["Ashenvale"] = 1440,
  ["Stormwind City"] = 1453, ["Dun Morogh"] = 1426, ["Tirisfal Glades"] = 1420, ["Badlands"] = 1418, ["Tanaris"] = 1446,
  ["Desolace"] = 1443, ["Swamp of Sorrows"] = 1435, ["Searing Gorge"] = 1427, ["Feralas"] = 1444,
  ["Western Plaguelands"] = 1422, ["Eastern Plaguelands"] = 1423,
}

function EN:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.entranceFinder ~= false end

function EN:MapOf(zone)
  for id, name in pairs(FlipForeverDB and FlipForeverDB.mapNames or {}) do
    if name == zone then return id end
  end
  return self.MAPS[zone]
end

-- the dungeon for a typed name: short name, then the start of a word in the full name, then anywhere in it
function EN:Find(text)
  text = (text or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
  if text == "" then return nil end
  for _, d in ipairs(self.LIST) do
    for _, a in ipairs(d[2]) do if a == text then return d end end
  end
  for _, d in ipairs(self.LIST) do
    local n = d[1]:lower()
    if n == text or n:sub(1, #text) == text or n:find(" " .. text, 1, true) then return d end
  end
  for _, d in ipairs(self.LIST) do
    if d[1]:lower():find(text, 1, true) then return d end
  end
  return nil
end

-- dungeons around a level, lowest first
function EN:ForLevel(lvl)
  local out = {}
  for _, d in ipairs(self.LIST) do
    if lvl >= d[3] - 2 and lvl <= d[4] then out[#out + 1] = d end
  end
  return out
end

-- /ff entrance [dungeon]
function EN:Command(rest)
  if not self:Enabled() then FF:Print(FF:T("The dungeon entrance finder is off (Settings, Features).")); return end
  if not rest or rest:match("^%s*$") then
    local lvl = tonumber(UnitLevel and UnitLevel("player")) or 1
    local names = {}
    for _, d in ipairs(self:ForLevel(lvl)) do names[#names + 1] = ("%s (%d-%d)"):format(d[1], d[3], d[4]) end
    if #names == 0 then names[1] = FF:T("none yet - the first ones open from level 13") end
    FF:Print(FF:T("Dungeons for your level: %s. Type /ff entrance <dungeon> for the way there."):format(table.concat(names, ", ")))
    return
  end
  local d = self:Find(rest)
  if not d then FF:Print(FF:T("No dungeon found for '%s'. Try a name like Deadmines, wc or brd."):format(rest)); return end
  FF:Print(FF:T("%s (levels %d-%d): %s, %.0f, %.0f. %s"):format(d[1], d[3], d[4], FF:T(d[5]), d[6], d[7], FF:T(d[8])))
  local m = self:MapOf(d[5])
  if m and FF.Arrow and FF.Arrow.SetTarget then
    FF.Arrow:SetTarget(m, d[6] / 100, d[7] / 100, d[1])
  end
  return d
end
