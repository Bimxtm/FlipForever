-- FlipForever dungeon set tracker (switch dungeonSetTracker).
-- The pieces of your class's dungeon set (Valor, Magister's, Dreadmist...) you wear or carry, and for each
-- missing piece where it drops: helm from Darkmaster Gandling (Scholomance), chest from General Drakkisath
-- (Upper Blackrock Spire), legs from Baron Rivendare (Stratholme); bracers and belt are world drops you can
-- buy (shown with your scanned auction price); shoulders, gloves and boots drop from a boss in Blackrock
-- Spire, Scholomance or Stratholme that depends on your class. A note when you get a new piece; /ff dungeonset.
local FF = FlipForever
local DS = {}
FF.DungeonSet = DS

-- set word in the item names, and the names of the bracers and belt (bought or found as world drops)
DS.SETS = {
  WARRIOR = { set = "Valor", word = "of Valor", wrist = "Bracers of Valor", waist = "Belt of Valor" },
  PALADIN = { set = "Lightforge", word = "Lightforge", wrist = "Lightforge Bracers", waist = "Lightforge Belt" },
  HUNTER = { set = "Beaststalker", word = "Beaststalker", wrist = "Beaststalker's Bindings", waist = "Beaststalker's Belt" },
  ROGUE = { set = "Shadowcraft", word = "Shadowcraft", wrist = "Shadowcraft Bracers", waist = "Shadowcraft Belt" },
  PRIEST = { set = "Devout", word = "Devout", wrist = "Devout Bracers", waist = "Devout Belt" },
  SHAMAN = { set = "The Elements", word = "of Elements", wrist = "Bindings of Elements", waist = "Cord of Elements" },
  MAGE = { set = "Magister's", word = "Magister's", wrist = "Magister's Bindings", waist = "Magister's Belt" },
  WARLOCK = { set = "Dreadmist", word = "Dreadmist", wrist = "Dreadmist Bracers", waist = "Dreadmist Belt" },
  DRUID = { set = "Wildheart", word = "Wildheart", wrist = "Wildheart Bracers", waist = "Wildheart Belt" },
}
-- the 8 slots in order, with where the piece comes from
DS.SLOTS = {
  { key = "INVTYPE_HEAD", label = "Head", from = "Darkmaster Gandling, Scholomance" },
  { key = "INVTYPE_SHOULDER", label = "Shoulders", from = "a boss in Blackrock Spire, Scholomance or Stratholme (by class)" },
  { key = "INVTYPE_CHEST", label = "Chest", from = "General Drakkisath, Upper Blackrock Spire" },
  { key = "INVTYPE_WRIST", label = "Wrist", from = "world drop (auction house)", buy = "wrist" },
  { key = "INVTYPE_WAIST", label = "Waist", from = "world drop (auction house)", buy = "waist" },
  { key = "INVTYPE_HAND", label = "Hands", from = "a boss in Blackrock Spire, Scholomance or Stratholme (by class)" },
  { key = "INVTYPE_LEGS", label = "Legs", from = "Baron Rivendare, Stratholme" },
  { key = "INVTYPE_FEET", label = "Feet", from = "a boss in Blackrock Spire, Scholomance or Stratholme (by class)" },
}
DS.FROM_LEVEL = 50

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function DS:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.dungeonSetTracker ~= false end

local function info(id)
  local fn = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not (fn and id) then return nil end
  local ok, name, _, quality, _, _, _, _, _, loc = pcall(fn, id)
  if not ok then return nil end
  return plain(name), plain(quality), plain(loc)
end

-- item IDs you wear and carry
function DS:Items()
  local ids = {}
  for slot = 1, 19 do
    local id = GetInventoryItemID and plain(GetInventoryItemID("player", slot))
    if id then ids[#ids + 1] = id end
  end
  local C = C_Container
  if C and C.GetContainerNumSlots and C.GetContainerItemInfo then
    for bag = 0, (NUM_BAG_SLOTS or 4) do
      local okN, n = pcall(C.GetContainerNumSlots, bag)
      for s = 1, (okN and tonumber(plain(n)) or 0) do
        local okI, it = pcall(C.GetContainerItemInfo, bag, s)
        local id = okI and it and plain(it.itemID)
        if id then ids[#ids + 1] = id end
      end
    end
  end
  return ids
end

-- { set, have = n, pieces = { { label, name or nil, from, price } } } for a class, or nil
function DS:Status(class)
  local set = self.SETS[class or ""]
  if not set then return nil end
  local owned = {}
  for _, id in ipairs(self:Items()) do
    local name, quality, loc = info(id)
    if name and loc and (quality or 0) >= 3 and name:find(set.word, 1, true) then owned[loc] = name end
  end
  local out = { set = set.set, have = 0, pieces = {} }
  for _, s in ipairs(self.SLOTS) do
    local p = { label = s.label, name = owned[s.key], from = s.from }
    if p.name then
      out.have = out.have + 1
    elseif s.buy then
      local wanted = set[s.buy]
      local id = FF.IdFromName and FF:IdFromName(wanted)
      local v = id and FF.PriceOf and FF:PriceOf(id)
      p.want, p.price = wanted, (v and v > 0) and v or nil
    end
    out.pieces[#out.pieces + 1] = p
  end
  return out
end

local function me()
  local _, class = UnitClass("player")
  return plain(class), tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
end

-- a note when the number of pieces you own goes up
DS.lastHave = nil
function DS:Check()
  if not self:Enabled() then return nil end
  local class, level = me()
  if level < self.FROM_LEVEL then return nil end
  local st = self:Status(class)
  if not st then return nil end
  local before = self.lastHave
  self.lastHave = st.have
  if before == nil or st.have <= before then return nil end
  local text = FF:T("Dungeon set %s: %d of 8 pieces."):format(st.set, st.have)
  FF:Print(text)
  return text
end

-- /ff dungeonset
function DS:Command()
  if not self:Enabled() then FF:Print(FF:T("The dungeon set tracker is off (Settings, Features).")); return end
  local class = me()
  local st = self:Status(class)
  if not st then FF:Print(FF:T("No dungeon set known for your class.")); return end
  FF:Print(FF:T("Dungeon set %s: %d of 8 pieces."):format(st.set, st.have))
  for _, p in ipairs(st.pieces) do
    if p.name then
      FF:Print(("  |cff33ff99%s|r: %s"):format(FF:T(p.label), p.name))
    else
      FF:Print(("  %s: %s%s"):format(FF:T(p.label), p.want and (p.want .. " - ") or "", FF:T(p.from))
        .. (p.price and (" - " .. FF:Money(p.price)) or ""))
    end
  end
end

local pending = false
pcall(FF.On, FF, "BAG_UPDATE_DELAYED", function()
  if pending then return end
  pending = true
  local function run() pending = false; pcall(DS.Check, DS) end
  if C_Timer and C_Timer.After then C_Timer.After(2, run) else run() end
end)
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function() DS.lastHave = nil; pcall(DS.Check, DS) end)
