-- FlipForever durability alert (switch durabilityAlert).
-- When your worst piece of gear drops below 20% durability (and again when something breaks),
-- a warning shows and the waypoint arrow points to the nearest repair merchant you have visited
-- on this map. Repair merchants are remembered when you open their window.
local FF = FlipForever
local D = {}
FF.Durability = D

D.LOW = 20        -- percent
D.MAX_PLACES = 200
D.SLOTS = { 1, 3, 5, 6, 7, 8, 9, 10, 16, 17, 18 }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function D:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.durabilityAlert ~= false end

function D:Places()
  FlipForeverDB.repairers = FlipForeverDB.repairers or {}
  return FlipForeverDB.repairers
end

-- the lowest durability share of what you wear (0-100), or nil when nothing has durability
function D:Lowest()
  if not GetInventoryItemDurability then return nil end
  local low
  for _, slot in ipairs(self.SLOTS) do
    local cur, max = GetInventoryItemDurability(slot)
    cur, max = tonumber(plain(cur)), tonumber(plain(max))
    if cur and max and max > 0 then
      local pct = math.floor(cur / max * 100)
      if not low or pct < low then low = pct end
    end
  end
  return low
end

-- remember the repair merchant you are talking to
function D:Remember()
  if not (CanMerchantRepair and CanMerchantRepair()) then return nil end
  local pos = FF.Arrow and FF.Arrow.PlayerPos
  if not pos then return nil end
  local mapID, x, y = pos()
  if not (mapID and x and y) then return nil end
  local places = self:Places()
  local key = ("%d:%d:%d"):format(mapID, math.floor(x * 100), math.floor(y * 100))
  places[key] = { m = mapID, x = x, y = y, n = plain(UnitName("npc")) or FF:T("Repair merchant"), t = time() }
  -- keep the list small: drop the oldest
  local n, oldestKey, oldest = 0, nil, nil
  for k, p in pairs(places) do
    n = n + 1
    if not oldest or (p.t or 0) < oldest then oldestKey, oldest = k, p.t or 0 end
  end
  if n > self.MAX_PLACES and oldestKey then places[oldestKey] = nil end
  return key
end

-- the nearest remembered repair merchant on your map, or nil
function D:Nearest()
  local pos = FF.Arrow and FF.Arrow.PlayerPos
  local mapID, x, y
  if pos then mapID, x, y = pos() end
  if not (mapID and x and y) then return nil end
  local best, bestD
  for _, p in pairs(self:Places()) do
    if p.m == mapID then
      local d = (p.x - x) ^ 2 + (p.y - y) ^ 2
      if not bestD or d < bestD then best, bestD = p, d end
    end
  end
  return best
end

D.warned, D.broken = false, false

-- check the gear; warns once per drop below the limit and once when something breaks
function D:Check()
  if not self:Enabled() then return nil end
  local low = self:Lowest()
  if not low then return nil end
  if low >= self.LOW then
    self.warned, self.broken = false, false
    return nil
  end
  local isBroken = low <= 0
  if self.warned and (not isBroken or self.broken) then return nil end
  self.warned, self.broken = true, isBroken
  local msg = isBroken and FF:T("Some of your gear is broken (0% durability) - repair now.")
    or FF:T("Your gear is down to %d%% durability - repair soon."):format(low)
  local p = self:Nearest()
  if p and FF.Arrow then
    msg = msg .. " " .. FF:T("Arrow points to %s."):format(p.n)
    local label = FF:T("Repair: %s"):format(p.n)
    if not FF.Arrow.manual or FF.Arrow.manual.repair then
      FF.Arrow.manual = { mapID = p.m, x = p.x, y = p.y, label = label, repair = true }
      if FF.Arrow.Refresh then pcall(FF.Arrow.Refresh, FF.Arrow) end
    end
  else
    msg = msg .. " " .. FF:T("No repair merchant you have visited on this map yet.")
  end
  FF:Print("|cffff5555" .. msg .. "|r")
  if PlaySound and SOUNDKIT and SOUNDKIT.RAID_WARNING then pcall(PlaySound, SOUNDKIT.RAID_WARNING) end
  return msg
end

-- at a repair merchant: remember the place and drop the arrow that pointed here
function D:OnMerchant()
  if not self:Remember() then return end
  local A = FF.Arrow
  if A and A.manual and A.manual.repair then
    A.manual = nil
    if A.Refresh then pcall(A.Refresh, A) end
  end
end

FF:On("MERCHANT_SHOW", function() pcall(D.OnMerchant, D) end)
pcall(FF.On, FF, "UPDATE_INVENTORY_DURABILITY", function() pcall(D.Check, D) end)
FF:On("PLAYER_REGEN_ENABLED", function() if FlipForeverDB then pcall(D.Check, D) end end)
FF:On("PLAYER_LOGIN", function() C_Timer.After(6, function() pcall(D.Check, D) end) end)
