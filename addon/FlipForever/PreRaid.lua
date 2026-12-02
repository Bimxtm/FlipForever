-- FlipForever pre-raid gear list (switch preRaidList).
-- For your class and role, the gear to collect before raiding: your class's dungeon set for the armor
-- slots (from the dungeon set tracker) plus well-known jewellery, cloaks, trinkets and crafted pieces for
-- the role, each with where it comes from and its scanned auction price, and the ones you wear or carry
-- ticked off. /ff preraid [physical | caster | healer] (the role is remembered per character).
local FF = FlipForever
local PR = {}
FF.PreRaid = PR

PR.ROLES = { physical = true, caster = true, healer = true }
PR.DEFAULT = { WARRIOR = "physical", ROGUE = "physical", HUNTER = "physical", MAGE = "caster", WARLOCK = "caster",
               PRIEST = "healer", DRUID = "healer", PALADIN = "healer", SHAMAN = "healer" }
-- role -> { { slot, item, where } }
PR.EXTRAS = {
  physical = {
    { "Head", "Lionheart Helm", "crafted by blacksmiths (instead of the set helm)" },
    { "Neck", "Mark of Fordring", "the quest In Dreams, Eastern Plaguelands" },
    { "Back", "Cape of the Black Baron", "Baron Rivendare, Stratholme" },
    { "Hands", "Devilsaur Gauntlets", "crafted by leatherworkers (leather and mail wearers)" },
    { "Legs", "Devilsaur Leggings", "crafted by leatherworkers (leather and mail wearers)" },
    { "Trinket", "Hand of Justice", "Emperor Dagran Thaurissan, Blackrock Depths" },
    { "Trinket", "Blackhand's Breadth", "General Drakkisath, Upper Blackrock Spire" },
  },
  caster = {
    { "Neck", "Jeweled Amulet of Cainwyn", "Baron Rivendare, Stratholme" },
    { "Chest", "Robe of the Archmage", "crafted by tailors (mages)" },
    { "Trinket", "Briarwood Reed", "Upper Blackrock Spire" },
    { "Trinket", "Royal Seal of Eldre'Thalas", "the Dire Maul tribute run (your class's version)" },
  },
  healer = {
    { "Neck", "Animated Chain Necklace", "Stratholme" },
    { "Chest", "Truefaith Vestments", "crafted by tailors (priests)" },
    { "Trinket", "Royal Seal of Eldre'Thalas", "the Dire Maul tribute run (your class's version)" },
  },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function PR:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.preRaidList ~= false end

local function class()
  local _, c = UnitClass("player")
  return plain(c)
end

-- this character's role: the one it chose with /ff preraid <role>, else its class's usual one
function PR:Role()
  local store = FF.Advisor and FF.Advisor.CharStore and FF.Advisor:CharStore()
  local r = store and store.preRaidRole
  if r and self.ROLES[r] then return r end
  return self.DEFAULT[class() or ""] or "physical"
end

-- names of the items you wear and carry
local function ownedNames()
  local out = {}
  local ids = FF.DungeonSet and FF.DungeonSet.Items and FF.DungeonSet:Items() or {}
  local fn = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  for _, id in ipairs(ids) do
    local ok, name = pcall(fn, id)
    name = ok and plain(name)
    if name then out[name] = true end
  end
  return out
end

local function price(name)
  local id = FF.IdFromName and FF:IdFromName(name)
  local v = id and FF.PriceOf and FF:PriceOf(id)
  return (v and v > 0) and v or nil
end

-- { role, set, have, total, rows = { { slot, item, where, have, price } } }
function PR:List(role)
  role = role or self:Role()
  local rows = {}
  local ds = FF.DungeonSet and FF.DungeonSet.Status and FF.DungeonSet:Status(class())
  for _, p in ipairs(ds and ds.pieces or {}) do
    rows[#rows + 1] = { slot = p.label, item = p.name or p.want or FF:T("%s piece"):format(ds.set), where = p.from,
                        have = p.name ~= nil, price = p.price }
  end
  local owned = ownedNames()
  for _, e in ipairs(self.EXTRAS[role] or {}) do
    rows[#rows + 1] = { slot = e[1], item = e[2], where = e[3], have = owned[e[2]] == true, price = price(e[2]) }
  end
  local have = 0
  for _, r in ipairs(rows) do if r.have then have = have + 1 end end
  return { role = role, set = ds and ds.set, have = have, total = #rows, rows = rows }
end

-- /ff preraid [role]
function PR:Command(rest)
  if not self:Enabled() then FF:Print(FF:T("The pre-raid gear list is off (Settings, Features).")); return end
  rest = (rest or ""):lower():match("^%s*(%a*)")
  if rest ~= "" then
    if not self.ROLES[rest] then FF:Print(FF:T("Roles: physical, caster, healer.")); return end
    if FF.Advisor and FF.Advisor.CharStore then FF.Advisor:CharStore().preRaidRole = rest end
  end
  local l = self:List()
  FF:Print(FF:T("Pre-raid gear (%s%s): you have %d of %d."):format(FF:T(l.role), l.set and (", " .. l.set .. " set") or "", l.have, l.total))
  local have = {}
  for _, r in ipairs(l.rows) do
    if r.have then
      have[#have + 1] = r.item
    else
      FF:Print(("  %s: %s - %s%s"):format(FF:T(r.slot), r.item, FF:T(r.where), r.price and (" (" .. FF:Money(r.price) .. ")") or ""))
    end
  end
  if #have > 0 then FF:Print(FF:T("You have: %s."):format(table.concat(have, ", "))) end
end
