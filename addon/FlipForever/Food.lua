-- FlipForever food and water helper (switch foodHelper).
-- After a fight with low health or mana, Eat and Drink buttons use the best food or water in your
-- bags for your level (Blizzard's secure item buttons: you click, out of combat only). A warning
-- shows when you run low, and the merchant you talk to names the food and water it sells for you.
local FF = FlipForever
local F = {}
FF.Food = F

F.LOW_HEALTH, F.LOW_MANA = 0.6, 0.6 -- share left after a fight
F.LOW_COUNT = 5
-- { itemID, level, conjured }
F.FOOD = {
  { 4540, 1 }, { 4541, 5 }, { 4542, 15 }, { 4544, 25 }, { 4601, 35 }, { 8950, 45 },     -- bread
  { 117, 1 }, { 2287, 5 }, { 3770, 15 }, { 3771, 25 }, { 4599, 35 }, { 8952, 45 },      -- meat
  { 4536, 1 }, { 4537, 5 }, { 4538, 15 }, { 4539, 25 }, { 4602, 35 }, { 8953, 45 },     -- fruit
  { 2070, 1 }, { 414, 5 }, { 422, 15 }, { 1707, 25 }, { 3927, 35 }, { 8932, 45 },       -- cheese
  { 787, 1 }, { 4592, 5 }, { 4593, 15 }, { 4594, 25 }, { 21552, 35 }, { 8957, 45 },     -- fish
  { 4604, 1 }, { 4605, 5 }, { 4606, 15 }, { 4607, 25 }, { 4608, 35 }, { 8948, 45 },     -- mushrooms
  { 5349, 1, true }, { 1113, 5, true }, { 1114, 15, true }, { 1487, 25, true }, { 8075, 35, true }, { 8076, 45, true },
}
F.WATER = {
  { 159, 1 }, { 1179, 5 }, { 1205, 15 }, { 1708, 25 }, { 1645, 35 }, { 8766, 45 },
  { 5350, 1, true }, { 2288, 5, true }, { 2136, 15, true }, { 3772, 25, true }, { 8077, 35, true }, { 8078, 45, true }, { 8079, 55, true },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function F:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.foodHelper ~= false end

function F:Level() return tonumber(plain(UnitLevel and UnitLevel("player"))) or 1 end

function F:UsesMana()
  if not UnitPowerType then return false end
  local t = plain(UnitPowerType("player"))
  local max = tonumber(plain(UnitPowerMax and UnitPowerMax("player", 0))) or 0
  return t == 0 and max > 0
end

-- best item of a list in your bags for your level (highest level you can use, conjured first on a tie)
-- -> itemID, total count of usable items of that list
function F:Best(list)
  if not GetItemCount then return nil, 0 end
  local lvl, best, bestLvl, bestConj, total = self:Level(), nil, -1, false, 0
  for _, e in ipairs(list) do
    if e[2] <= lvl then
      local n = tonumber(plain(GetItemCount(e[1]))) or 0
      if n > 0 then
        total = total + n
        if e[2] > bestLvl or (e[2] == bestLvl and e[3] and not bestConj) then
          best, bestLvl, bestConj = e[1], e[2], e[3] and true or false
        end
      end
    end
  end
  return best, total
end

-- the highest level tier you can use (what a merchant should sell you)
function F:Tier()
  local lvl, tier = self:Level(), 1
  for _, t in ipairs({ 1, 5, 15, 25, 35, 45 }) do if t <= lvl then tier = t end end
  return tier
end

local function share(cur, max)
  cur, max = tonumber(plain(cur)), tonumber(plain(max))
  if not cur or not max or max <= 0 then return 1 end
  return cur / max
end

-- what you need now: eat, drink (booleans)
function F:Needs()
  local eat = share(UnitHealth and UnitHealth("player"), UnitHealthMax and UnitHealthMax("player")) < self.LOW_HEALTH
  local drink = self:UsesMana() and share(UnitPower and UnitPower("player", 0), UnitPowerMax and UnitPowerMax("player", 0)) < self.LOW_MANA
  return eat, drink
end

-- the buttons -------------------------------------------------------------------------------------
local frame, buttons
local function itemName(id)
  local n = GetItemInfo and plain(GetItemInfo(id))
  return n or ("item:" .. id)
end

local function build()
  if frame or not CreateFrame then return end
  frame = CreateFrame("Frame", "FlipForeverFoodFrame", UIParent)
  frame:SetSize(150, 24)
  frame:SetPoint("BOTTOM", UIParent, "BOTTOM", 0, 200)
  buttons = {}
  for i, kind in ipairs({ "eat", "drink" }) do
    local b = CreateFrame("Button", "FlipForeverFood" .. kind, frame, "SecureActionButtonTemplate,UIPanelButtonTemplate")
    b:SetSize(72, 22)
    b:SetPoint("LEFT", (i - 1) * 76, 0)
    if b.RegisterForClicks then b:RegisterForClicks("AnyUp", "AnyDown") end
    b:SetText(kind == "eat" and FF:T("Eat") or FF:T("Drink"))
    buttons[kind] = b
  end
  frame:Hide()
end

-- after a fight: show the buttons you need (out of combat only: they are secure buttons)
function F:Offer()
  if not self:Enabled() then return nil end
  if InCombatLockdown and InCombatLockdown() then return nil end
  local eat, drink = self:Needs()
  local food = eat and self:Best(self.FOOD) or nil
  local water = drink and self:Best(self.WATER) or nil
  if not food and not water then
    if frame then frame:Hide() end
    return nil
  end
  build()
  if not frame then return food, water end
  for kind, id in pairs({ eat = food or false, drink = water or false }) do
    local b = buttons[kind]
    if id then
      b:SetAttribute("type", "item")
      b:SetAttribute("item", itemName(id))
      b:Show()
    else
      b:SetAttribute("type", nil)
      b:SetAttribute("item", nil)
      b:Hide()
    end
  end
  frame:Show()
  return food, water
end

-- warnings ----------------------------------------------------------------------------------------
F.warned = {}
function F:CheckLow()
  if not self:Enabled() then return nil end
  local out = {}
  local _, food = self:Best(self.FOOD)
  if food < self.LOW_COUNT then
    if not self.warned.food then out[#out + 1] = FF:T("food (%d left)"):format(food) end
    self.warned.food = true
  else
    self.warned.food = nil
  end
  if self:UsesMana() then
    local _, water = self:Best(self.WATER)
    if water < self.LOW_COUNT then
      if not self.warned.water then out[#out + 1] = FF:T("water (%d left)"):format(water) end
      self.warned.water = true
    else
      self.warned.water = nil
    end
  end
  if #out == 0 then return nil end
  local text = FF:T("Running low on %s"):format(table.concat(out, ", "))
  FF:Print(text)
  return text
end

-- at a merchant: the food and water of your level tier it sells, when you are low
function F:AtMerchant()
  if not self:Enabled() or not GetMerchantNumItems or not GetMerchantItemLink then return nil end
  local want = {}
  local tier = self:Tier()
  local _, food = self:Best(self.FOOD)
  if food < self.LOW_COUNT * 4 then for _, e in ipairs(self.FOOD) do if e[2] == tier and not e[3] then want[e[1]] = true end end end
  if self:UsesMana() then
    local _, water = self:Best(self.WATER)
    if water < self.LOW_COUNT * 4 then for _, e in ipairs(self.WATER) do if e[2] == tier and not e[3] then want[e[1]] = true end end end
  end
  local found = {}
  for i = 1, (GetMerchantNumItems() or 0) do
    local link = GetMerchantItemLink(i)
    local id = type(link) == "string" and tonumber(link:match("item:(%d+)"))
    if id and want[id] then found[#found + 1] = link end
  end
  if #found == 0 then return nil end
  local text = FF:T("Food and water for your level here: %s"):format(table.concat(found, ", "))
  FF:Print(text)
  return text
end

FF:On("PLAYER_REGEN_DISABLED", function() if frame then frame:Hide() end end)
FF:On("PLAYER_REGEN_ENABLED", function()
  if not FlipForeverDB then return end
  pcall(F.Offer, F)
  pcall(F.CheckLow, F)
end)
-- hide the buttons once you are topped up again
local function topped(unit)
  if unit == "player" and frame and frame:IsShown() and not (InCombatLockdown and InCombatLockdown()) then
    local eat, drink = F:Needs()
    if not eat and not drink then frame:Hide() end
  end
end
pcall(FF.On, FF, "UNIT_HEALTH", topped)
pcall(FF.On, FF, "UNIT_POWER_UPDATE", topped)
pcall(FF.On, FF, "MERCHANT_SHOW", function() pcall(F.AtMerchant, F) end)
