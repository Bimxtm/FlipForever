-- FlipForever income and spending breakdown (switch moneyBreakdown).
-- Every change in your gold is put under what was open when it happened: the auction house, the
-- mailbox (auction sales and payments arrive by mail), a vendor, a repair, a trainer, a flight master,
-- a quest reward or loot; the rest is "other". Totals per character for this week (from Monday) and
-- last week. /ff money lists them; the app shows them on its Dashboard.
local FF = FlipForever
local ML = {}
FF.MoneyLog = ML

ML.CATS = { "auction", "mail", "vendor", "repair", "training", "flight", "quest", "loot", "other" }
ML.LABEL = { auction = "Auction house", mail = "Mail", vendor = "Vendors", repair = "Repairs", training = "Training",
             flight = "Flights", quest = "Quests", loot = "Loot", other = "Other" }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function ML:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.moneyBreakdown ~= false end

local date = date or (os and os.date)

-- the Monday that starts the week of time t (or `weeksAgo` weeks earlier), as "YYYY-MM-DD"
function ML:WeekKey(t, weeksAgo)
  t = t or time()
  local wday = tonumber(date("%w", t)) or 0   -- 0 = Sunday
  local back = (wday + 6) % 7 + 7 * (weeksAgo or 0)
  -- count back from noon: a clock change makes a day 23 or 25 hours long
  local noon = t + (12 - (tonumber(date("%H", t)) or 12)) * 3600
  return date("%Y-%m-%d", noon - back * 86400)
end

-- this character's record, rolled over to the current week
function ML:Rec(now)
  local me = UnitName and plain(UnitName("player"))
  if not me then return nil end
  local db = FF:DB()
  db.chars = db.chars or {}
  db.chars[me] = db.chars[me] or {}
  local c = db.chars[me]
  local week = self:WeekKey(now)
  local m = c.money
  if not m then
    m = { week = week, cur = {} }
    c.money = m
  elseif m.week ~= week then
    -- a character not played last week has no last week
    local prev = m.week == self:WeekKey(now, 1)
    m.last, m.lastWeek = prev and m.cur or nil, prev and m.week or nil
    m.week, m.cur = week, {}
  end
  return m
end

-- what is open now decides the category; a repair marks the next loss (junk sold in the same
-- visit can pay out after the repair started)
function ML:Context(now, delta)
  now = now or time()
  if delta < 0 and self.repairAt and now - self.repairAt <= 2 then return "repair" end
  return self.ctx or "other"
end

function ML:Set(ctx) self.ctx, self.opened = ctx, (self.opened or 0) + 1 end
function ML:Clear(ctx) if self.ctx == ctx then self.ctx = nil end end

-- gold changed by delta copper
function ML:Add(delta, cat, now)
  if not self:Enabled() or not delta or delta == 0 then return end
  cat = cat or self:Context(now, delta)
  local m = self:Rec(now)
  if not m then return end
  local e = m.cur[cat] or { i = 0, o = 0 }
  m.cur[cat] = e
  if delta > 0 then e.i = e.i + delta else e.o = e.o - delta end
  if cat == "repair" then self.repairAt = nil end
end

function ML:MoneyChanged()
  local now = GetMoney and tonumber(plain(GetMoney())) or nil
  if not now then return end
  if self.last then self:Add(now - self.last) end
  self.last = now
end

-- { in, out, rows = { { cat, label, i, o } } } for a week table, biggest first
function ML:Sum(tbl)
  local rows, tin, tout = {}, 0, 0
  for _, cat in ipairs(self.CATS) do
    local e = tbl and tbl[cat]
    if e and ((e.i or 0) > 0 or (e.o or 0) > 0) then
      rows[#rows + 1] = { cat = cat, label = self.LABEL[cat], i = e.i or 0, o = e.o or 0 }
      tin, tout = tin + (e.i or 0), tout + (e.o or 0)
    end
  end
  table.sort(rows, function(a, b) return (a.i + a.o) > (b.i + b.o) end)
  return { tin = tin, tout = tout, rows = rows }
end

-- /ff money [last]
function ML:Command(rest)
  if not self:Enabled() then FF:Print(FF:T("The income and spending breakdown is off (Settings, Features).")); return end
  self:MoneyChanged()
  local m = self:Rec()
  if not m then return end
  local lastWeek = rest and rest:lower():find("last")
  local tbl = m.cur
  if lastWeek then tbl = m.last end
  local s = self:Sum(tbl)
  local when = lastWeek and FF:T("last week") or FF:T("this week")
  if #s.rows == 0 then FF:Print(FF:T("No gold in or out recorded %s yet."):format(when)); return end
  local net = s.tin - s.tout
  FF:Print(FF:T("Gold %s: %s in, %s out, %s%s."):format(when, FF:Money(s.tin), FF:Money(s.tout),
    net >= 0 and "+" or "-", FF:Money(math.abs(net))))
  for _, r in ipairs(s.rows) do
    local parts = {}
    if r.i > 0 then parts[#parts + 1] = FF:T("%s in"):format(FF:Money(r.i)) end
    if r.o > 0 then parts[#parts + 1] = FF:T("%s out"):format(FF:Money(r.o)) end
    FF:Print(FF:T("  %s: %s"):format(FF:T(r.label), table.concat(parts, ", ")))
  end
  if not lastWeek and m.last then FF:Print(FF:T("/ff money last shows last week.")) end
end

local function on(ev, fn) pcall(FF.On, FF, ev, fn) end
on("PLAYER_ENTERING_WORLD", function() ML.last = GetMoney and tonumber(plain(GetMoney())) or nil end)
on("PLAYER_MONEY", function() if FlipForeverDB then pcall(ML.MoneyChanged, ML) end end)
local PAIRS = {
  { "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED", "auction" },
  { "MAIL_SHOW", "MAIL_CLOSED", "mail" },
  { "MERCHANT_SHOW", "MERCHANT_CLOSED", "vendor" },
  { "TRAINER_SHOW", "TRAINER_CLOSED", "training" },
  { "TAXIMAP_OPENED", "TAXIMAP_CLOSED", "flight" },
  { "QUEST_COMPLETE", "QUEST_FINISHED", "quest" },
  { "LOOT_OPENED", "LOOT_CLOSED", "loot" },
}
for _, p in ipairs(PAIRS) do
  local ctx = p[3]
  on(p[1], function() ML:Set(ctx) end)
  -- the money event can come right after the window closes: clear a moment later, unless one opened again
  on(p[2], function()
    local n = ML.opened
    local function clear() if ML.opened == n then ML:Clear(ctx) end end
    if C_Timer and C_Timer.After then C_Timer.After(1, clear) else clear() end
  end)
end
if hooksecurefunc then
  pcall(hooksecurefunc, "RepairAllItems", function(guildBank) if not guildBank then ML.repairAt = time() end end)
end
