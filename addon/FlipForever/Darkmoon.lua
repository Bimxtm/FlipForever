-- FlipForever Darkmoon Faire helper (switch darkmoonHelper).
-- Whether the Faire is up and where (or when it comes next), the turn-in items you carry and the tickets
-- they give, and the cheapest auction buys per ticket from your latest scan. /ff faire lists it all; a
-- short note once a day while the Faire is up and you carry turn-ins.
-- The schedule is an estimate: the Faire opens on the first Sunday of a month for a week, alternating
-- between Elwynn Forest and Mulgore.
local FF = FlipForever
local DM = {}
FF.Darkmoon = DM

DM.TICKET = 19182   -- Darkmoon Faire Prize Ticket
DM.WEEK = 7 * 86400
DM.PLACES = { "Elwynn Forest, south of Goldshire", "Mulgore, near Thunder Bluff" }   -- odd months, even months
-- item id -> { name, items per turn-in, tickets, kind }
DM.TURNINS = {
  [5134] = { "Small Furry Paw", 5, 1, "drop" },
  [11407] = { "Torn Bear Pelt", 5, 1, "drop" },
  [4582] = { "Soft Bushy Tail", 5, 1, "drop" },
  [5117] = { "Vibrant Plume", 5, 1, "drop" },
  [11404] = { "Evil Bat Eye", 10, 1, "drop" },
  [19933] = { "Glowing Scorpid Blood", 10, 1, "drop" },
  [4363] = { "Copper Modulator", 5, 1, "Engineering" },
  [4375] = { "Whirring Bronze Gizmo", 7, 3, "Engineering" },
  [9313] = { "Green Firework", 36, 5, "Engineering" },
  [11590] = { "Mechanical Repair Kit", 6, 10, "Engineering" },
  [15994] = { "Thorium Widget", 6, 15, "Engineering" },
  [4239] = { "Embossed Leather Gloves", 3, 1, "Leatherworking" },
  [2316] = { "Dark Leather Cloak", 3, 3, "Leatherworking" },
  [3719] = { "Hillman's Cloak", 3, 5, "Leatherworking" },
  [5739] = { "Barbaric Harness", 3, 10, "Leatherworking" },
  [15564] = { "Rugged Armor Kit", 8, 15, "Leatherworking" },
  [3240] = { "Coarse Weightstone", 10, 1, "Blacksmithing" },
  [3486] = { "Heavy Grinding Stone", 7, 3, "Blacksmithing" },
  [3835] = { "Green Iron Bracers", 3, 5, "Blacksmithing" },
  [7945] = { "Big Black Mace", 1, 10, "Blacksmithing" },
  [12644] = { "Dense Grinding Stone", 8, 15, "Blacksmithing" },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function DM:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.darkmoonHelper ~= false end

-- the Faire of a month: start (unix time), finish, place
function DM:Month(year, month)
  local first = time({ year = year, month = month, day = 1, hour = 0 })
  local wday = date("*t", first).wday   -- 1 = Sunday
  local start = time({ year = year, month = month, day = 1 + (8 - wday) % 7, hour = 0 })
  return start, start + self.WEEK, self.PLACES[month % 2 == 1 and 1 or 2]
end

-- { up, start, finish, place } for now (this month's Faire if it is up or still to come, else next month's)
function DM:Schedule(now)
  now = now or time()
  local t = date("*t", now)
  local start, finish, place = self:Month(t.year, t.month)
  if now >= finish then
    local y, m = t.year, t.month + 1
    if m > 12 then y, m = y + 1, 1 end
    start, finish, place = self:Month(y, m)
  end
  return { up = now >= start and now < finish, start = start, finish = finish, place = place }
end

local function count(id)
  return GetItemCount and tonumber(plain(GetItemCount(id, true))) or 0
end

-- the turn-ins you can make now: { { name, count, turns, tickets } }, most tickets first
function DM:Carried()
  local out = {}
  for id, d in pairs(self.TURNINS) do
    local n = count(id)
    local turns = math.floor(n / d[2])
    if turns > 0 then out[#out + 1] = { id = id, name = d[1], count = n, turns = turns, tickets = turns * d[3] } end
  end
  table.sort(out, function(a, b)
    if a.tickets ~= b.tickets then return a.tickets > b.tickets end
    return a.name < b.name
  end)
  return out
end

-- cheapest tickets from auction buys in your latest scan: { { name, per (copper per ticket), kind } }, up to n
function DM:Cheapest(n)
  local out = {}
  if not FF.PriceOf then return out end
  for id, d in pairs(self.TURNINS) do
    local p = FF:PriceOf(id)
    if p and p > 0 then out[#out + 1] = { id = id, name = d[1], per = math.floor(p * d[2] / d[3]), need = d[2], tickets = d[3], kind = d[4] } end
  end
  table.sort(out, function(a, b)
    if a.per ~= b.per then return a.per < b.per end
    return a.name < b.name
  end)
  for i = #out, (n or 3) + 1, -1 do out[i] = nil end
  return out
end

function DM:WhenLine(s)
  local fmt = "%d %b"
  if s.up then
    return FF:T("The Darkmoon Faire is up in %s until %s (estimate)."):format(s.place, date(fmt, s.finish))
  end
  return FF:T("The Darkmoon Faire comes next on %s in %s (estimate)."):format(date(fmt, s.start), s.place)
end

-- /ff faire
function DM:Command()
  if not self:Enabled() then FF:Print(FF:T("The Darkmoon Faire helper is off (Settings, Features).")); return end
  FF:Print(self:WhenLine(self:Schedule()))
  local carried, total = self:Carried(), 0
  for _, e in ipairs(carried) do
    total = total + e.tickets
    FF:Print(FF:T("%s x%d: %d turn-in(s), %d ticket(s)."):format(e.name, e.count, e.turns, e.tickets))
  end
  local held = count(self.TICKET)
  if #carried == 0 then FF:Print(FF:T("You carry no Darkmoon Faire turn-ins yet."))
  else FF:Print(FF:T("Turn-ins worth %d ticket(s); you hold %d ticket(s) already."):format(total, held)) end
  for _, c in ipairs(self:Cheapest(3)) do
    FF:Print(FF:T("Cheapest tickets: %s, %d for %d ticket(s) - %s per ticket at the auction house."):format(c.name, c.need, c.tickets, FF:Money(c.per)))
  end
end

-- a note once a day while the Faire is up and you carry turn-ins
function DM:Note(now)
  if not self:Enabled() then return nil end
  local s = self:Schedule(now)
  if not s.up then return nil end
  local carried, total = self:Carried(), 0
  for _, e in ipairs(carried) do total = total + e.tickets end
  if total == 0 then return nil end
  local store = FF.Advisor and FF.Advisor.CharStore and FF.Advisor:CharStore()
  local day = date("%Y-%m-%d", now or time())
  if store then
    if store.faireNoted == day then return nil end
    store.faireNoted = day
  end
  local text = self:WhenLine(s) .. " " .. FF:T("Your turn-ins are worth %d ticket(s) (/ff faire)."):format(total)
  FF:Print(text)
  return text
end

pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function()
  if FlipForeverDB and C_Timer and C_Timer.After then C_Timer.After(8, function() pcall(DM.Note, DM) end) end
end)
