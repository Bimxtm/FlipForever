-- FlipForever bag and bank space record (for the app's bag and bank space overview, app setting
-- space_overview). Keeps each character's free and total bag slots, bank slots from the last bank
-- visit, and how many slots each item takes, so the app can show who is running out of room and
-- which items take the most space for their value.
local FF = FlipForever
local S = {}
FF.Space = S

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

local function api()
  local C = C_Container
  if C and C.GetContainerNumSlots and C.GetContainerItemInfo then
    return C.GetContainerNumSlots, function(b, s)
      local info = C.GetContainerItemInfo(b, s)
      if not info then return nil end
      return plain(info.itemID), plain(info.stackCount)
    end
  end
  if GetContainerNumSlots and GetContainerItemID then
    return GetContainerNumSlots, function(b, s)
      local _, count = GetContainerItemInfo and GetContainerItemInfo(b, s)
      return plain(GetContainerItemID(b, s)), plain(count)
    end
  end
  return nil
end

-- read containers -> { free, total, slots = { [itemID] = slots used }, counts = { [itemID] = items } } or nil
function S:Read(list)
  local numSlots, itemAt = api()
  if not numSlots then return nil end
  local out = { free = 0, total = 0, slots = {}, counts = {} }
  for _, bag in ipairs(list) do
    local ok, n = pcall(numSlots, bag)
    n = ok and tonumber(plain(n)) or 0
    for slot = 1, n do
      out.total = out.total + 1
      local okI, id, count = pcall(itemAt, bag, slot)
      id = okI and tonumber(id)
      if id then
        out.slots[id] = (out.slots[id] or 0) + 1
        out.counts[id] = (out.counts[id] or 0) + (tonumber(count) or 1)
      else
        out.free = out.free + 1
      end
    end
  end
  return out
end

local function store()
  if not FF.Advisor or not FF.Advisor.CharStore then return nil end
  local cs = FF.Advisor:CharStore()
  cs.space = cs.space or {}
  return cs.space
end

function S:ReadBags()
  local list = {}
  for b = 0, (NUM_BAG_SLOTS or 4) do list[#list + 1] = b end
  local got, st = self:Read(list), store()
  if got and st then got.t = time(); st.bags = got end
  return got
end

function S:ReadBank()
  local list = { BANK_CONTAINER or -1 }
  local first = (NUM_BAG_SLOTS or 4) + 1
  for b = first, first + (NUM_BANKBAGSLOTS or 6) - 1 do list[#list + 1] = b end
  local got, st = self:Read(list), store()
  if got and st and got.total > 0 then got.t = time(); st.bank = got end
  return got
end

local bankOpen = false
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function() pcall(S.ReadBags, S) end)
pcall(FF.On, FF, "BAG_UPDATE_DELAYED", function()
  pcall(S.ReadBags, S)
  if bankOpen then pcall(S.ReadBank, S) end
end)
pcall(FF.On, FF, "BANKFRAME_OPENED", function() bankOpen = true; pcall(S.ReadBank, S) end)
pcall(FF.On, FF, "PLAYERBANKSLOTS_CHANGED", function() if bankOpen then pcall(S.ReadBank, S) end end)
pcall(FF.On, FF, "BANKFRAME_CLOSED", function() bankOpen = false end)
