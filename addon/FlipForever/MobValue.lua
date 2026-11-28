-- FlipForever mob value (switch mobValue).
-- Each enemy you loot is counted: the coins and the items it dropped (at your scanned auction price,
-- or the vendor price when there is none). The enemy tooltip then shows its average value for you,
-- to find good farming targets. Kept per realm, like prices.
local FF = FlipForever
local M = {}
FF.MobValue = M

M.MIN_KILLS = 3
M.MAX_MOBS = 1500

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function M:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.mobValue ~= false end

function M:Log()
  local db = FF:DB()
  db.mobs = db.mobs or {}
  return db.mobs
end

-- the creature id inside a unit GUID ("Creature-0-1-2-3-<id>-<spawn>"), or nil
function M:NpcID(guid)
  guid = plain(guid)
  if type(guid) ~= "string" then return nil end
  local id = guid:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)")
  return tonumber(id)
end

function M:ItemValue(id)
  local p = FF:PriceOf(id)
  if p and p > 0 then return p end
  if GetItemInfo then
    local v = select(11, GetItemInfo(id))
    return tonumber(plain(v)) or 0
  end
  return 0
end

-- add one looted corpse: value in copper
function M:Add(npc, name, value)
  local log = self:Log()
  local e = log[npc]
  if not e then
    local n = 0
    for _ in pairs(log) do n = n + 1 end
    if n >= self.MAX_MOBS then return nil end
    e = { n = 0, v = 0 }
    log[npc] = e
  end
  e.n, e.v, e.name, e.t = e.n + 1, e.v + (value or 0), name or e.name, time()
  return e
end

-- average copper per kill and the kill count, or nil below the minimum
function M:Average(npc)
  local e = npc and self:Log()[npc]
  if not e or e.n < self.MIN_KILLS then return nil, e and e.n or 0 end
  return math.floor(e.v / e.n), e.n
end

-- Looting ---------------------------------------------------------------------------------------
M.seen = {}    -- corpses already counted this session (GUID -> true)
M.open = nil   -- { npc =, money = } while a loot window of an enemy is open

function M:OnLootOpened()
  self.open = nil
  if not self:Enabled() or (IsFishingLoot and IsFishingLoot()) then return end
  local guid
  if GetLootSourceInfo and (GetNumLootItems and GetNumLootItems() or 0) > 0 then
    local ok, g = pcall(GetLootSourceInfo, 1)
    if ok then guid = plain(g) end
  end
  if not guid and UnitExists("target") and UnitIsDead and plain(UnitIsDead("target")) then guid = plain(UnitGUID("target")) end
  local npc = self:NpcID(guid)
  if not npc or self.seen[guid] then return end
  self.seen[guid] = true
  local value = 0
  for i = 1, (GetNumLootItems and GetNumLootItems() or 0) do
    local link = GetLootSlotLink and GetLootSlotLink(i)
    local id = link and tonumber(link:match("item:(%d+)"))
    if id then
      local _, _, q = GetLootSlotInfo(i)
      value = value + self:ItemValue(id) * (tonumber(q) or 1)
    end
  end
  local name = UnitExists("target") and plain(UnitName("target")) or nil
  self:Add(npc, name, value)
  self.open = { npc = npc, money = GetMoney and GetMoney() or 0 }
end

-- the coins arrive while the window is open: add what your gold went up by
function M:OnLootClosed()
  local o = self.open
  self.open = nil
  if not o or not GetMoney then return end
  local gained = (GetMoney() or 0) - o.money
  local e = self:Log()[o.npc]
  if e and gained > 0 then e.v = e.v + gained end
end

-- Tooltip ---------------------------------------------------------------------------------------
function M:Line(unit)
  if not self:Enabled() or not unit or not UnitExists(unit) then return nil end
  if UnitIsPlayer and plain(UnitIsPlayer(unit)) then return nil end
  local avg, n = self:Average(self:NpcID(UnitGUID(unit)))
  if not avg then return nil end
  return FF:T("Drops for you: %s on average (%d kills)"):format(FF:Money(avg), n)
end

local function addTo(tooltip)
  local _, unit = tooltip:GetUnit()
  local line = M:Line(unit)
  if line then tooltip:AddLine(line, 0.9, 0.8, 0.3) tooltip:Show() end
end

if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType and Enum.TooltipDataType.Unit then
  TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Unit, function(tooltip)
    if tooltip == GameTooltip then pcall(addTo, tooltip) end
  end)
elseif GameTooltip and GameTooltip.HookScript then
  pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetUnit", function(tooltip) pcall(addTo, tooltip) end)
end

pcall(FF.On, FF, "LOOT_OPENED", function() pcall(M.OnLootOpened, M) end)
pcall(FF.On, FF, "LOOT_CLOSED", function() pcall(M.OnLootClosed, M) end)
