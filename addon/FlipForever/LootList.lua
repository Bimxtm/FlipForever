-- FlipForever dungeon loot list (switch dungeonLoot).
-- Inside a dungeon (once per visit) or with /ff loot <dungeon>, names the notable drops of that dungeon
-- that fit your class's armor and level, upgrades for your build first (the gear finder's check), with
-- their auction value (or vendor price). Drops come from the Advisor's dungeon list.
local FF = FlipForever
local LL = {}
FF.LootList = LL

LL.MAX = 8

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function LL:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.dungeonLoot ~= false end

local function norm(s) return (tostring(s or ""):lower():gsub("^the ", ""):gsub("[^%a%d]", "")) end

-- the dungeon entry whose name contains `text` (ignoring case, spaces and a leading "The"), or nil
function LL:Find(text)
  local want = norm(text)
  if want == "" or not FF.DungeonData then return nil end
  for _, d in ipairs(FF.DungeonData.LIST) do
    if norm(d[1]) == want then return d end
  end
  for _, d in ipairs(FF.DungeonData.LIST) do
    if norm(d[1]):find(want, 1, true) then return d end
  end
  return nil
end

-- item id of a drop name: the names seen in scans, else the item cache
function LL:ItemID(name)
  local id = FF.IdFromName and FF:IdFromName(name)
  if id then return id end
  if GetItemInfo then
    local _, link = GetItemInfo(name)
    link = plain(link)
    return type(link) == "string" and tonumber(link:match("item:(%d+)")) or nil
  end
  return nil
end

-- the drops of entry `d` for the playing character:
-- { name, slot, level, id, value, upgrade (text or nil) }, upgrades first, then by value
function LL:Drops(d)
  local DD = FF.DungeonData
  local level = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local class
  if UnitClass then
    local _, c = UnitClass("player")
    class = c
  end
  local armor = DD:Armor(plain(class), level)
  local out = {}
  for _, drop in ipairs(d[8] or {}) do
    if DD:Fits(drop, armor) and drop[3] <= level + 5 then
      local id = self:ItemID(drop[4])
      local value, up = 0, nil
      if id then
        value = (FF.PriceOf and FF:PriceOf(id)) or 0
        if value <= 0 and FF.VendorPrice then value = FF:VendorPrice(id) or 0 end
        local u = FF.Tooltip and FF.Tooltip.Upgrade and FF.Tooltip:Upgrade(id)
        up = u and u[2] or nil
      end
      out[#out + 1] = { name = drop[4], slot = drop[1], level = drop[3], id = id, value = value, upgrade = up }
    end
  end
  table.sort(out, function(a, b)
    if (a.upgrade ~= nil) ~= (b.upgrade ~= nil) then return a.upgrade ~= nil end
    if a.value ~= b.value then return a.value > b.value end
    return a.name < b.name
  end)
  return out
end

function LL:Show(d)
  local list = self:Drops(d)
  if #list == 0 then
    FF:Print(FF:T("%s: no listed drops fit your class and level."):format(d[1]))
    return list
  end
  FF:Print(FF:T("%s - drops for you:"):format(d[1]))
  for i, e in ipairs(list) do
    if i > self.MAX then break end
    local value = e.value > 0 and FF:Money(e.value) or FF:T("value unknown")
    local up = e.upgrade and (" |cff33ff99" .. FF:T("upgrade") .. " " .. e.upgrade .. "|r") or ""
    FF:Print(("  %s (%s, level %d) - %s%s"):format(e.name, FF:T(e.slot), e.level, value, up))
  end
  return list
end

-- /ff loot [dungeon]
function LL:Command(rest)
  if not self:Enabled() then FF:Print(FF:T("The dungeon loot list is off (Settings, Features).")); return end
  local d = self:Find(rest)
  if not d and (rest or "") == "" then d = self:Current() end
  if d then self:Show(d); return end
  local level = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local names = {}
  for _, e in ipairs(FF.DungeonData and FF.DungeonData.LIST or {}) do
    if #(e[8] or {}) > 0 and level >= e[2] - 3 and level <= e[3] + 3 then names[#names + 1] = e[1] end
  end
  FF:Print(FF:T("Usage: /ff loot <dungeon>. Around your level: %s"):format(#names > 0 and table.concat(names, ", ") or FF:T("none listed")))
end

-- the dungeon you are in, or nil
function LL:Current()
  if not IsInInstance then return nil end
  local inside, kind = IsInInstance()
  if not plain(inside) or plain(kind) ~= "party" then return nil end
  local name = GetInstanceInfo and plain(GetInstanceInfo()) or (GetRealZoneText and plain(GetRealZoneText()))
  return name and self:Find(name) or nil
end

LL.shown = {}
function LL:OnEnter()
  if not self:Enabled() then return nil end
  local d = self:Current()
  if not d or self.shown[d[1]] then return nil end
  self.shown[d[1]] = true
  return self:Show(d)
end

pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function() pcall(LL.OnEnter, LL) end)
