-- FlipForever first aid helper (switch firstAidHelper).
-- After a fight with low health a Bandage button uses the best bandage in your bags for your First Aid
-- skill (Blizzard's secure item button: you click, out of combat only), unless you are already eating
-- or recently bandaged. /ff firstaid names the bandage to make for skill-ups and the cloth it takes to
-- reach the next new bandage or your skill cap.
local FF = FlipForever
local A = {}
FF.FirstAid = A

A.LOW_HEALTH = 0.6
A.RECENTLY_BANDAGED = 11196
A.FOOD_BUFF = { [433] = true, [434] = true, [435] = true, [1127] = true, [1129] = true, [1131] = true,
                [2639] = true, [6410] = true, [7737] = true, [24005] = true, [25660] = true }
-- { bandage itemID, skill to use, skill to learn, skill it turns grey, cloth itemID, cloth per bandage, name }
A.BANDAGES = {
  { 1251, 1, 1, 50, 2589, 1, "Linen Bandage" },
  { 2581, 20, 40, 80, 2589, 2, "Heavy Linen Bandage" },
  { 3530, 50, 80, 115, 2592, 1, "Wool Bandage" },
  { 3531, 75, 115, 150, 2592, 2, "Heavy Wool Bandage" },
  { 6450, 100, 150, 180, 4306, 1, "Silk Bandage" },
  { 6451, 125, 180, 210, 4306, 2, "Heavy Silk Bandage" },
  { 8544, 150, 210, 240, 4338, 1, "Mageweave Bandage" },
  { 8545, 175, 240, 260, 4338, 2, "Heavy Mageweave Bandage" },
  { 14529, 200, 260, 290, 14047, 1, "Runecloth Bandage" },
  { 14530, 225, 290, 320, 14047, 2, "Heavy Runecloth Bandage" },
}
A.CLOTH = { [2589] = "Linen Cloth", [2592] = "Wool Cloth", [4306] = "Silk Cloth", [4338] = "Mageweave Cloth", [14047] = "Runecloth" }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function A:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.firstAidHelper ~= false end

-- First Aid skill: rank, max (nil when not learned)
function A:Skill()
  if not GetNumSkillLines or not GetSkillLineInfo then return nil end
  local want = (_G and _G.PROFESSIONS_FIRST_AID) or "First Aid"
  for i = 1, tonumber(plain(GetNumSkillLines())) or 0 do
    local name, header, _, rank, _, _, max = GetSkillLineInfo(i)
    name = plain(name)
    if name and not plain(header) and (name == want or name == "First Aid") then
      return tonumber(plain(rank)) or 0, tonumber(plain(max)) or 0
    end
  end
  return nil
end

-- the best bandage in your bags you can use -> itemID, count
function A:Best(rank)
  if not GetItemCount then return nil, 0 end
  rank = rank or self:Skill() or 0
  for i = #self.BANDAGES, 1, -1 do
    local b = self.BANDAGES[i]
    if b[2] <= rank then
      local n = tonumber(plain(GetItemCount(b[1]))) or 0
      if n > 0 then return b[1], n end
    end
  end
  return nil, 0
end

local function hasAura(ids, filter)
  if C_UnitAuras and C_UnitAuras.GetPlayerAuraBySpellID then
    for id in pairs(ids) do
      if C_UnitAuras.GetPlayerAuraBySpellID(id) then return true end
    end
    return false
  end
  local get = filter == "HARMFUL" and UnitDebuff or UnitBuff
  if not get then return false end
  for i = 1, 40 do
    local name, _, _, _, _, _, _, _, _, spell = get("player", i)
    if not name then break end
    if ids[tonumber(plain(spell)) or 0] then return true end
  end
  return false
end

function A:Low()
  local cur = tonumber(plain(UnitHealth and UnitHealth("player")))
  local max = tonumber(plain(UnitHealthMax and UnitHealthMax("player")))
  return cur and max and max > 0 and cur / max < self.LOW_HEALTH or false
end

-- the bandage to offer now, or nil
function A:Pick()
  if not self:Enabled() or not self:Low() then return nil end
  if hasAura({ [self.RECENTLY_BANDAGED] = true }, "HARMFUL") or hasAura(self.FOOD_BUFF, "HELPFUL") then return nil end
  return (self:Best())
end

-- the button ----------------------------------------------------------------------------------------
local button
local function build()
  if button or not CreateFrame then return end
  button = CreateFrame("Button", "FlipForeverBandage", UIParent, "SecureActionButtonTemplate,UIPanelButtonTemplate")
  button:SetSize(90, 22)
  button:SetPoint("BOTTOM", UIParent, "BOTTOM", 0, 228)
  if button.RegisterForClicks then button:RegisterForClicks("AnyUp", "AnyDown") end
  button:SetText(FF:T("Bandage"))
  button:Hide()
end

function A:Offer()
  if InCombatLockdown and InCombatLockdown() then return nil end
  local id = self:Pick()
  if not id then
    if button then button:Hide() end
    return nil
  end
  build()
  if button then
    button:SetAttribute("type", "item")
    button:SetAttribute("item", (GetItemInfo and plain(GetItemInfo(id))) or ("item:" .. id))
    button:Show()
  end
  return id
end

-- skill-ups -----------------------------------------------------------------------------------------
-- the bandage to make at `rank` and the cloth to reach the next new bandage or the skill cap:
-- { bandage, cloth (itemID), clothName, crafts, need, target } or nil when nothing gives skill-ups
function A:Plan(rank, max)
  local best
  for _, b in ipairs(self.BANDAGES) do
    if b[3] <= rank and rank < b[4] then best = b end
  end
  if not best or rank >= max then return nil end
  local target = math.min(max, best[4])
  for _, b in ipairs(self.BANDAGES) do
    if b[3] > rank then target = math.min(target, b[3]); break end
  end
  local crafts = math.max(1, target - rank)
  return { bandage = best[7], cloth = best[5], clothName = self.CLOTH[best[5]], crafts = crafts,
           need = crafts * best[6], target = target }
end

-- /ff firstaid
function A:Command()
  if not self:Enabled() then FF:Print(FF:T("The first aid helper is off (Settings, Features).")); return end
  local rank, max = self:Skill()
  if not rank then FF:Print(FF:T("You have not learned First Aid yet (any First Aid trainer teaches it).")); return end
  local id, n = self:Best(rank)
  FF:Print(FF:T("First Aid %d/%d. Best bandage in your bags: %s"):format(rank, max,
    id and ((GetItemInfo and plain(GetItemInfo(id)) or ("item " .. id)) .. " x" .. n) or FF:T("none")))
  local p = self:Plan(rank, max)
  if not p then
    if max > 0 and rank >= max then FF:Print(FF:T("Skill cap reached: visit a First Aid trainer (or the next manual) to raise it.")) end
    return
  end
  local have = GetItemCount and tonumber(plain(GetItemCount(p.cloth))) or 0
  FF:Print(FF:T("Make %s to %d: about %d crafts, at least %d %s (you carry %d)."):format(
    p.bandage, p.target, p.crafts, p.need, FF:T(p.clothName), have))
end

FF:On("PLAYER_REGEN_DISABLED", function() if button then button:Hide() end end)
FF:On("PLAYER_REGEN_ENABLED", function() if FlipForeverDB then pcall(A.Offer, A) end end)
pcall(FF.On, FF, "UNIT_HEALTH", function(unit)
  if unit == "player" and button and button:IsShown() and not (InCombatLockdown and InCombatLockdown()) and not A:Low() then
    button:Hide()
  end
end)
