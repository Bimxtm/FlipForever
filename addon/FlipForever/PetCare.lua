-- FlipForever hunter pet care (switch petCare).
-- Hunters only. Warns when your pet is no longer happy (content = getting hungry, unhappy = loses
-- damage and loyalty), names the food in your bags it eats and shows a Feed button after the fight
-- (a secure macro button: Feed Pet on that food, out of combat only). Merchants name the food they
-- sell for your pet's diet.
local FF = FlipForever
local P = {}
FF.PetCare = P

P.FEED_SPELL = 6991
-- food by diet: { itemID, level }. The cooked and vendor food comes from the food helper's lists.
P.RAW = {
  Meat = { { 769, 1 }, { 2672, 5 }, { 3173, 12 }, { 1015, 15 }, { 3730, 22 }, { 12203, 27 }, { 12208, 35 }, { 12204, 40 } },
  Fish = { { 6291, 1 }, { 6289, 10 }, { 6308, 15 }, { 6361, 20 }, { 4603, 35 }, { 8365, 35 }, { 13754, 45 } },
}
local DIETS = { "Bread", "Meat", "Fruit", "Cheese", "Fish", "Fungus" }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function P:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.petCare ~= false end

function P:IsHunter()
  if not UnitClass then return false end
  local _, cls = UnitClass("player")
  return plain(cls) == "HUNTER"
end

function P:HasPet()
  return UnitExists and plain(UnitExists("pet")) and not plain(UnitIsDead and UnitIsDead("pet")) and true or false
end

-- 1 unhappy, 2 content, 3 happy (nil without a pet)
function P:Happiness()
  if not GetPetHappiness or not self:HasPet() then return nil end
  return tonumber(plain(GetPetHappiness()))
end

-- the diets your pet eats: { Meat = true, ... } (every diet when the game does not say)
function P:Diet()
  local out, any = {}, false
  if GetPetFoodTypes then
    for _, t in ipairs({ GetPetFoodTypes() }) do
      t = plain(t)
      if t then out[t] = true; any = true end
    end
  end
  if not any then for _, t in ipairs(DIETS) do out[t] = true end end
  return out
end

-- every food the diet allows: { itemID, level }
function P:Foods(diet)
  diet = diet or self:Diet()
  local out = {}
  local food = FF.Food and FF.Food.FOOD or {}
  for i, e in ipairs(food) do
    -- the food helper's list: 6 per diet in DIETS order, then conjured bread
    local kind = e[3] and "Bread" or DIETS[math.floor((i - 1) / 6) + 1]
    if kind and diet[kind] then out[#out + 1] = { e[1], e[2] } end
  end
  for kind, list in pairs(self.RAW) do
    if diet[kind] then for _, e in ipairs(list) do out[#out + 1] = e end end
  end
  return out
end

-- the best food in your bags for your pet (highest level) -> itemID, count of all its food
function P:Best()
  if not GetItemCount then return nil, 0 end
  local best, bestLvl, total = nil, -1, 0
  for _, e in ipairs(self:Foods()) do
    local n = tonumber(plain(GetItemCount(e[1]))) or 0
    if n > 0 then
      total = total + n
      if e[2] > bestLvl then best, bestLvl = e[1], e[2] end
    end
  end
  return best, total
end

local function itemName(id)
  local n = GetItemInfo and plain(GetItemInfo(id))
  return n or ("item:" .. id)
end

-- the Feed button ---------------------------------------------------------------------------------
local button
local function build()
  if button or not CreateFrame then return end
  button = CreateFrame("Button", "FlipForeverPetFeed", UIParent, "SecureActionButtonTemplate,UIPanelButtonTemplate")
  button:SetSize(110, 22)
  button:SetPoint("BOTTOM", UIParent, "BOTTOM", 0, 228)
  if button.RegisterForClicks then button:RegisterForClicks("AnyUp", "AnyDown") end
  button:SetText(FF:T("Feed pet"))
  button:Hide()
end

-- out of combat: show the Feed button when the pet is not happy and you carry its food
function P:Offer()
  if not self:Enabled() or not self:IsHunter() then return nil end
  if InCombatLockdown and InCombatLockdown() then return nil end
  local h = self:Happiness()
  local food = (h and h < 3) and self:Best() or nil
  if not food then
    if button then button:Hide() end
    return nil
  end
  build()
  if button then
    local spell = GetSpellInfo and plain(GetSpellInfo(self.FEED_SPELL)) or "Feed Pet"
    button:SetAttribute("type", "macro")
    button:SetAttribute("macrotext", "/cast " .. spell .. "\n/use " .. itemName(food))
    button:Show()
  end
  return food
end

-- one warning per drop in happiness, with the food it eats
P.last = nil
function P:Check()
  if not self:Enabled() or not self:IsHunter() then return nil end
  local h = self:Happiness()
  local was = self.last
  self.last = h
  if not h or h >= 3 or (was and h >= was) then return nil end
  local food, count = self:Best()
  local text
  if food then
    text = FF:T("Your pet is %s. Feed it %s (%d food in your bags)."):format(h == 1 and FF:T("unhappy") or FF:T("getting hungry"), itemName(food), count)
  else
    text = FF:T("Your pet is %s and you carry no food it eats."):format(h == 1 and FF:T("unhappy") or FF:T("getting hungry"))
  end
  FF:Print(text)
  return text
end

-- at a merchant: food for your pet's diet when you carry less than 20
function P:AtMerchant()
  if not self:Enabled() or not self:IsHunter() or not GetMerchantNumItems or not GetMerchantItemLink then return nil end
  if not self:HasPet() then return nil end
  local _, count = self:Best()
  if count >= 20 then return nil end
  local want = {}
  for _, e in ipairs(self:Foods()) do want[e[1]] = true end
  local found = {}
  for i = 1, (GetMerchantNumItems() or 0) do
    local link = GetMerchantItemLink(i)
    local id = type(link) == "string" and tonumber(link:match("item:(%d+)"))
    if id and want[id] then found[#found + 1] = link end
  end
  if #found == 0 then return nil end
  local text = FF:T("Food your pet eats here: %s"):format(table.concat(found, ", "))
  FF:Print(text)
  return text
end

local function update()
  if not FlipForeverDB then return end
  pcall(P.Check, P)
  pcall(P.Offer, P)
end
local function petUnit(unit) if unit == nil or unit == "pet" or unit == "player" then update() end end
FF:On("PLAYER_REGEN_DISABLED", function() if button then button:Hide() end end)
FF:On("PLAYER_REGEN_ENABLED", update)
pcall(FF.On, FF, "UNIT_HAPPINESS", petUnit)
pcall(FF.On, FF, "UNIT_PET", petUnit)
pcall(FF.On, FF, "UNIT_POWER_UPDATE", function(unit, kind) if unit == "pet" and kind == "HAPPINESS" then update() end end)
pcall(FF.On, FF, "PET_UI_UPDATE", update)
pcall(FF.On, FF, "BAG_UPDATE_DELAYED", function() if not (InCombatLockdown and InCombatLockdown()) then pcall(P.Offer, P) end end)
pcall(FF.On, FF, "MERCHANT_SHOW", function() pcall(P.AtMerchant, P) end)
