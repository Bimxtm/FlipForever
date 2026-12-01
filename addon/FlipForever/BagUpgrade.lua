-- FlipForever bag upgrade finder (switch bagUpgrade).
-- Compares your smallest equipped bag (or an empty bag slot) with the bigger bags in your latest auction
-- scan and names the cheapest per extra slot. Once per auction house visit a note names the best deal;
-- /ff bagupgrade lists them. Only bags with a scanned price are shown.
local FF = FlipForever
local BU = {}
FF.BagUpgrade = BU

-- general-purpose bags and their slots
BU.BAGS = {
  { "Linen Bag", 6 }, { "Red Linen Bag", 6 }, { "Woolen Bag", 8 }, { "Green Woolen Bag", 8 },
  { "Small Silk Pack", 10 }, { "Red Woolen Bag", 10 }, { "Mageweave Bag", 12 }, { "Red Mageweave Bag", 12 },
  { "Journeyman's Backpack", 14 }, { "Runecloth Bag", 14 }, { "Traveler's Backpack", 16 }, { "Bottomless Bag", 18 },
}
BU.SHOWN = 3

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function BU:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.bagUpgrade ~= false end

-- slots of the smallest of your four bag slots (0 for an empty one)
function BU:Smallest()
  local C = C_Container
  if not (C and C.GetContainerNumSlots) then return nil end
  local low
  for bag = 1, (NUM_BAG_SLOTS or 4) do
    local ok, n = pcall(C.GetContainerNumSlots, bag)
    n = ok and tonumber(plain(n)) or 0
    if not low or n < low then low = n end
  end
  return low
end

-- bigger bags with a scanned price, cheapest per extra slot first: { name, slots, gain, price, per }
function BU:Options(smallest)
  smallest = smallest or self:Smallest() or 0
  local out = {}
  for _, b in ipairs(self.BAGS) do
    if b[2] > smallest then
      local id = FF.IdFromName and FF:IdFromName(b[1])
      local p = id and FF.PriceOf and FF:PriceOf(id)
      if p and p > 0 then
        local gain = b[2] - smallest
        out[#out + 1] = { name = b[1], slots = b[2], gain = gain, price = p, per = math.floor(p / gain) }
      end
    end
  end
  table.sort(out, function(a, b)
    if a.per ~= b.per then return a.per < b.per end
    return a.slots > b.slots
  end)
  return out, smallest
end

function BU:Text(o)
  return FF:T("%s (%d slots, +%d) %s, %s per slot"):format(o.name, o.slots, o.gain, FF:Money(o.price), FF:Money(o.per))
end

-- once per auction house visit: the best deal, if any
function BU:Check()
  if not self:Enabled() then return nil end
  local list, smallest = self:Options()
  if #list == 0 then return nil end
  local text = FF:T("Bag upgrade for your %d-slot bag: %s"):format(smallest, self:Text(list[1]))
  FF:Print(text)
  return text
end

-- /ff bagupgrade
function BU:Command()
  if not self:Enabled() then FF:Print(FF:T("The bag upgrade finder is off (Settings, Features).")); return end
  local list, smallest = self:Options()
  if #list == 0 then FF:Print(FF:T("No bigger bags in your latest scan for your %d-slot bag."):format(smallest)); return end
  FF:Print(FF:T("Bigger bags than your %d-slot bag, cheapest per slot first:"):format(smallest))
  for i, o in ipairs(list) do
    if i > self.SHOWN then break end
    FF:Print("  " .. self:Text(o))
  end
end

pcall(FF.On, FF, "AUCTION_HOUSE_SHOW", function() pcall(BU.Check, BU) end)
