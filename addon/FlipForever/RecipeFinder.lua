-- FlipForever unknown recipe finder (switch recipeFinder).
-- The recipes in your latest auction scan for your professions that you do not know yet and can learn at
-- your skill, cheapest first, with what they make and what that sells for. /ff newrecipes lists them; a
-- short note the first time you open the auction house in a session.
local FF = FlipForever
local RF = {}
FF.RecipeFinder = RF

-- recipe item subclass -> profession
RF.SUBCLASS = { [1] = "Leatherworking", [2] = "Tailoring", [3] = "Engineering", [4] = "Blacksmithing", [5] = "Cooking",
                [6] = "Alchemy", [7] = "First Aid", [8] = "Enchanting", [9] = "Fishing" }
local PREFIX = { "Pattern: ", "Recipe: ", "Plans: ", "Schematic: ", "Formula: ", "Manual: " }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function RF:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.recipeFinder ~= false end

-- what a recipe item teaches: the name without its "Pattern: " / "Recipe: " ... prefix
function RF:Teaches(name)
  for _, p in ipairs(PREFIX) do
    if name:sub(1, #p) == p then return name:sub(#p + 1) end
  end
  return nil
end

-- the tooltip lines of an item (C_TooltipInfo where the client has it, else a hidden tooltip)
local tip
local function tooltipLines(id)
  local out = {}
  if C_TooltipInfo and C_TooltipInfo.GetItemByID then
    local data = C_TooltipInfo.GetItemByID(id)
    for _, l in ipairs(data and data.lines or {}) do out[#out + 1] = plain(l.leftText) or "" end
    return out
  end
  if not (CreateFrame and UIParent) then return out end
  tip = tip or CreateFrame("GameTooltip", "FlipForeverRecipeTip", UIParent, "GameTooltipTemplate")
  tip:SetOwner(UIParent, "ANCHOR_NONE")
  tip:SetHyperlink("item:" .. id)
  for i = 1, tip:NumLines() do
    local fs = _G["FlipForeverRecipeTipTextLeft" .. i]
    out[#out + 1] = fs and plain(fs:GetText()) or ""
  end
  tip:Hide()
  return out
end

-- required skill and whether this character knows it already, from the tooltip (cached per item)
RF.cache = {}
function RF:Requirement(id, prof)
  local c = self.cache[id]
  if c then return c.skill, c.known end
  local skill, known
  for _, line in ipairs(tooltipLines(id)) do
    skill = skill or tonumber(line:match("^Requires " .. prof .. " %((%d+)%)"))
    if line == ITEM_SPELL_KNOWN or line == "Already known" then known = true end
  end
  if skill then self.cache[id] = { skill = skill, known = known } end
  return skill, known
end

-- recipe names this character knows, per profession, from the profession windows it opened
local function knownNames()
  local out = {}
  local store = FF.Professions and FF.Professions.Store and FF.Professions:Store() or {}
  for prof, s in pairs(store) do
    out[prof] = {}
    for _, r in ipairs(s.recipes or {}) do
      if r.learned ~= false and r.name then out[prof][r.name] = true end
    end
  end
  return out
end

-- the recipes you could learn: { { id, name, prof, skill, price, makes, makesPrice } }, cheapest first
function RF:Find()
  local out = {}
  local info = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not (info and FF.ScannedPrices and FF.ProfCap) then return out end
  local mine = {}
  for _, p in ipairs(FF.ProfCap:Professions()) do mine[p.name] = p.rank end
  local known = knownNames()
  local db = FF:DB()
  local byName
  for id, price in pairs(FF:ScannedPrices()) do
    local name, _, _, _, _, _, _, _, _, _, _, class, sub = info(id)
    name, class, sub = plain(name), tonumber(plain(class)), tonumber(plain(sub))
    local prof = class == 9 and sub and self.SUBCLASS[sub]
    local teaches = name and prof and mine[prof] and self:Teaches(name)
    if teaches and not (known[prof] and known[prof][teaches]) then
      local skill, isKnown = self:Requirement(id, prof)
      if not isKnown and (not skill or skill <= mine[prof]) then
        if not byName then
          byName = {}
          for nid, n in pairs(db.names or {}) do byName[n] = nid end
        end
        local made = byName[teaches]
        out[#out + 1] = { id = id, name = name, prof = prof, skill = skill, price = price, makes = teaches,
                          makesPrice = made and FF:PriceOf(made) or nil }
      end
    end
  end
  table.sort(out, function(a, b)
    if a.price ~= b.price then return a.price < b.price end
    return a.name < b.name
  end)
  return out
end

function RF:Line(e)
  local text = FF:T("%s for %s (%s%s)"):format(e.name, FF:Money(e.price), FF:T(e.prof),
    e.skill and (" " .. e.skill) or "")
  if e.makesPrice then
    text = text .. " - " .. FF:T("%s sells for %s"):format(e.makes, FF:Money(e.makesPrice))
  end
  return text .. "."
end

-- /ff newrecipes
function RF:Command()
  if not self:Enabled() then FF:Print(FF:T("The unknown recipe finder is off (Settings, Features).")); return end
  if FF.HasPrices and not FF:HasPrices() then FF:Print(FF:T("Scan the auction house first.")); return end
  local list = self:Find()
  if #list == 0 then FF:Print(FF:T("No recipe in your latest scan that you can learn now.")); return end
  for i = 1, math.min(10, #list) do FF:Print(self:Line(list[i])) end
  if #list > 10 then FF:Print(FF:T("... and %d more."):format(#list - 10)) end
end

-- one note per session at the auction house
function RF:Note()
  if not self:Enabled() or self.noted then return nil end
  local list = self:Find()
  if #list == 0 then return nil end
  self.noted = true
  local text = FF:T("%d recipe(s) you can learn are in your latest scan, from %s (/ff newrecipes)."):format(#list, FF:Money(list[1].price))
  FF:Print(text)
  return text
end

pcall(FF.On, FF, "AUCTION_HOUSE_SHOW", function() if FlipForeverDB then pcall(RF.Note, RF) end end)
