-- FlipForever leftover quest items (switch leftoverQuestItems).
-- Quest items in your bags that no quest in your log needs any more (the quest was handed in or
-- abandoned), with their vendor value, so you can sell or delete them. Items that start a quest are
-- kept out. /ff leftovers lists them; after a quest leaves your log the new ones are named once, and
-- merchants remind you of the ones they buy.
local FF = FlipForever
local LO = {}
FF.Leftovers = LO

LO.QUEST_CLASS = 12

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function LO:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.leftoverQuestItems ~= false end

-- the objective texts of every quest in your log, joined (lower case)
function LO:Needed()
  local parts = {}
  local log = FF.QuestHelper and FF.QuestHelper.Log and FF.QuestHelper:Log() or {}
  for _, q in ipairs(log) do
    for _, o in ipairs(q.objectives or {}) do parts[#parts + 1] = (o.text or ""):lower() end
  end
  return table.concat(parts, "\n"), #log
end

-- leftover quest items in your bags: { id, name, count, sell (copper each) }
function LO:Find()
  local out = {}
  local C = C_Container
  if not (C and C.GetContainerNumSlots and C.GetContainerItemInfo and GetItemInfoInstant) then return out end
  local needed = self:Needed()
  local seen = {}
  for bag = 0, (NUM_BAG_SLOTS or 4) do
    local okN, slots = pcall(C.GetContainerNumSlots, bag)
    for slot = 1, (okN and tonumber(plain(slots)) or 0) do
      local okI, info = pcall(C.GetContainerItemInfo, bag, slot)
      local id = okI and info and tonumber(plain(info.itemID))
      if id then
        local _, _, _, _, _, classID = GetItemInfoInstant(id)
        if plain(classID) == self.QUEST_CLASS then
          -- quest state of this bag slot, where the client tells it
          local active, starts = false, false
          if C.GetContainerItemQuestInfo then
            local okQ, q = pcall(C.GetContainerItemQuestInfo, bag, slot)
            if okQ and type(q) == "table" then
              active = plain(q.isActive) and true or false
              starts = (plain(q.questID) and not active) and true or false
            end
          end
          local name, _, _, _, _, _, _, _, _, _, sell = GetItemInfo(id)
          name = plain(name) or FF:ItemName(id)
          local inLog = name and needed:find(tostring(name):lower(), 1, true)
          if not active and not starts and not inLog then
            local e = seen[id]
            if not e then
              e = { id = id, name = name, count = 0, sell = tonumber(plain(sell)) or 0 }
              seen[id] = e
              out[#out + 1] = e
            end
            e.count = e.count + (tonumber(plain(info.stackCount)) or 1)
          end
        end
      end
    end
  end
  table.sort(out, function(a, b)
    if a.sell * a.count ~= b.sell * b.count then return a.sell * a.count > b.sell * b.count end
    return a.name < b.name
  end)
  return out
end

local function describe(e)
  local value = e.sell > 0 and FF:T("sells for %s"):format(FF:Money(e.sell * e.count)) or FF:T("no vendor value, delete it")
  return ("%s%s (%s)"):format(e.name, e.count > 1 and (" x" .. e.count) or "", value)
end

-- /ff leftovers
function LO:Command()
  if not self:Enabled() then FF:Print(FF:T("Leftover quest items are off (Settings, Features).")); return nil end
  local list = self:Find()
  if #list == 0 then FF:Print(FF:T("No leftover quest items in your bags.")); return list end
  FF:Print(FF:T("Quest items no quest in your log needs:"))
  for _, e in ipairs(list) do FF:Print("  " .. describe(e)) end
  return list
end

-- after a quest leaves the log: name the new leftovers once
LO.told = {}
function LO:Check()
  if not self:Enabled() then return nil end
  local new = {}
  for _, e in ipairs(self:Find()) do
    if not self.told[e.id] then
      self.told[e.id] = true
      new[#new + 1] = describe(e)
    end
  end
  if #new == 0 then return nil end
  local text = FF:T("Leftover quest items: %s"):format(table.concat(new, ", "))
  FF:Print(text)
  return text
end

-- at a merchant: the leftovers it buys
function LO:AtMerchant()
  if not self:Enabled() then return nil end
  local sell, total = {}, 0
  for _, e in ipairs(self:Find()) do
    if e.sell > 0 then
      sell[#sell + 1] = e.name
      total = total + e.sell * e.count
    end
  end
  if #sell == 0 then return nil end
  local text = FF:T("Leftover quest items to sell here (%s): %s"):format(FF:Money(total), table.concat(sell, ", "))
  FF:Print(text)
  return text
end

-- remember what is in the log now, so items of finished quests are named after hand-in only
local pending = false
local function later()
  if pending then return end
  pending = true
  local run = function() pending = false; pcall(LO.Check, LO) end
  if C_Timer and C_Timer.After then C_Timer.After(2, run) else run() end
end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function()
  -- items already left over at login are not news; /ff leftovers lists them
  if not LO:Enabled() then return end
  local ok, list = pcall(LO.Find, LO)
  for _, e in ipairs(ok and list or {}) do LO.told[e.id] = true end
end)
pcall(FF.On, FF, "QUEST_TURNED_IN", later)
pcall(FF.On, FF, "QUEST_REMOVED", later)
pcall(FF.On, FF, "MERCHANT_SHOW", function() pcall(LO.AtMerchant, LO) end)
