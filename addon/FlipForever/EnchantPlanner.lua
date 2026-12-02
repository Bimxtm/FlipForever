-- FlipForever enchant planner (switch enchantPlanner).
-- The enchants that fit your equipped gear at your level, what their materials cost at your scanned
-- prices, and the most stat gain per gold first; slots without an enchant are named. When this
-- character knows Enchanting, the reagents saved from its Enchanting window are used instead of the
-- built-in ones. /ff enchants lists them.
local FF = FlipForever
local EP = {}
FF.EnchantPlanner = EP

-- materials
local STRANGE, SOUL, VISION, DREAM, ILLUSION = 10940, 11083, 11137, 11176, 16204
local GMYSTIC, LNETHER, GNETHER, LETERNAL, GETERNAL = 11135, 11174, 11175, 16202, 16203
local LGLIM, LGLOW, SRAD, LRAD, SBRIL, LBRIL = 11084, 11139, 11177, 11178, 14343, 14344
local ORB, WATER, AIR, FIRE, AQUAMARINE, LMYSTIC = 12811, 7080, 7082, 7078, 7909, 11134

-- slot -> inventory slot id
EP.SLOTS = { Wrist = 9, Chest = 5, Back = 15, Feet = 8, Hands = 10, Weapon = 16, ["Two-hand"] = 16, Shield = 17 }
EP.ORDER = { "Weapon", "Two-hand", "Chest", "Back", "Wrist", "Hands", "Feet", "Shield" }

