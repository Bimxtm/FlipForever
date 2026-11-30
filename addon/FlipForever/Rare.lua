-- FlipForever rare enemy alert (switch rareAlert).
-- A sound and a chat note when a rare or rare-elite enemy shows up on your target or on a nameplate,
-- once per enemy and at most every few minutes for the same kind. The note names what it dropped for
-- you before: the average value from the mob value log and the items kept from your own rare kills.
local FF = FlipForever
local RA = {}
FF.RareAlert = RA

RA.AGAIN = 300      -- seconds before the same kind of rare is named again
RA.MAX_ITEMS = 8    -- items remembered per rare

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function RA:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.rareAlert ~= false end

RA.seen = {}   -- GUIDs already named this session
RA.last = {}   -- npc id -> time last named

-- items looted from rares, per realm: npc -> { name =, items = { [id] = count } }
function RA:Log()
  local db = FF:DB()
  db.rareLoot = db.rareLoot or {}
  return db.rareLoot
end

function RA:IsRare(unit)
  if not unit or not UnitExists or not UnitExists(unit) then return false end
  if UnitIsPlayer and plain(UnitIsPlayer(unit)) then return false end
  if UnitIsDead and plain(UnitIsDead(unit)) then return false end
  local c = UnitClassification and plain(UnitClassification(unit))
  return c == "rare" or c == "rareelite", c
end

-- what it dropped for you before, as text ("" when never looted)
function RA:Drops(npc)
  local parts = {}
  local avg, n = FF.MobValue and FF.MobValue:Average(npc)
  if avg then parts[#parts + 1] = FF:T("%s on average over %d kills"):format(FF:Money(avg), n) end
  local e = npc and self:Log()[npc]
  if e and e.items then
    local names = {}
    for id, cnt in pairs(e.items) do
      local name = GetItemInfo and plain(GetItemInfo(id)) or ("item " .. id)
      names[#names + 1] = cnt > 1 and (name .. " x" .. cnt) or name
    end
    table.sort(names)
    if #names > 0 then parts[#parts + 1] = table.concat(names, ", ") end
  end
  return table.concat(parts, "; ")
end

-- name the rare on `unit` if it is new; returns the note (for tests) or nil
function RA:Check(unit)
  if not self:Enabled() then return nil end
  local rare, class = self:IsRare(unit)
  if not rare then return nil end
  local guid = plain(UnitGUID(unit))
  if not guid or self.seen[guid] then return nil end
  self.seen[guid] = true
  local npc = FF.MobValue and FF.MobValue:NpcID(guid)
  local now = time()
  if npc and self.last[npc] and now - self.last[npc] < self.AGAIN then return nil end
  if npc then self.last[npc] = now end
  local name = plain(UnitName(unit)) or "?"
  local level = tonumber(plain(UnitLevel and UnitLevel(unit))) or 0
  local kind = class == "rareelite" and FF:T("rare elite") or FF:T("rare")
  local text = FF:T("Rare enemy nearby: %s (level %s %s)"):format(name, level > 0 and tostring(level) or "??", kind)
  local drops = self:Drops(npc)
  text = text .. (drops ~= "" and (FF:T(". Dropped for you: ") .. drops) or FF:T(". Not looted by you yet."))
  FF:Print(text)
  if PlaySound then pcall(PlaySound, (SOUNDKIT and SOUNDKIT.RAID_WARNING) or 8959) end
  return text
end

-- keep the items of a looted rare (the mob value log keeps the coins and the value)
function RA:OnLootOpened()
  if not self:Enabled() or not UnitExists or not UnitExists("target") then return end
  if not (UnitIsDead and plain(UnitIsDead("target"))) then return end
  local c = UnitClassification and plain(UnitClassification("target"))
  if c ~= "rare" and c ~= "rareelite" then return end
  local npc = FF.MobValue and FF.MobValue:NpcID(UnitGUID("target"))
  if not npc then return end
  local log = self:Log()
  local e = log[npc] or { items = {} }
  e.name = plain(UnitName("target")) or e.name
  for i = 1, (GetNumLootItems and GetNumLootItems() or 0) do
    local link = GetLootSlotLink and GetLootSlotLink(i)
    local id = link and tonumber(link:match("item:(%d+)"))
    if id then
      local n = 0
      for _ in pairs(e.items) do n = n + 1 end
      if e.items[id] or n < self.MAX_ITEMS then
        local _, _, q = GetLootSlotInfo(i)
        e.items[id] = (e.items[id] or 0) + (tonumber(q) or 1)
      end
    end
  end
  log[npc] = e
end

pcall(FF.On, FF, "PLAYER_TARGET_CHANGED", function() pcall(RA.Check, RA, "target") end)
pcall(FF.On, FF, "NAME_PLATE_UNIT_ADDED", function(unit) pcall(RA.Check, RA, unit) end)
pcall(FF.On, FF, "LOOT_OPENED", function() pcall(RA.OnLootOpened, RA) end)
