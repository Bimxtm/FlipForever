-- FlipForever talent reset cost tracker (switch talentResetCost).
-- Remembers each character's talent reset price from the reset dialog and notices when a reset goes
-- through (the unspent talent points jump). From that it estimates the price now: classic trainers ask
-- 1g, then 5g, then 5g more each time up to 50g, and the price drops 5g for each month without a reset,
-- down to 10g. A note in the reset dialog names this price and the next; /ff respec lists every character.
local FF = FlipForever
local RS = {}
FF.Respec = RS

RS.STEP, RS.MAX, RS.FLOOR, RS.MONTH = 50000, 500000, 100000, 30 * 86400

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function RS:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.talentResetCost ~= false end

local function me() return UnitName and plain(UnitName("player")) or nil end

function RS:Record(name)
  name = name or me()
  if not name then return nil end
  local db = FF:DB()
  db.chars = db.chars or {}
  db.chars[name] = db.chars[name] or {}
  return db.chars[name]
end

-- the price after paying `paid`
function RS:After(paid)
  if paid <= 10000 then return self.STEP end           -- after the first 1g reset: 5g
  return math.min(self.MAX, paid + self.STEP)
end

-- the price at `now` from a known price `base` at time `t` (5g less per month, not below 10g)
function RS:Decay(base, t, now)
  local months = math.max(0, math.floor(((now or time()) - (t or 0)) / self.MONTH))
  if base <= self.FLOOR then return base end
  return math.max(self.FLOOR, base - months * self.STEP)
end

-- estimated price for a saved record { price, t } (nil when never seen)
function RS:Now(rec, now)
  if not (rec and rec.price) then return nil end
  return self:Decay(rec.price, rec.t, now)
end

-- the reset dialog opened with its price
function RS:Dialog(cost)
  if not self:Enabled() then return end
  cost = tonumber(plain(cost))
  if not cost or cost <= 0 then return end
  local r = self:Record()
  if not r then return end
  -- the price drops by the month since the last reset: when it is the price we expected, keep that count
  local old, now = r.respec, time()
  local t = now
  if old and self:Now(old, now) == cost then t = now - math.max(0, now - (old.t or now)) % self.MONTH end
  r.respec = { price = cost, t = t, last = old and old.last }
  self.pending = { cost = cost, points = UnitCharacterPoints and tonumber(plain(UnitCharacterPoints("player"))) or 0, at = now }
  FF:Print(FF:T("This talent reset costs %s; the next one will cost %s. The price drops 5g for each month without a reset (/ff respec)."):format(
    FF:Money(cost), FF:Money(self:After(cost))))
end

-- talent points changed: a jump right after the dialog means the reset went through
function RS:PointsChanged()
  local p = self.pending
  if not p or time() - p.at > 300 then self.pending = nil; return end
  local pts = UnitCharacterPoints and tonumber(plain(UnitCharacterPoints("player"))) or 0
  if pts > p.points + 1 then
    self.pending = nil
    local r = self:Record()
    if r then r.respec = { price = self:After(p.cost), t = time(), last = time(), paid = p.cost } end
    return true
  end
end

local function ago(secs)
  local days = math.floor(secs / 86400)
  if days < 1 then return FF:T("today") end
  return FF:T("%d day(s) ago"):format(days)
end

-- /ff respec
function RS:Command()
  if not self:Enabled() then FF:Print(FF:T("The talent reset cost tracker is off (Settings, Features).")); return end
  local db = FF:DB()
  local mine, now = me(), time()
  local list = {}
  for cname, info in pairs(db.chars or {}) do
    local r = type(info) == "table" and info.respec
    if r and r.price then list[#list + 1] = { char = cname, rec = r } end
  end
  table.sort(list, function(a, b)
    if (a.char == mine) ~= (b.char == mine) then return a.char == mine end
    return a.char < b.char
  end)
  if #list == 0 then
    FF:Print(FF:T("No talent reset price known yet - it is saved when a class trainer's reset dialog opens. A first reset costs 1g."))
    return
  end
  for _, e in ipairs(list) do
    local r = e.rec
    local price = self:Now(r, now)
    local nextDrop = ""
    if price > self.FLOOR then
      local left = self.MONTH - ((now - r.t) % self.MONTH)
      nextDrop = FF:T(", %s in %d day(s)"):format(FF:Money(price - self.STEP), math.ceil(left / 86400))
    end
    FF:Print(FF:T("  %s: about %s now%s%s"):format(e.char, FF:Money(price), nextDrop,
      r.last and FF:T(" (last reset %s)"):format(ago(now - r.last)) or ""))
  end
end

pcall(FF.On, FF, "CONFIRM_TALENT_WIPE", function(cost) if FlipForeverDB then pcall(RS.Dialog, RS, cost) end end)
pcall(FF.On, FF, "CHARACTER_POINTS_CHANGED", function() if FlipForeverDB and RS:Enabled() then pcall(RS.PointsChanged, RS) end end)