-- { slot, recipe name, what it gives, points (rough stat value), from level, { { item, count } } }
-- built-in reagents are written from general knowledge of the classic game
EP.LIST = {
  { "Wrist", "Enchant Bracer - Lesser Strength", "+3 Strength", 3, 20, { { SOUL, 2 } } },
  { "Wrist", "Enchant Bracer - Strength", "+5 Strength", 5, 35, { { VISION, 1 } } },
  { "Wrist", "Enchant Bracer - Greater Stamina", "+7 Stamina", 7, 45, { { DREAM, 5 } } },
  { "Wrist", "Enchant Bracer - Greater Strength", "+7 Strength", 7, 45, { { DREAM, 2 }, { GNETHER, 1 } } },
  { "Wrist", "Enchant Bracer - Superior Stamina", "+9 Stamina", 9, 55, { { ILLUSION, 15 } } },
  { "Wrist", "Enchant Bracer - Superior Strength", "+9 Strength", 9, 55, { { ILLUSION, 6 }, { WATER, 6 } } },
  { "Chest", "Enchant Chest - Superior Health", "+50 Health", 5, 40, { { VISION, 6 } } },
  { "Chest", "Enchant Chest - Stats", "+3 to all stats", 15, 45, { { LRAD, 1 }, { DREAM, 3 }, { GNETHER, 2 } } },
  { "Chest", "Enchant Chest - Major Health", "+100 Health", 10, 55, { { ILLUSION, 6 }, { SBRIL, 1 } } },
  { "Chest", "Enchant Chest - Greater Stats", "+4 to all stats", 20, 55, { { LBRIL, 4 }, { ILLUSION, 15 }, { GETERNAL, 10 } } },
  { "Back", "Enchant Cloak - Greater Defense", "+50 Armor", 5, 40, { { VISION, 3 } } },
  { "Back", "Enchant Cloak - Superior Defense", "+70 Armor", 7, 55, { { ILLUSION, 8 } } },
  { "Feet", "Enchant Boots - Minor Speed", "slightly faster run speed", 10, 40, { { SRAD, 1 }, { AQUAMARINE, 1 }, { LMYSTIC, 1 } } },
  { "Feet", "Enchant Boots - Stamina", "+5 Stamina", 5, 40, { { VISION, 5 } } },
  { "Feet", "Enchant Boots - Agility", "+5 Agility", 5, 45, { { LNETHER, 2 } } },
  { "Feet", "Enchant Boots - Greater Stamina", "+7 Stamina", 7, 50, { { DREAM, 10 } } },
  { "Feet", "Enchant Boots - Greater Agility", "+7 Agility", 7, 55, { { LETERNAL, 8 } } },
  { "Hands", "Enchant Gloves - Agility", "+5 Agility", 5, 45, { { LNETHER, 1 }, { VISION, 3 } } },
  { "Hands", "Enchant Gloves - Greater Strength", "+7 Strength", 7, 50, { { GNETHER, 4 }, { DREAM, 4 } } },
  { "Hands", "Enchant Gloves - Greater Agility", "+7 Agility", 7, 55, { { LETERNAL, 3 }, { ILLUSION, 3 } } },
  { "Weapon", "Enchant Weapon - Lesser Striking", "+2 weapon damage", 4, 25, { { SOUL, 2 }, { LGLIM, 1 } } },
  { "Weapon", "Enchant Weapon - Striking", "+3 weapon damage", 6, 35, { { GMYSTIC, 2 }, { LGLOW, 1 } } },
  { "Weapon", "Enchant Weapon - Fiery Weapon", "fire damage on hit", 10, 40, { { SRAD, 4 }, { FIRE, 1 } } },
  { "Weapon", "Enchant Weapon - Greater Striking", "+4 weapon damage", 8, 50, { { LRAD, 2 }, { GNETHER, 2 } } },
  { "Weapon", "Enchant Weapon - Superior Striking", "+5 weapon damage", 10, 55, { { LBRIL, 2 }, { GETERNAL, 10 } } },
  { "Weapon", "Enchant Weapon - Crusader", "chance on hit: +100 Strength and a heal", 20, 55, { { LBRIL, 4 }, { ORB, 2 } } },
  { "Two-hand", "Enchant 2H Weapon - Lesser Impact", "+3 weapon damage", 6, 25, { { LGLIM, 1 }, { SOUL, 3 } } },
  { "Two-hand", "Enchant 2H Weapon - Impact", "+5 weapon damage", 10, 40, { { LGLOW, 1 }, { VISION, 4 } } },
  { "Two-hand", "Enchant 2H Weapon - Greater Impact", "+7 weapon damage", 14, 50, { { LRAD, 2 }, { DREAM, 2 } } },
  { "Two-hand", "Enchant 2H Weapon - Agility", "+25 Agility", 25, 58, { { LBRIL, 10 }, { GETERNAL, 6 }, { ILLUSION, 14 }, { AIR, 4 } } },
  { "Shield", "Enchant Shield - Stamina", "+5 Stamina", 5, 40, { { VISION, 5 } } },
  { "Shield", "Enchant Shield - Greater Stamina", "+7 Stamina", 7, 50, { { DREAM, 10 } } },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function EP:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.enchantPlanner ~= false end

-- your equipped slots: { [slot] = { link, enchanted } } (Weapon or Two-hand by the main hand's kind; Shield only with one)
function EP:Gear()
  local out = {}
  if not GetInventoryItemLink then return out end
  for slot, inv in pairs(self.SLOTS) do
    local link = plain(GetInventoryItemLink("player", inv))
    if link then
      local ench = tonumber(link:match("item:%d+:(%d*)")) or 0
      local loc = GetItemInfo and select(9, GetItemInfo(link))
      loc = plain(loc)
      local fits = true
      if slot == "Weapon" then fits = loc ~= "INVTYPE_2HWEAPON" end
      if slot == "Two-hand" then fits = loc == "INVTYPE_2HWEAPON" end
      if slot == "Shield" then fits = loc == "INVTYPE_SHIELD" end
      if fits then out[slot] = { link = link, enchanted = ench > 0 } end
    end
  end
  return out
end

-- reagents saved from this character's Enchanting window, by recipe name
function EP:SavedMats()
  local out = {}
  if not (FF.Professions and FF.Professions.Store and FF.Advisor and FF.Advisor.CharStore) then return out end
  local ok, store = pcall(FF.Professions.Store, FF.Professions)
  local s = ok and store and (store[(_G and _G.PROFESSIONS_ENCHANTING) or "Enchanting"] or store.Enchanting)
  for _, r in ipairs(s and s.recipes or {}) do
    if r.name and r.mats and #r.mats > 0 then out[r.name] = r.mats end
  end
  return out
end

-- the cost of a reagent list at scanned prices; nil when a reagent has no price
function EP:Cost(mats)
  local total = 0
  for _, m in ipairs(mats) do
    local p = FF.PriceOf and FF:PriceOf(m[1])
    if not p or p <= 0 then return nil end
    total = total + p * m[2]
  end
  return total
end

-- the enchants for your gear at your level, best gold per point first (no price last):
-- { { slot, name, gives, points, cost, perPoint, enchanted } }
function EP:Plan(lvl)
  lvl = lvl or tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local gear, saved, out = self:Gear(), self:SavedMats(), {}
  for _, e in ipairs(self.LIST) do
    local g = gear[e[1]]
    if g and e[5] <= lvl then
      local cost = self:Cost(saved[e[2]] or e[6])
      out[#out + 1] = { slot = e[1], name = e[2], gives = e[3], points = e[4], cost = cost,
                        perPoint = cost and math.floor(cost / e[4]) or nil, enchanted = g.enchanted }
    end
  end
  table.sort(out, function(a, b)
    if a.enchanted ~= b.enchanted then return not a.enchanted end
    if (a.perPoint ~= nil) ~= (b.perPoint ~= nil) then return a.perPoint ~= nil end
    if a.perPoint and a.perPoint ~= b.perPoint then return a.perPoint < b.perPoint end
    return a.name < b.name
  end)
  return out
end

-- /ff enchants
function EP:Command()
  if not self:Enabled() then FF:Print(FF:T("The enchant planner is off (Settings, Features).")); return end
  local plan = self:Plan()
  if #plan == 0 then FF:Print(FF:T("No enchants for your gear at your level yet (the first ones are for level 20 and up).")); return end
  local bare = {}
  for _, slot in ipairs(self.ORDER) do
    local g = self:Gear()[slot]
    if g and not g.enchanted then bare[#bare + 1] = FF:T(slot) end
  end
  if #bare > 0 then FF:Print(FF:T("Not enchanted: %s."):format(table.concat(bare, ", "))) end
  FF:Print(FF:T("Enchants for your gear, most stat per gold first:"))
  for i, e in ipairs(plan) do
    if i > 12 then break end
    local name = e.name:gsub("^Enchant ", "")
    local price = e.cost and FF:T("%s (%s per point)"):format(FF:Money(e.cost), FF:Money(e.perPoint)) or FF:T("no price in your scan")
    FF:Print(FF:T("  %s: %s, %s - %s%s"):format(FF:T(e.slot), name, FF:T(e.gives), price,
      e.enchanted and FF:T(" (slot already enchanted)") or ""))
  end
end
