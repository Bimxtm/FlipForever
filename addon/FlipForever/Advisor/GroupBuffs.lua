-- FlipForever group buffs (switch groupBuffs), part of the combat helper.
-- Out of combat, a small list shows the group members who are missing a buff you can give
-- (Power Word: Fortitude, Mark of the Wild, Arcane Intellect, a Blessing). Click a name to buff
-- that player. The rows are Blizzard's secure action buttons: you click, the addon never casts on
-- its own. The list hides when a fight starts and comes back after it.
-- Original (vanilla) game spells only.
local FF = FlipForever
local B = {}
FF.GroupBuffs = B

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

local function on(key) return FlipForeverDB ~= nil and FlipForeverDB.settings[key] ~= false end

-- per class: the buff to give and the buffs that already count (the group version too)
B.BUFFS = {
  PRIEST = { give = "Power Word: Fortitude", counts = { "Power Word: Fortitude", "Prayer of Fortitude" } },
  DRUID  = { give = "Mark of the Wild", counts = { "Mark of the Wild", "Gift of the Wild" } },
  MAGE   = { give = "Arcane Intellect", counts = { "Arcane Intellect", "Arcane Brilliance" },
             skip = { WARRIOR = true, ROGUE = true } },  -- no mana, no use
}
-- paladins: Kings when you know it, else Wisdom for mana users and Might for warriors and rogues;
-- any Blessing already on a player counts (another paladin's choice is kept)
B.NO_MANA = { WARRIOR = true, ROGUE = true }
B.ROWS = 8

function B:Class() return select(2, UnitClass("player")) end
function B:Enabled() return on("groupBuffs") end

-- the other group members (party1-4, or the raid)
function B:Units()
  local list = {}
  if IsInRaid and IsInRaid() then
    for i = 1, 40 do
      local u = "raid" .. i
      if UnitExists(u) and not UnitIsUnit(u, "player") then list[#list + 1] = u end
    end
  else
    for i = 1, 4 do local u = "party" .. i if UnitExists(u) then list[#list + 1] = u end end
  end
  return list
end

-- the buff names on a unit, or nil when the game keeps them hidden right now
function B:BuffNames(u)
  local names = {}
  for i = 1, 40 do
    local ok, raw
    if C_UnitAuras and C_UnitAuras.GetAuraDataByIndex then
      ok, raw = pcall(C_UnitAuras.GetAuraDataByIndex, u, i, "HELPFUL")
      if ok and raw ~= nil and issecretvalue and issecretvalue(raw) then return nil end
      if ok and raw then raw = raw.name end
    elseif UnitBuff then
      ok, raw = pcall(UnitBuff, u, i)
    else
      ok = true
    end
    if not ok then return nil end
    if raw == nil then break end
    local name = plain(raw)
    if not name then return nil end
    names[#names + 1] = name
  end
  return names
end

local function L(s) return FF.Spells and FF.Spells:Local(s) or s end

local function has(names, spell)
  local loc = L(spell)
  for _, n in ipairs(names) do if n == loc or n == spell then return true end end
  return false
end

-- the buff (English name) this unit should get from you, or nil
function B:SpellFor(u, names, known)
  local cls = self:Class()
  local _, theirs = UnitClass(u)
  if cls == "PALADIN" then
    local bless = L("Blessing of")
    for _, n in ipairs(names) do
      if n:find(bless, 1, true) or n:find("Blessing of", 1, true) then return nil end
    end
    if known["Blessing of Kings"] then return "Blessing of Kings" end
    local pick = B.NO_MANA[theirs or ""] and "Blessing of Might" or "Blessing of Wisdom"
    if known[pick] then return pick end
    return known["Blessing of Might"] and "Blessing of Might" or nil
  end
  local b = self.BUFFS[cls or ""]
  if not b or not known[b.give] then return nil end
  if b.skip and b.skip[theirs or ""] then return nil end
  for _, s in ipairs(b.counts) do if has(names, s) then return nil end end
  return b.give
end

-- who is missing a buff: { { unit=, name=, spell= }, ... }
function B:Missing()
  if not self:Enabled() then return {} end
  local known = FF.Advisor and FF.Advisor:KnownSpells() or {}
  local out = {}
  for _, u in ipairs(self:Units()) do
    local alive = not (UnitIsDeadOrGhost and plain(UnitIsDeadOrGhost(u)))
    local online = not (UnitIsConnected and plain(UnitIsConnected(u)) == false)
    if alive and online then
      local names = self:BuffNames(u)
      local spell = names and self:SpellFor(u, names, known)
      if spell then out[#out + 1] = { unit = u, name = plain(UnitName(u)) or u, spell = spell } end
    end
  end
  return out
end

-- Frame -------------------------------------------------------------------------------------------
local frame, rows, title, pending, queued

local function create()
  frame = CreateFrame("Frame", "FlipForeverBuffFrame", UIParent)
  frame:SetSize(190, 18)
  local pos = FlipForeverDB.settings.groupBuffPos
  if pos then frame:SetPoint(pos[1], UIParent, pos[2], pos[3], pos[4]) else frame:SetPoint("LEFT", UIParent, "LEFT", 260, 200) end
  frame:SetMovable(true)
  title = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
  title:SetPoint("TOPLEFT", 0, 0)
  title:SetText(FF:T("Missing buffs - click to buff"))
  rows = {}
  for i = 1, B.ROWS do
    local b = CreateFrame("Button", "FlipForeverBuffRow" .. i, frame, "SecureActionButtonTemplate")
    b:SetSize(190, 16)
    b:SetPoint("TOPLEFT", 0, -i * 18)
    b:RegisterForClicks("AnyUp")
    b.bg = b:CreateTexture(nil, "BACKGROUND")
    b.bg:SetAllPoints()
    b.bg:SetColorTexture(0.1, 0.2, 0.4, 0.6)
    b.text = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    b.text:SetPoint("LEFT", 4, 0)
    b:SetScript("OnMouseDown", function(_, mouse)
      if mouse == "RightButton" and IsShiftKeyDown() and not InCombatLockdown() then frame.moving = true frame:StartMoving() end
    end)
    b:SetScript("OnMouseUp", function()
      if not frame.moving or InCombatLockdown() then return end
      frame.moving = false
      frame:StopMovingOrSizing()
      local point, _, relPoint, x, y = frame:GetPoint()
      FlipForeverDB.settings.groupBuffPos = { point, relPoint, x, y }
    end)
    b:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:AddLine("FlipForever group buffs")
      GameTooltip:AddLine(FF:T("Click to cast the buff on this player. Shift + right-drag to move."), 1, 1, 1, true)
      GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    b:Hide()
    rows[i] = b
  end
end

-- rebuild the list (out of combat only: the rows are secure buttons)
function B:Apply()
  queued = false
  if InCombatLockdown() then pending = true return end
  pending = false
  local list = self:Missing()
  if #list == 0 then
    if frame then frame:Hide() end
    return
  end
  if not frame then create() end
  for i, b in ipairs(rows) do
    local m = list[i]
    if m then
      b:SetAttribute("type1", "spell")
      b:SetAttribute("spell1", L(m.spell))
      b:SetAttribute("unit", m.unit)
      b.text:SetText(("%s - %s"):format(m.name, L(m.spell)))
      local inRange = true
      if UnitInRange then
        local ok, r, checked = pcall(UnitInRange, m.unit)
        if ok and plain(checked) and plain(r) == false then inRange = false end
      end
      b:SetAlpha(inRange and 1 or 0.45)
      b:Show()
    else
      b:SetAttribute("type1", nil)
      b:SetAttribute("spell1", nil)
      b:SetAttribute("unit", nil)
      b:Hide()
    end
  end
  frame:SetHeight((math.min(#list, B.ROWS) + 1) * 18)
  frame:Show()
end

-- many aura changes come at once: rebuild once, half a second later
function B:Queue()
  if queued or not FlipForeverDB then return end
  queued = true
  if C_Timer and C_Timer.After then C_Timer.After(0.5, function() B:Apply() end) else self:Apply() end
end

-- a fight starts: the event comes just before the lock, so the list can still be hidden
FF:On("PLAYER_REGEN_DISABLED", function() if frame then frame:Hide() end end)
FF:On("PLAYER_REGEN_ENABLED", function() if FlipForeverDB then B:Queue() end end)
pcall(FF.On, FF, "UNIT_AURA", function(unit)
  if type(unit) == "string" and (unit:find("^party") or unit:find("^raid")) then B:Queue() end
end)
for _, ev in ipairs({ "GROUP_ROSTER_UPDATE", "PARTY_MEMBERS_CHANGED", "SPELLS_CHANGED", "PLAYER_LEVEL_UP" }) do
  pcall(FF.On, FF, ev, function() B:Queue() end)
end
FF:On("PLAYER_LOGIN", function() C_Timer.After(4, function() B:Apply() end) end)
