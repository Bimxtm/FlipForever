-- FlipForever reputation turn-in finder (switch repTurnIn).
-- The items in your bags and bank that can be turned in for reputation: how many turn-ins they make, the
-- reputation they give, where to hand them in, and what the same items fetch at the auction house, so you
-- can see when selling pays more. Factions you are already Exalted with are marked. /ff turnins lists them;
-- a short note the first time you open your bank in a session.
local FF = FlipForever
local RT = {}
FF.RepTurnIn = RT

local CLOTH_A = { "Stormwind", "Ironforge", "Darnassus", "Gnomeregan Exiles" }
local CLOTH_H = { "Orgrimmar", "Thunder Bluff", "Undercity", "Darkspear Trolls" }
-- item id -> { name, per turn-in, reputation, faction (or "cloth"), where, side (nil = both) }
RT.ITEMS = {
  [12840] = { "Minion's Scourgestone", 20, 25, "Argent Dawn", "Argent Dawn officers at Light's Hope Chapel, Chillwind Camp or the Bulwark (until Honored)" },
  [12841] = { "Invader's Scourgestone", 10, 25, "Argent Dawn", "Argent Dawn officers at Light's Hope Chapel, Chillwind Camp or the Bulwark (until Honored)" },
  [12843] = { "Corruptor's Scourgestone", 1, 25, "Argent Dawn", "Argent Dawn officers at Light's Hope Chapel, Chillwind Camp or the Bulwark" },
  [22523] = { "Insignia of the Crusade", 1, 25, "Argent Dawn", "Light's Hope Chapel in the Eastern Plaguelands" },
  [22524] = { "Insignia of the Dawn", 1, 25, "Argent Dawn", "Light's Hope Chapel in the Eastern Plaguelands" },
  [21377] = { "Deadwood Headdress Feather", 5, 150, "Timbermaw Hold", "Nafien at Timbermaw Hold's Felwood entrance" },
  [21383] = { "Winterfall Spirit Beads", 5, 150, "Timbermaw Hold", "Salfa at Timbermaw Hold's Winterspring entrance" },
  [20404] = { "Encrypted Twilight Text", 10, 500, "Cenarion Circle", "Bor Wildmane at Cenarion Hold in Silithus" },
  [2592] = { "Wool Cloth", 60, 350, "cloth", "the cloth quartermaster in each capital (once per city)" },
  [4306] = { "Silk Cloth", 60, 350, "cloth", "the cloth quartermaster in each capital (once per city)" },
  [4338] = { "Mageweave Cloth", 60, 350, "cloth", "the cloth quartermaster in each capital (once per city)" },
  [14047] = { "Runecloth", 20, 350, "cloth", "the cloth quartermaster in each capital (repeatable)" },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function RT:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.repTurnIn ~= false end

-- how many of an item you hold in bags and bank
function RT:Count(id)
  if GetItemCount then return tonumber(plain(GetItemCount(id, true))) or 0 end
  local c = FF:DB().chars[UnitName and UnitName("player") or "?"]
  local it = type(c) == "table" and c.items or {}
  return (it.bags and it.bags[id] or 0) + (it.bank and it.bank[id] or 0)
end

-- standing per faction name (8 = Exalted), from the game's reputation list
local function standings()
  local out = {}
  if FF.Reputation and FF.Reputation.Read then
    local ok, list = pcall(FF.Reputation.Read, FF.Reputation)
    for _, e in ipairs(ok and list or {}) do out[e.f] = e.s end
  end
  return out
end

-- the turn-ins you can make: { { id, name, count, turns, rep, faction, where, exalted, value } }, most reputation first
function RT:Find()
  local out = {}
  local side = UnitFactionGroup and plain(UnitFactionGroup("player"))
  local st = standings()
  for id, d in pairs(self.ITEMS) do
    local count = self:Count(id)
    local turns = math.floor(count / d[2])
    if turns > 0 then
      local faction, exalted = d[4], false
      if faction == "cloth" then
        local cities = side == "Horde" and CLOTH_H or CLOTH_A
        local open = {}
        for _, c in ipairs(cities) do if st[c] ~= 8 then open[#open + 1] = c end end
        exalted = #open == 0
        faction = table.concat(#open > 0 and open or cities, ", ")
      else
        exalted = st[faction] == 8
      end
      local price = FF.PriceOf and FF:PriceOf(id)
      out[#out + 1] = { id = id, name = d[1], count = count, turns = turns, rep = turns * d[3], faction = faction,
                        where = d[5], exalted = exalted, value = price and price * turns * d[2] or nil }
    end
  end
  table.sort(out, function(a, b)
    if a.exalted ~= b.exalted then return not a.exalted end
    if a.rep ~= b.rep then return a.rep > b.rep end
    return a.name < b.name
  end)
  return out
end

function RT:Line(e)
  local text = FF:T("%s x%d: %d turn-in(s), %d reputation with %s at %s"):format(e.name, e.count, e.turns, e.rep, e.faction, e.where)
  if e.exalted then text = text .. FF:T(" - you are already Exalted, sell them instead") end
  if e.value and e.value > 0 then text = text .. FF:T(" - they would sell for %s"):format(FF:Money(e.value)) end
  return text .. "."
end

-- /ff turnins
function RT:Command()
  if not self:Enabled() then FF:Print(FF:T("The reputation turn-in finder is off (Settings, Features).")); return end
  local list = self:Find()
  if #list == 0 then FF:Print(FF:T("Nothing in your bags or bank makes a full reputation turn-in yet.")); return end
  for _, e in ipairs(list) do FF:Print(self:Line(e)) end
end

-- one note per session when the bank opens
function RT:BankNote()
  if not self:Enabled() or self.noted then return nil end
  local list = self:Find()
  local names = {}
  for _, e in ipairs(list) do if not e.exalted then names[#names + 1] = e.name end end
  if #names == 0 then return nil end
  self.noted = true
  local text = FF:T("Reputation turn-ins you carry: %s (/ff turnins)."):format(table.concat(names, ", "))
  FF:Print(text)
  return text
end

pcall(FF.On, FF, "BANKFRAME_OPENED", function() if FlipForeverDB then pcall(RT.BankNote, RT) end end)
