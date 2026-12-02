-- FlipForever dungeon run profit tracker (switch dungeonRuns).
-- Each dungeon run: how long it took, the gold you looted and the value of the items you looted (scanned
-- auction price, else vendor price), so you see which dungeon pays best per hour. A run ends when you
-- leave the dungeon and do not come back within 15 minutes (a corpse run or a vendor trip continues it).
-- A note at the end of each run; /ff runs lists the dungeons by gold per hour; the app shows them too.
local FF = FlipForever
local DR = {}
FF.DungeonRuns = DR

DR.RESUME = 900
DR.KEEP = 100

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function DR:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.dungeonRuns ~= false end

function DR:Runs()
  local db = FF:DB()
  db.runs = db.runs or {}
  return db.runs
end

local function value(id)
  local v = FF.PriceOf and FF:PriceOf(id)
  if (not v or v <= 0) and FF.VendorPrice then v = FF:VendorPrice(id) end
  return v or 0
end

-- the dungeon you are in, or nil
function DR:Where()
  if not GetInstanceInfo then return nil end
  local name, kind = GetInstanceInfo()
  name, kind = plain(name), plain(kind)
  if kind == "party" and name then return name end
  return nil
end

-- finish the open run (saved when it lasted at least a minute); returns the saved run
function DR:Finish()
  local cur = self.cur
  if not cur then return nil end
  self.cur = nil
  local secs = (cur.left or time()) - cur.start
  if secs < 60 then return nil end
  local run = { d = cur.d, c = cur.c, t = cur.start, secs = secs, gold = cur.gold, loot = cur.loot, items = cur.items }
  local runs = self:Runs()
  runs[#runs + 1] = run
  while #runs > self.KEEP do table.remove(runs, 1) end
  local total = run.gold + run.loot
  FF:Print(FF:T("%s run: %d min, %s looted and items worth %s - %s per hour (/ff runs)."):format(
    run.d, math.floor(secs / 60), FF:Money(run.gold), FF:Money(run.loot), FF:Money(math.floor(total * 3600 / secs))))
  return run
end

-- called on every zone change
function DR:Update(now)
  if not self:Enabled() then return end
  now = now or time()
  local here = self:Where()
  local cur = self.cur
  if cur and ((cur.left and now - cur.left > self.RESUME) or (here and here ~= cur.d)) then
    cur.left = cur.left or now
    self:Finish()
    cur = nil
  end
  if here then
    if cur and cur.d == here then
      cur.left = nil   -- back in after a corpse run or a vendor trip
    elseif not cur then
      self.cur = { d = here, c = UnitName and plain(UnitName("player")) or "?", start = now, gold = 0, loot = 0, items = 0 }
    end
  elseif cur and not cur.left then
    cur.left = now
  end
end

-- loot window: remember the slots, count each one you take
function DR:LootOpened()
  local cur = self.cur
  if not cur or cur.left then return end
  self.slots = {}
  self.money = GetMoney and tonumber(plain(GetMoney())) or nil
  for i = 1, (GetNumLootItems and tonumber(plain(GetNumLootItems())) or 0) do
    local link = GetLootSlotLink and plain(GetLootSlotLink(i))
    local id = link and tonumber(link:match("item:(%d+)"))
    if id then
      local _, _, qty = GetLootSlotInfo(i)
      self.slots[i] = { id = id, qty = tonumber(plain(qty)) or 1 }
    end
  end
end

function DR:SlotCleared(slot)
  local cur, s = self.cur, self.slots and self.slots[slot]
  if not (cur and s) then return end
  self.slots[slot] = nil
  cur.loot = cur.loot + value(s.id) * s.qty
  cur.items = cur.items + s.qty
end

function DR:LootClosed()
  local cur = self.cur
  local now = GetMoney and tonumber(plain(GetMoney())) or nil
  if cur and self.money and now and now > self.money then cur.gold = cur.gold + (now - self.money) end
  self.money, self.slots = nil, nil
end

-- per dungeon on this realm: { { d, runs, secs (average), total (average gold + loot), perHour } }, best per hour first
function DR:Summary()
  local by, out = {}, {}
  for _, r in ipairs(self:Runs()) do
    local e = by[r.d]
    if not e then e = { d = r.d, runs = 0, secs = 0, total = 0 }; by[r.d] = e; out[#out + 1] = e end
    e.runs, e.secs, e.total = e.runs + 1, e.secs + r.secs, e.total + r.gold + r.loot
  end
  for _, e in ipairs(out) do
    e.perHour = e.secs > 0 and math.floor(e.total * 3600 / e.secs) or 0
    e.secs, e.total = math.floor(e.secs / e.runs), math.floor(e.total / e.runs)
  end
  table.sort(out, function(a, b)
    if a.perHour ~= b.perHour then return a.perHour > b.perHour end
    return a.d < b.d
  end)
  return out
end

-- /ff runs
function DR:Command()
  if not self:Enabled() then FF:Print(FF:T("The dungeon run tracker is off (Settings, Features).")); return end
  local list = self:Summary()
  if #list == 0 then FF:Print(FF:T("No dungeon runs recorded yet on this realm.")); return end
  for _, e in ipairs(list) do
    FF:Print(FF:T("%s: %d run(s), %d min on average, %s per run - %s per hour."):format(
      e.d, e.runs, math.floor(e.secs / 60), FF:Money(e.total), FF:Money(e.perHour)))
  end
end

local function safe(fn, ...) if FlipForeverDB and DR:Enabled() then pcall(fn, DR, ...) end end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function() safe(DR.Update) end)
pcall(FF.On, FF, "ZONE_CHANGED_NEW_AREA", function() safe(DR.Update) end)
pcall(FF.On, FF, "LOOT_OPENED", function() safe(DR.LootOpened) end)
pcall(FF.On, FF, "LOOT_SLOT_CLEARED", function(slot) safe(DR.SlotCleared, slot) end)
pcall(FF.On, FF, "LOOT_CLOSED", function() safe(DR.LootClosed) end)
