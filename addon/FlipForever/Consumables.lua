-- FlipForever dungeon and raid consumables (switch consumables).
-- /ff consumables [dungeon or raid]: the potions, elixirs, food and scrolls that fit your build and
-- level for that place, with your scanned auction prices and how many you already carry. The missing
-- ones join your shopping list the next time you open the auction house (until you pick another place).
local FF = FlipForever
local C = {}
FF.Consumables = C

-- { itemID, level, kind } ; kind: physical, caster, healer, tank or all
-- per group, the highest level you can use is picked
C.GROUPS = {
  { key = "heal", qty = 5, raid = 10, list = {
    { 118, 1, "all" }, { 858, 3, "all" }, { 929, 12, "all" }, { 1710, 21, "all" }, { 3928, 35, "all" }, { 13446, 45, "all" } } },
  { key = "mana", qty = 5, raid = 10, list = {
    { 2455, 5, "mana" }, { 3385, 14, "mana" }, { 3827, 22, "mana" }, { 6149, 31, "mana" }, { 13443, 41, "mana" }, { 13444, 49, "mana" } } },
  { key = "battle", qty = 2, raid = 4, list = {
    { 2454, 1, "physical" }, { 3390, 18, "physical" }, { 8949, 27, "physical" }, { 9187, 38, "physical" }, { 13452, 46, "physical" },
    { 9155, 37, "caster" }, { 13454, 47, "caster" },
    { 3383, 15, "healer" }, { 9179, 37, "healer" }, { 20007, 40, "healer" },
    { 5997, 1, "tank" }, { 3389, 16, "tank" }, { 8951, 29, "tank" }, { 13445, 43, "tank" } } },
  { key = "flask", qty = 0, raid = 1, list = {
    { 13510, 50, "tank" }, { 13510, 50, "physical" }, { 13512, 50, "caster" }, { 13511, 50, "healer" } } },
  { key = "food", qty = 5, raid = 10, list = {
    { 20452, 45, "physical" }, { 13928, 45, "physical" }, { 18254, 45, "caster" }, { 13931, 45, "healer" }, { 12216, 40, "tank" } } },
  { key = "scroll", qty = 1, raid = 2, list = {
    { 3012, 1, "physical" }, { 1477, 15, "physical" }, { 4425, 30, "physical" }, { 10309, 45, "physical" },
    { 955, 1, "caster" }, { 2290, 15, "caster" }, { 4419, 30, "caster" }, { 10308, 45, "caster" },
    { 1181, 1, "healer" }, { 1712, 15, "healer" }, { 4424, 30, "healer" }, { 10306, 45, "healer" },
    { 3013, 1, "tank" }, { 1478, 15, "tank" }, { 4421, 30, "tank" }, { 10305, 45, "tank" } } },
}
C.RAIDS = {
  { "Zul'Gurub", 60 }, { "Molten Core", 60 }, { "Onyxia's Lair", 60 }, { "Blackwing Lair", 60 },
  { "Ruins of Ahn'Qiraj", 60 }, { "Temple of Ahn'Qiraj", 60 }, { "Naxxramas", 60 },
}
C.CASTER = { MAGE = true, WARLOCK = true, PRIEST = true }
C.PHYSICAL = { WARRIOR = true, ROGUE = true, HUNTER = true }
C.NO_MANA = { WARRIOR = true, ROGUE = true }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function C:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.consumables ~= false end

-- your kind: tank, healer, physical or caster (from the Advisor build and class)
function C:Kind()
  local AD = FF.Advisor
  local p = AD and AD.Player and AD:Player()
  local class = p and p.class or "?"
  local b = p and AD.Build and AD:Build(p)
  local role = b and b.role
  if role == "tank" then return "tank", class end
  if role == "healer" then return "healer", class end
  if self.CASTER[class] then return "caster", class end
  if self.PHYSICAL[class] then return "physical", class end
  local id = tostring(b and b.id or ""):lower()
  if id:find("ret") or id:find("enh") or id:find("feral") or id:find("cat") or id:find("bear") then return "physical", class end
  return "caster", class
end

