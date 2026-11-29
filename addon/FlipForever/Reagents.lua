-- FlipForever reagent and ammo alert (switch reagentAlert).
-- Warns when your arrows or bullets, soul shards or class reagents run low, and reminds you when
-- the merchant you are talking to sells them. A reagent only counts once you have carried it,
-- so low-level characters are not nagged about spells they do not know yet.
local FF = FlipForever
local A = {}
FF.Reagents = A

A.AMMO_LOW = 200
A.LOW = 5
-- class -> { { itemID, low } }
A.CLASS = {
  MAGE = { { 17031, 3 }, { 17032, 2 }, { 17020, 5 }, { 17056, 5 } },  -- Rune of Teleportation, Rune of Portals, Arcane Powder, Light Feather
  PRIEST = { { 17028, 5 }, { 17029, 5 }, { 17056, 5 } },             -- Holy Candle, Sacred Candle, Light Feather
  PALADIN = { { 21177, 5 }, { 17033, 2 } },                          -- Symbol of Kings, Symbol of Divinity
  SHAMAN = { { 17030, 2 } },                                         -- Ankh
  WARLOCK = { { 6265, 3 } },                                         -- Soul Shard
  ROGUE = { { 5140, 3 } },                                           -- Flash Powder
  DRUID = { { 17021, 3 }, { 17026, 3 }, { 17034, 3 }, { 17035, 3 }, { 17036, 3 }, { 17037, 3 }, { 17038, 3 } }, -- berries, thornroot, seeds
}
-- arrows and bullets sold by vendors
A.AMMO = { [2512] = true, [2515] = true, [3030] = true, [11285] = true, [2516] = true, [2519] = true, [3033] = true, [11284] = true }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function A:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.reagentAlert ~= false end

function A:Seen()
  local db = FF:DB()
  db.reagentsSeen = db.reagentsSeen or {}
  return db.reagentsSeen
end

function A:Class()
  if not UnitClass then return nil end
  local _, class = UnitClass("player")
  return plain(class)
end

-- your ammo: itemID, count (nil when no ammo is worn)
function A:Ammo()
  if not GetInventoryItemID then return nil end
  local id = tonumber(plain(GetInventoryItemID("player", 0)))
  if not id then return nil end
  local n = tonumber(plain(GetInventoryItemCount and GetInventoryItemCount("player", 0))) or 0
  return id, n
end

-- what is low now: { { id = itemID, count = n, ammo = true|nil } }
function A:Low()
  local low = {}
  local id, n = self:Ammo()
  if id and n < self.AMMO_LOW then low[#low + 1] = { id = id, count = n, ammo = true } end
  local list = self.CLASS[self:Class() or ""]
  if list and GetItemCount then
    local seen = self:Seen()
    for _, r in ipairs(list) do
      local count = tonumber(plain(GetItemCount(r[1]))) or 0
      if count >= r[2] then seen[r[1]] = true end
      if seen[r[1]] and count < r[2] then low[#low + 1] = { id = r[1], count = count } end
    end
  end
  return low
end

local function name(id)
  local n = GetItemInfo and plain(GetItemInfo(id))
  return n or ("item " .. id)
end

A.warned = {} -- itemID -> true while it stays low
function A:Check()
  if not self:Enabled() then return nil end
  local low, lines, now = self:Low(), {}, {}
  for _, r in ipairs(low) do
    now[r.id] = true
    if not self.warned[r.id] then
      self.warned[r.id] = true
      lines[#lines + 1] = FF:T("Running low: %s (%d left)"):format(name(r.id), r.count)
    end
  end
  for id in pairs(self.warned) do if not now[id] then self.warned[id] = nil end end
  if #lines > 0 then
    local text = table.concat(lines, ", ")
    FF:Print(text)
    if UIErrorsFrame and UIErrorsFrame.AddMessage then UIErrorsFrame:AddMessage(text, 1, 0.8, 0.2) end
    return text
  end
  return nil
end

-- at a merchant: which of your low items does this merchant sell?
function A:AtMerchant()
  if not self:Enabled() or not GetMerchantNumItems or not GetMerchantItemLink then return nil end
  local low = self:Low()
  if #low == 0 then return nil end
  local want, ammoLow = {}, false
  for _, r in ipairs(low) do
    want[r.id] = r
    if r.ammo then ammoLow = true end
  end
  local found = {}
  for i = 1, (GetMerchantNumItems() or 0) do
    local link = GetMerchantItemLink(i)
    local id = type(link) == "string" and tonumber(link:match("item:(%d+)"))
    if id and (want[id] or (ammoLow and A.AMMO[id])) then found[#found + 1] = link end
  end
  if #found == 0 then return nil end
  local text = FF:T("This merchant sells what you are low on: %s"):format(table.concat(found, ", "))
  FF:Print(text)
  return text
end

local pending = false
local function later()
  if pending then return end
  pending = true
  local run = function() pending = false pcall(A.Check, A) end
  if C_Timer and C_Timer.After then C_Timer.After(2, run) else run() end
end
pcall(FF.On, FF, "BAG_UPDATE", later)
pcall(FF.On, FF, "UNIT_INVENTORY_CHANGED", later)
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", later)
pcall(FF.On, FF, "MERCHANT_SHOW", function() pcall(A.AtMerchant, A) end)
