-- FlipForever loot roll values (switch lootRollValues).
-- On a Need/Greed roll, the roll window shows what the item is worth (your scanned auction price,
-- else the vendor price) and whether it is an upgrade for your build, so you can choose quickly.
-- You still click Need, Greed or Pass yourself.
local FF = FlipForever
local R = {}
FF.LootRoll = R

function R:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.lootRollValues ~= false end

-- the text for an item: "Worth 1g 20s (auction) | Upgrade for you: +12% Chest"
function R:Text(itemID)
  if not itemID then return nil end
  local parts = {}
  local price = FF:PriceOf(itemID)
  if price and price > 0 then
    parts[#parts + 1] = FF:T("Worth %s (auction)"):format(FF:Money(price))
  else
    local v = FF.VendorPrice and FF:VendorPrice(itemID)
    parts[#parts + 1] = (v and v > 0) and FF:T("Worth %s (vendor)"):format(FF:Money(v)) or FF:T("No price known")
  end
  local up = FF.Tooltip and FF.Tooltip.Upgrade and FF.Tooltip:Upgrade(itemID)
  if up then
    parts[#parts + 1] = FF:T("|cff33ff99Upgrade for you|r: %s"):format(up[2])
  else
    parts[#parts + 1] = FF:T("not an upgrade for you")
  end
  return table.concat(parts, " | ")
end

-- the roll window showing this roll, or nil
R.labels = {} -- roll window -> our value line
local function rollFrame(rollID)
  for i = 1, 4 do
    local f = _G["GroupLootFrame" .. i]
    if f and f.IsShown and f:IsShown() and f.rollID == rollID then return f end
  end
  return nil
end

function R:OnRoll(rollID)
  if not self:Enabled() or not GetLootRollItemLink then return nil end
  local link = GetLootRollItemLink(rollID)
  local id = type(link) == "string" and tonumber(link:match("item:(%d+)"))
  local text = self:Text(id)
  if not text then return nil end
  local f = rollFrame(rollID)
  if f then
    local label = R.labels[f]
    if not label then
      label = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      label:SetPoint("TOP", f, "BOTTOM", 0, -2)
      R.labels[f] = label
    end
    label:SetText(text)
    label:Show()
  else
    FF:Print(("%s: %s"):format(link, text))
  end
  return text
end

-- the roll window opens on the same event: look a moment later
pcall(FF.On, FF, "START_LOOT_ROLL", function(rollID)
  if C_Timer and C_Timer.After then C_Timer.After(0.1, function() pcall(R.OnRoll, R, rollID) end) else pcall(R.OnRoll, R, rollID) end
end)
