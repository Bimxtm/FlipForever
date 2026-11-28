-- FlipForever resurrect helper (switch resurrectHelper), part of the combat helper.
-- After a wipe, out of combat, a small list shows the dead group members with your resurrection
-- spell (Resurrection, Redemption, Ancestral Spirit; druids: Rebirth). Click a name to resurrect
-- that player. The rows are Blizzard's secure action buttons: you click, the addon never casts on
-- its own. Players already being resurrected are marked; the list hides in fights.
-- Original (vanilla) game spells only.
local FF = FlipForever
local R = {}
FF.Resurrect = R

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

local function on(key) return FlipForeverDB ~= nil and FlipForeverDB.settings[key] ~= false end

R.SPELLS = { PRIEST = "Resurrection", PALADIN = "Redemption", SHAMAN = "Ancestral Spirit", DRUID = "Rebirth" }
R.ROWS = 8

local function L(s) return FF.Spells and FF.Spells:Local(s) or s end

function R:Class() return select(2, UnitClass("player")) end
function R:Enabled() return on("resurrectHelper") end

-- your resurrection spell (English name), or nil
function R:Spell()
  local s = self.SPELLS[self:Class() or ""]
  local known = FF.Advisor and FF.Advisor:KnownSpells() or {}
  return s and known[s] and s or nil
end

function R:Units()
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

-- the dead: { { unit=, name=, ghost=, coming= }, ... } (nothing while you are dead yourself)
function R:Dead()
  if not self:Enabled() or not self:Spell() then return {} end
  if UnitIsDeadOrGhost and plain(UnitIsDeadOrGhost("player")) then return {} end
  local out = {}
  for _, u in ipairs(self:Units()) do
    local online = not (UnitIsConnected and plain(UnitIsConnected(u)) == false)
    if online and UnitIsDeadOrGhost and plain(UnitIsDeadOrGhost(u)) then
      local ghost = UnitIsGhost and plain(UnitIsGhost(u)) or false
      local coming = UnitHasIncomingResurrection and plain(UnitHasIncomingResurrection(u)) or false
      out[#out + 1] = { unit = u, name = plain(UnitName(u)) or u, ghost = ghost and true or false, coming = coming and true or false }
    end
  end
  -- not yet released and nobody resurrecting them first
  table.sort(out, function(a, b)
    if a.coming ~= b.coming then return not a.coming end
    if a.ghost ~= b.ghost then return not a.ghost end
    return a.name < b.name
  end)
  return out
end

function R:Label(d)
  local extra = d.coming and FF:T(" (being resurrected)") or (d.ghost and FF:T(" (released - at their body)") or "")
  return ("%s - %s%s"):format(d.name, L(self:Spell() or ""), extra)
end

-- Frame -------------------------------------------------------------------------------------------
local frame, rows, queued

local function create()
  frame = CreateFrame("Frame", "FlipForeverResFrame", UIParent)
  frame:SetSize(220, 18)
  local pos = FlipForeverDB.settings.resurrectPos
  if pos then frame:SetPoint(pos[1], UIParent, pos[2], pos[3], pos[4]) else frame:SetPoint("LEFT", UIParent, "LEFT", 260, -120) end
  frame:SetMovable(true)
  local title = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
  title:SetPoint("TOPLEFT", 0, 0)
  title:SetText(FF:T("Dead group members - click to resurrect"))
  rows = {}
  for i = 1, R.ROWS do
    local b = CreateFrame("Button", "FlipForeverResRow" .. i, frame, "SecureActionButtonTemplate")
    b:SetSize(220, 16)
    b:SetPoint("TOPLEFT", 0, -i * 18)
    b:RegisterForClicks("AnyUp")
    b.bg = b:CreateTexture(nil, "BACKGROUND")
    b.bg:SetAllPoints()
    b.bg:SetColorTexture(0.35, 0.3, 0.1, 0.6)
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
      FlipForeverDB.settings.resurrectPos = { point, relPoint, x, y }
    end)
    b:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:AddLine("FlipForever resurrect helper")
      GameTooltip:AddLine(FF:T("Click to resurrect this player. Shift + right-drag to move."), 1, 1, 1, true)
      GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    b:Hide()
    rows[i] = b
  end
end

-- rebuild the list (out of combat only: the rows are secure buttons)
function R:Apply()
  queued = false
  if InCombatLockdown() then return end
  local list = self:Dead()
  if #list == 0 then
    if frame then frame:Hide() end
    return
  end
  if not frame then create() end
  local spell = L(self:Spell())
  for i, b in ipairs(rows) do
    local d = list[i]
    if d then
      b:SetAttribute("type1", "spell")
      b:SetAttribute("spell1", spell)
      b:SetAttribute("unit", d.unit)
      b.text:SetText(self:Label(d))
      b:SetAlpha((d.coming or d.ghost) and 0.5 or 1)
      b:Show()
    else
      b:SetAttribute("type1", nil)
      b:SetAttribute("spell1", nil)
      b:SetAttribute("unit", nil)
      b:Hide()
    end
  end
  frame:SetHeight((math.min(#list, R.ROWS) + 1) * 18)
  frame:Show()
end

function R:Queue()
  if queued or not FlipForeverDB then return end
  queued = true
  if C_Timer and C_Timer.After then C_Timer.After(0.5, function() R:Apply() end) else self:Apply() end
end

FF:On("PLAYER_REGEN_DISABLED", function() if frame then frame:Hide() end end)
FF:On("PLAYER_REGEN_ENABLED", function() if FlipForeverDB then R:Queue() end end)
pcall(FF.On, FF, "UNIT_HEALTH", function(unit)
  if type(unit) == "string" and (unit:find("^party") or unit:find("^raid")) then R:Queue() end
end)
for _, ev in ipairs({ "GROUP_ROSTER_UPDATE", "PARTY_MEMBERS_CHANGED", "PLAYER_ALIVE", "PLAYER_UNGHOST",
                      "INCOMING_RESURRECT_CHANGED", "SPELLS_CHANGED" }) do
  pcall(FF.On, FF, ev, function() R:Queue() end)
end
