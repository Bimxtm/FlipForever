-- FlipForever quest reward picker (switch questRewardPicker).
-- At quest turn-in with a choice of rewards, the reward that is the biggest upgrade for your build
-- and the one worth most (your scanned auction price, else the vendor price) are marked.
-- You still pick the reward yourself.
local FF = FlipForever
local Q = {}
FF.QuestReward = Q

function Q:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.questRewardPicker ~= false end

-- the value of one choice (price of the stack), and its upgrade gain in percent (nil when none)
function Q:Rate(itemID, count)
  local price = FF:PriceOf(itemID)
  local source = "auction"
  if not price or price <= 0 then
    price = FF.VendorPrice and FF:VendorPrice(itemID) or 0
    source = "vendor"
  end
  local up = FF.Tooltip and FF.Tooltip.Upgrade and FF.Tooltip:Upgrade(itemID)
  local gain, text
  if up then
    text = up[2]
    gain = tonumber(tostring(text):match("([%d%.]+)%%")) or 0
  end
  return (price or 0) * (count or 1), source, gain, text
end

-- choices = { { id = itemID, count = n }, ... } -> best upgrade index, best value index, rated list
function Q:Pick(choices)
  local bestUp, bestVal, upGain, topValue = nil, nil, -1, 0
  local rated = {}
  for i, c in ipairs(choices) do
    local value, source, gain, text = self:Rate(c.id, c.count)
    rated[i] = { value = value, source = source, gain = gain, text = text }
    if gain and gain > upGain then bestUp, upGain = i, gain end
    if value > topValue then bestVal, topValue = i, value end
  end
  return bestUp, bestVal, rated
end

-- the reward button for choice i (original and newer quest frames), or nil
local function rewardButton(i)
  local b = _G["QuestRewardItem" .. i] or _G["QuestInfoRewardsFrameQuestInfoItem" .. i] or _G["QuestInfoItem" .. i]
  if b and b.IsShown and b:IsShown() then return b end
  return nil
end

Q.labels = {} -- reward button -> our mark
local function mark(i, text)
  local b = rewardButton(i)
  if not b then return false end
  local label = Q.labels[b]
  if not label then
    label = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    label:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", -2, 2)
    Q.labels[b] = label
  end
  label:SetText(text)
  label:Show()
  return true
end

function Q:OnComplete()
  for _, label in pairs(Q.labels) do label:Hide() end
  if not self:Enabled() or not GetNumQuestChoices or not GetQuestItemLink then return nil end
  local n = GetNumQuestChoices() or 0
  if n < 2 then return nil end
  local choices = {}
  for i = 1, n do
    local link = GetQuestItemLink("choice", i)
    local _, _, count = GetQuestItemInfo and GetQuestItemInfo("choice", i)
    choices[i] = { id = type(link) == "string" and tonumber(link:match("item:(%d+)")) or 0, count = count or 1, link = link }
  end
  local up, val, rated = self:Pick(choices)
  local marks = {}
  if up then marks[up] = FF:T("|cff33ff99Upgrade|r") end
  if val then marks[val] = marks[val] and (marks[val] .. " " .. FF:T("|cffffd100Best value|r")) or FF:T("|cffffd100Best value|r") end
  local lines = {}
  for i, text in pairs(marks) do
    if not mark(i, text) then
      local r = rated[i]
      local extra = (i == up) and (" " .. tostring(r.text)) or ""
      lines[#lines + 1] = ("%s: %s%s (%s)"):format(tostring(choices[i].link), text, extra, FF:Money(r.value))
    end
  end
  for _, l in ipairs(lines) do FF:Print(l) end
  return up, val
end

-- the reward frame fills on the same event: look a moment later
pcall(FF.On, FF, "QUEST_COMPLETE", function()
  if C_Timer and C_Timer.After then C_Timer.After(0.1, function() pcall(Q.OnComplete, Q) end) else pcall(Q.OnComplete, Q) end
end)
