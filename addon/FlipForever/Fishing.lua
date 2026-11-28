-- FlipForever fishing log (switch fishingLog).
-- Every fishing catch is counted per zone (kept per realm, like prices). /ff fish shows what you
-- caught here, what it is worth at your scanned auction prices, your best zones by value per catch
-- and the best place to fish for your fishing skill.
local FF = FlipForever
local F = {}
FF.Fishing = F

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function F:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.fishingLog ~= false end

-- original game zones by the fishing skill they need (about; below it fish get away)
F.ZONES = {
  { 25,  { "Elwynn Forest", "Dun Morogh", "Teldrassil", "Durotar", "Mulgore", "Tirisfal Glades" } },
  { 75,  { "Westfall", "Loch Modan", "Darkshore", "The Barrens", "Silverpine Forest" } },
  { 150, { "Redridge Mountains", "Duskwood", "Wetlands", "Ashenvale", "Stonetalon Mountains", "Hillsbrad Foothills", "Thousand Needles" } },
  { 225, { "Arathi Highlands", "Desolace", "Dustwallow Marsh", "Stranglethorn Vale", "Swamp of Sorrows", "Feralas", "Tanaris", "The Hinterlands" } },
  { 300, { "Azshara", "Un'Goro Crater", "Western Plaguelands", "Felwood", "Winterspring", "Eastern Plaguelands", "Burning Steppes" } },
}
F.MIN_CATCHES = 5 -- a zone needs this many catches before its value counts

function F:Log()
  local db = FF:DB()
  db.fishing = db.fishing or {}
  return db.fishing
end

function F:Zone() return plain(GetRealZoneText and GetRealZoneText()) or plain(GetZoneText and GetZoneText()) or "?" end

-- your fishing skill, or nil
function F:Skill()
  local fishing = FF:T("Fishing")
  if GetNumSkillLines and GetSkillLineInfo then
    for i = 1, GetNumSkillLines() do
      local name, header, _, rank = GetSkillLineInfo(i)
      if not header and (name == "Fishing" or name == fishing) then return tonumber(rank) end
    end
  end
  if GetProfessions and GetProfessionInfo then
    local _, _, _, fish = GetProfessions()
    if fish then local _, _, rank = GetProfessionInfo(fish) return tonumber(rank) end
  end
  return nil
end

-- count one catch (a fishing loot window): items = { [itemID] = quantity }
function F:Record(zone, items)
  local log = self:Log()
  local z = log[zone] or { n = 0, items = {} }
  log[zone] = z
  z.n = z.n + 1
  for id, q in pairs(items) do z.items[id] = (z.items[id] or 0) + q end
  z.t = time()
  return z
end

function F:OnLoot()
  if not self:Enabled() or not (IsFishingLoot and IsFishingLoot()) then return end
  local items, any = {}, false
  for i = 1, (GetNumLootItems and GetNumLootItems() or 0) do
    local link = GetLootSlotLink and GetLootSlotLink(i)
    local id = link and tonumber(link:match("item:(%d+)"))
    if id then
      local _, _, q = GetLootSlotInfo(i)
      items[id] = (items[id] or 0) + (tonumber(q) or 1)
      any = true
    end
  end
  if any then self:Record(self:Zone(), items) end
end

-- value of a zone's catches: total, per catch, items sorted by value { id, qty, value }
function F:Value(z)
  local total, list = 0, {}
  for id, q in pairs(z.items or {}) do
    local v = (FF:PriceOf(id) or 0) * q
    total = total + v
    list[#list + 1] = { id = id, qty = q, value = v }
  end
  table.sort(list, function(a, b) if a.value ~= b.value then return a.value > b.value end return a.id < b.id end)
  return total, z.n > 0 and math.floor(total / z.n) or 0, list
end

-- your zones by value per catch (with enough catches)
function F:BestZones()
  local out = {}
  for zone, z in pairs(self:Log()) do
    if z.n >= self.MIN_CATCHES then
      local _, per = self:Value(z)
      out[#out + 1] = { zone = zone, per = per, n = z.n }
    end
  end
  table.sort(out, function(a, b) if a.per ~= b.per then return a.per > b.per end return a.zone < b.zone end)
  return out
end

local function need(zone)
  for _, tier in ipairs(F.ZONES) do
    for _, name in ipairs(tier[2]) do if name == zone then return tier[1] end end
  end
  return nil
end
F.Need = need

-- the best place to fish for your skill: your best logged zone you can fish in, else the zones of
-- the highest tier you reach. Returns text.
function F:BestSpot(skill)
  if not skill then return FF:T("Learn Fishing to see the best place for your skill.") end
  for _, b in ipairs(self:BestZones()) do
    local req = need(b.zone)
    if not req or req <= skill then
      return FF:T("Best place for your skill (%d): %s, %s per catch in your own fishing."):format(skill, b.zone, FF:Money(b.per))
    end
  end
  local best
  for _, tier in ipairs(self.ZONES) do if tier[1] <= skill then best = tier end end
  if not best then return FF:T("Fish in a starting zone until your skill is 25.") end
  return FF:T("Best places for your skill (%d): %s."):format(skill, table.concat(best[2], ", "))
end

-- /ff fish
function F:Lines()
  local lines = {}
  local zone = self:Zone()
  local z = self:Log()[zone]
  if z and z.n > 0 then
    local total, per, list = self:Value(z)
    local top = {}
    for i = 1, math.min(3, #list) do
      local e = list[i]
      local name = (GetItemInfo and plain(GetItemInfo(e.id))) or ("item " .. e.id)
      top[#top + 1] = ("%s x%d"):format(name, e.qty)
    end
    lines[#lines + 1] = FF:T("%s: %d catch%s worth %s (%s each). Most valuable: %s."):format(zone, z.n, z.n == 1 and "" or "es",
      FF:Money(total), FF:Money(per), #top > 0 and table.concat(top, ", ") or "-")
  else
    lines[#lines + 1] = FF:T("No fish caught in %s yet."):format(zone)
  end
  local best = self:BestZones()
  if #best > 0 then
    local parts = {}
    for i = 1, math.min(3, #best) do parts[#parts + 1] = ("%s %s"):format(best[i].zone, FF:Money(best[i].per)) end
    lines[#lines + 1] = FF:T("Your best zones per catch: %s."):format(table.concat(parts, ", "))
  end
  lines[#lines + 1] = self:BestSpot(self:Skill())
  return lines
end

function F:Command()
  if not self:Enabled() then FF:Print(FF:T("The fishing log is off (Settings, Features).")) return end
  for _, l in ipairs(self:Lines()) do FF:Print(l) end
end

pcall(FF.On, FF, "LOOT_OPENED", function() pcall(F.OnLoot, F) end)