-- a place by (part of its) name: name, top level, raid?
function C:Place(text)
  text = tostring(text or ""):lower()
  local lvl = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  for _, r in ipairs(self.RAIDS) do
    if text ~= "" and r[1]:lower():find(text, 1, true) then return r[1], r[2], true end
  end
  local list = FF.DungeonData and FF.DungeonData.LIST or {}
  if text ~= "" then
    for _, d in ipairs(list) do
      if tostring(d[1]):lower():find(text, 1, true) then return d[1], d[3], false end
    end
    return nil
  end
  -- no name: the dungeon that fits your level best
  local best
  for _, d in ipairs(list) do
    if d[2] <= lvl and lvl <= d[3] + 2 and (not best or d[2] > best[2]) then best = d end
  end
  if best then return best[1], best[3], false end
  return nil
end

-- the list for a place: { { id, want, have, price } }
function C:List(top, raid)
  local kind, class = self:Kind()
  local lvl = math.min(tonumber(plain(UnitLevel and UnitLevel("player"))) or 1, top or 60)
  local out = {}
  for _, g in ipairs(self.GROUPS) do
    local want = raid and g.raid or g.qty
    if want > 0 and not (g.key == "mana" and self.NO_MANA[class]) then
      local best, bestLvl
      for _, e in ipairs(g.list) do
        local fits = e[3] == "all" or e[3] == "mana" or e[3] == kind
        if fits and e[2] <= lvl and (not bestLvl or e[2] > bestLvl) then best, bestLvl = e[1], e[2] end
      end
      if best then
        local have = tonumber(plain(GetItemCount and GetItemCount(best))) or 0
        out[#out + 1] = { id = best, want = want, have = have, price = FF:PriceOf(best) }
      end
    end
  end
  return out, kind
end

-- /ff consumables [place]
function C:Command(text)
  if not self:Enabled() then FF:Print(FF:T("Consumables list is off (Settings, Features).")) return nil end
  local name, top, raid = self:Place(text)
  if not name then
    FF:Print(FF:T("No dungeon or raid found. Use /ff consumables <name>, for example /ff consumables molten core."))
    return nil
  end
  local list, kind = self:List(top, raid)
  local shop, lines = {}, {}
  for _, e in ipairs(list) do
    local missing = math.max(0, e.want - e.have)
    local price = e.price and e.price > 0 and FF:Money(e.price) or FF:T("no price")
    lines[#lines + 1] = ("%s x%d (%s, %s)"):format(FF:ItemName(e.id) or ("item " .. e.id), e.want, price, FF:T("you have %d"):format(e.have))
    if missing > 0 and e.price and e.price > 0 then
      shop[#shop + 1] = { id = e.id, qty = missing, have0 = e.have, max = math.floor(e.price * 1.25) }
    end
  end
  if FF.Advisor and FF.Advisor.CharStore then FF.Advisor:CharStore().consumables = { place = name, list = shop } end
  FF:Print(FF:T("Consumables for %s (%s):"):format(name, FF:T(kind)))
  for _, l in ipairs(lines) do FF:Print("  " .. l) end
  if #shop > 0 then FF:Print(FF:T("%d missing will join your shopping list at the auction house."):format(#shop)) end
  return name, lines, shop
end

-- at the auction house: put the missing consumables on the shopping list
function C:AddToPlan()
  local plan = FF:Plan()
  if not (plan and plan.buy) then return 0 end
  for i = #plan.buy, 1, -1 do if plan.buy[i].consumable then table.remove(plan.buy, i) end end
  if not self:Enabled() or not (FF.Advisor and FF.Advisor.CharStore) then return 0 end
  local saved = FF.Advisor:CharStore().consumables
  if type(saved) ~= "table" or type(saved.list) ~= "table" then return 0 end
  local onList = {}
  for _, b in ipairs(plan.buy) do onList[b.id] = true end
  local added = 0
  for _, m in ipairs(saved.list) do
    local have = tonumber(plain(GetItemCount and GetItemCount(m.id))) or 0
    -- what you bought since the list was made counts
    local qty = (m.qty or 0) - math.max(0, have - (m.have0 or 0))
    if not onList[m.id] and qty > 0 and (m.max or 0) > 0 then
      plan.buy[#plan.buy + 1] = { id = m.id, name = FF:ItemName(m.id), qty = qty, max = m.max, consumable = true }
      added = added + 1
    end
  end
  if added > 0 then FF:Print(FF:T("Added %d consumable%s for %s to your shopping list."):format(added, FF:Plural(added), tostring(saved.place))) end
  return added
end

FF:On("AUCTION_HOUSE_SHOW", function() pcall(C.AddToPlan, C) end)
