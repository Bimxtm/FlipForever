-- FlipForever healer helper, part of the combat helper (like its tank help).
-- For healing builds (Priest, Holy Paladin, Restoration Druid and Shaman, or "I'm the healer"):
-- your group with health bars; the one who needs healing most is marked with the heal that fits
-- (small, normal or big by how much health is missing, a size smaller when your mana is low).
-- Click a name to heal that player: left = normal heal, Shift + left = big heal, right = small
-- heal or heal over time, Ctrl + left / Alt + left = dispel. The rows are Blizzard's secure unit
-- buttons: you always choose who gets healed, the addon never picks a target or casts on its own.
-- Switches: healHelper (rows and heal advice), healDispel (dispel alerts), healWarnings (tank
-- low, enemies on you, low mana), healTips (overhealing and mana tips after a fight).
-- Original (vanilla) game spells only.
local FF = FlipForever
local H = {}
FF.Heal = H

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

local function on(key) return FlipForeverDB ~= nil and FlipForeverDB.settings[key] ~= false end

-- heals per class, best first; the first one you know is used
H.HEALS = {
  PRIEST  = { small = { "Renew", "Lesser Heal" }, normal = { "Heal", "Flash Heal", "Lesser Heal" },
              big = { "Greater Heal", "Heal", "Lesser Heal" } },
  PALADIN = { small = { "Flash of Light", "Holy Light" }, normal = { "Flash of Light", "Holy Light" },
              big = { "Holy Light" } },
  DRUID   = { small = { "Rejuvenation", "Healing Touch" }, normal = { "Regrowth", "Healing Touch", "Rejuvenation" },
              big = { "Healing Touch", "Regrowth" } },
  SHAMAN  = { small = { "Lesser Healing Wave", "Healing Wave" }, normal = { "Healing Wave" },
              big = { "Healing Wave" } },
}
-- dispels per class: Ctrl + click uses the first one you know, Alt + click the second
H.DISPELS = {
  PRIEST  = { { spells = { "Dispel Magic" }, types = { Magic = true } },
              { spells = { "Abolish Disease", "Cure Disease" }, types = { Disease = true } } },
  PALADIN = { { spells = { "Cleanse" }, types = { Magic = true, Poison = true, Disease = true } },
              { spells = { "Purify" }, types = { Poison = true, Disease = true } } },
  DRUID   = { { spells = { "Remove Curse" }, types = { Curse = true } },
              { spells = { "Abolish Poison", "Cure Poison" }, types = { Poison = true } } },
  SHAMAN  = { { spells = { "Cure Poison" }, types = { Poison = true } },
              { spells = { "Cure Disease" }, types = { Disease = true } } },
}
local HEAL_BUILDS = { holy = true, disc = true, resto = true }
H.CLICK = { small = "Right-click", normal = "Click", big = "Shift-click" }
H.TANK_LOW, H.MANA_LOW = 40, 20 -- percent

function H:Class() return select(2, UnitClass("player")) end

function H:IsHealer()
  local s = FlipForeverDB.settings
  if s.combatHealer ~= nil then return s.combatHealer end -- ticked/unticked yourself
  if not self.HEALS[self:Class() or ""] then return false end
  local AD = FF.Advisor
  local build = AD and AD:Build(AD:Player())
  if not build then return false end
  if build.role == "healer" then return true end
  for key in pairs(HEAL_BUILDS) do if (build.id or ""):find(key, 1, true) then return true end end
  return false
end

function H:Enabled() return on("healHelper") and FlipForeverDB.settings.combat == true and self:IsHealer() end

local function first(list, known)
  for _, s in ipairs(list or {}) do if known[s] then return s end end
  return nil
end

-- the spells on the click buttons: { small=, normal=, big=, dispel1=, dispel2= } (English names)
function H:Spells()
  local cls = self:Class()
  local known = FF.Advisor and FF.Advisor:KnownSpells() or {}
  local heals = self.HEALS[cls] or {}
  local out = { small = first(heals.small, known), normal = first(heals.normal, known), big = first(heals.big, known) }
  out.normal = out.normal or out.small or out.big
  out.small, out.big = out.small or out.normal, out.big or out.normal
  for i, d in ipairs(self.DISPELS[cls] or {}) do out["dispel" .. i] = first(d.spells, known) end
  return out
end

-- which heal size fits: by the missing share of health, a size smaller on low mana
function H:Size(missingPct, manaPct)
  local order = { "small", "normal", "big" }
  local i = missingPct >= 60 and 3 or (missingPct >= 30 and 2 or 1)
  if manaPct and manaPct < 30 and i > 1 then i = i - 1 end
  return order[i]
end

-- the group: player and party1-4 (rows); in a raid the whole raid counts for the advice
function H:Units()
  local list = { "player" }
  local raid = IsInRaid and IsInRaid()
  if raid then
    for i = 1, 40 do local u = "raid" .. i if UnitExists(u) and not UnitIsUnit(u, "player") then list[#list + 1] = u end end
  else
    for i = 1, 4 do local u = "party" .. i if UnitExists(u) then list[#list + 1] = u end end
  end
  return list
end

function H:Health(u)
  if not UnitExists(u) then return nil end
  if UnitIsDeadOrGhost and plain(UnitIsDeadOrGhost(u)) then return nil end
  if UnitIsConnected and plain(UnitIsConnected(u)) == false then return nil end
  local hp, max = tonumber(plain(UnitHealth(u))), tonumber(plain(UnitHealthMax(u)))
  if not hp or not max or max <= 0 then return nil end
  return hp, max, math.floor(hp / max * 100 + 0.5)
end

-- the one who needs healing most (lowest health share, at least 10% missing): unit, pct, missing
function H:Lowest()
  local best, bestPct, bestMissing
  for _, u in ipairs(self:Units()) do
    local hp, max, pct = self:Health(u)
    local inRange = true
    if UnitInRange and u ~= "player" then
      local ok, r, checked = pcall(UnitInRange, u)
      if ok and plain(checked) and plain(r) == false then inRange = false end
    end
    if hp and inRange and pct <= 90 and (not bestPct or pct < bestPct) then
      best, bestPct, bestMissing = u, pct, max - hp
    end
  end
  return best, bestPct, bestMissing
end

function H:ManaPct()
  local mana, max = tonumber(plain(UnitPower("player", 0))), tonumber(plain(UnitPowerMax("player", 0)))
  if not mana or not max or max <= 0 then return nil end
  return math.floor(mana / max * 100 + 0.5)
end

local function nameOf(u) return plain(UnitName(u)) or u end

-- advice line for the one who needs it most: "Thrall 45% - Click: Heal"
function H:Advice()
  local u, pct = self:Lowest()
  if not u then return nil end
  local size = self:Size(100 - pct, self:ManaPct())
  local spell = self:Spells()[size]
  if not spell then return nil end
  return FF:T("|cff55ff55Heal %s (%d%%)|r - %s: %s"):format(nameOf(u), pct, FF:T(self.CLICK[size]), spell), u, size
end

-- debuff types on a unit (classic UnitDebuff, or C_UnitAuras)
local function debuffTypes(u)
  local found = {}
  for i = 1, 16 do
    local name, kind
    if C_UnitAuras and C_UnitAuras.GetDebuffDataByIndex then
      local ok, a = pcall(C_UnitAuras.GetDebuffDataByIndex, u, i)
      if ok and a then name, kind = plain(a.name), plain(a.dispelName) end
    elseif UnitDebuff then
      local ok, n, _, _, t = pcall(UnitDebuff, u, i)
      if ok then name, kind = plain(n), plain(t) end
    end
    if not name then break end
    if kind then found[kind] = name end
  end
  return found
end

-- "Thrall has Poison (Deadly Poison) - Alt-click: Cure Poison"
function H:DispelAlert()
  if not on("healDispel") then return nil end
  local sp = self:Spells()
  for _, u in ipairs(self:Units()) do
    if self:Health(u) then
      local types = debuffTypes(u)
      for i, d in ipairs(self.DISPELS[self:Class()] or {}) do
        local spell = sp["dispel" .. i]
        if spell then
          for kind in pairs(d.types) do
            if types[kind] then
              return FF:T("|cffaa88ff%s has %s (%s)|r - %s: %s"):format(nameOf(u), FF:T(kind), types[kind],
                FF:T(i == 1 and "Ctrl-click" or "Alt-click"), spell)
            end
          end
        end
      end
    end
  end
  return nil
end

-- the tank: the role the game gives, else the friend your enemy target is attacking
function H:Tank()
  for _, u in ipairs(self:Units()) do
    if u ~= "player" and UnitGroupRolesAssigned and plain(UnitGroupRolesAssigned(u)) == "TANK" then return u end
  end
  if UnitExists("target") and UnitCanAttack("player", "target") and UnitExists("targettarget") then
    local ok, friend = pcall(UnitIsFriend, "player", "targettarget")
    local ok2, me = pcall(UnitIsUnit, "targettarget", "player")
    if ok and ok2 and plain(friend) and not plain(me) then return "targettarget" end
  end
  return nil
end

function H:Warnings()
  if not on("healWarnings") then return nil end
  local parts = {}
  local tank = self:Tank()
  if tank then
    local hp, _, pct = self:Health(tank)
    if hp and pct < self.TANK_LOW then parts[#parts + 1] = FF:T("|cffff5555Tank %s at %d%%!|r"):format(nameOf(tank), pct) end
  end
  if UnitThreatSituation then
    local ok, st = pcall(UnitThreatSituation, "player")
    st = ok and tonumber(plain(st)) or nil
    if st and st >= 2 then
      parts[#parts + 1] = self:Class() == "PRIEST" and FF:T("|cffff5555Enemies are on you - Fade or step back|r")
        or FF:T("|cffff5555Enemies are on you - step back to the tank|r")
    end
  end
  local mana = self:ManaPct()
  if mana and mana < self.MANA_LOW then parts[#parts + 1] = FF:T("|cff55aaffLow mana (%d%%)|r"):format(mana) end
  return #parts > 0 and table.concat(parts, "  ") or nil
end

-- the full line under the rows
function H:Hint()
  local parts = {}
  for _, s in ipairs({ self:Warnings() or false, self:DispelAlert() or false, (self:Advice()) or false }) do
    if s then parts[#parts + 1] = s end
  end
  return table.concat(parts, "  ")
end

-- the click spells on one secure unit button
function H:SetClicks(b, sp)
  local L = FF.Spells and function(s) return s and FF.Spells:Local(s) end or function(s) return s end
  b:SetAttribute("type1", "spell")
  b:SetAttribute("spell1", L(sp.normal))
  b:SetAttribute("shift-type1", "spell")
  b:SetAttribute("shift-spell1", L(sp.big))
  b:SetAttribute("type2", "spell")
  b:SetAttribute("spell2", L(sp.small))
  b:SetAttribute("ctrl-type1", sp.dispel1 and "spell" or nil)
  b:SetAttribute("ctrl-spell1", L(sp.dispel1))
  b:SetAttribute("alt-type1", sp.dispel2 and "spell" or nil)
  b:SetAttribute("alt-spell1", L(sp.dispel2))
end

-- Frame -------------------------------------------------------------------------------------------
local frame, rows, hint, pending
H.ROWS = 5

local function create()
  frame = CreateFrame("Frame", "FlipForeverHealFrame", UIParent)
  frame:SetSize(170, H.ROWS * 20 + 34)
  local pos = FlipForeverDB.settings.healPos
  if pos then frame:SetPoint(pos[1], UIParent, pos[2], pos[3], pos[4]) else frame:SetPoint("LEFT", UIParent, "LEFT", 260, 40) end
  frame:SetMovable(true)
  rows = {}
  for i = 1, H.ROWS do
    local b = CreateFrame("Button", "FlipForeverHealRow" .. i, frame, "SecureUnitButtonTemplate")
    b:SetSize(170, 18)
    b:SetPoint("TOPLEFT", 0, -(i - 1) * 20)
    b:RegisterForClicks("AnyUp")
    b:SetAttribute("unit", i == 1 and "player" or ("party" .. (i - 1)))
    b.bar = CreateFrame("StatusBar", nil, b)
    b.bar:SetAllPoints()
    b.bar:SetStatusBarTexture("Interface\\TargetingFrame\\UI-StatusBar")
    b.bar:SetMinMaxValues(0, 100)
    b.mark = b:CreateTexture(nil, "OVERLAY")
    b.mark:SetSize(14, 14)
    b.mark:SetPoint("RIGHT", b, "LEFT", -2, 0)
    b.mark:SetTexture("Interface\\TargetingFrame\\UI-RaidTargetingIcon_6")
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
      FlipForeverDB.settings.healPos = { point, relPoint, x, y }
    end)
    b:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:AddLine("FlipForever healer helper")
      local sp = H:Spells()
      GameTooltip:AddLine(("Click: %s   Shift-click: %s   Right-click: %s"):format(sp.normal or "-", sp.big or "-", sp.small or "-"), 1, 1, 1, true)
      if sp.dispel1 or sp.dispel2 then
        GameTooltip:AddLine(("Ctrl-click: %s   Alt-click: %s"):format(sp.dispel1 or "-", sp.dispel2 or "-"), 1, 1, 1, true)
      end
      GameTooltip:AddLine("You choose who gets healed. Shift + right-drag to move.", 0.7, 0.7, 0.7, true)
      GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    rows[i] = b
  end
  hint = frame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  hint:SetPoint("TOPLEFT", 0, -(H.ROWS * 20 + 2))
  hint:SetWidth(320)
  hint:SetJustifyH("LEFT")
  local since = 0
  frame:SetScript("OnUpdate", function(_, elapsed)
    since = since + (elapsed or 0)
    if since >= 0.25 then since = 0 pcall(H.Update, H) end
  end)
end

-- health bars, the mark on who needs it most and the line below (works in combat: nothing secure)
function H:Update()
  if not frame or not frame:IsShown() then return end
  local low = self:Lowest()
  for _, b in ipairs(rows) do
    local u = b:GetAttribute("unit")
    local hp, max, pct = self:Health(u)
    if UnitExists(u) then
      b:SetAlpha(1)
      local dead = UnitIsDeadOrGhost and plain(UnitIsDeadOrGhost(u))
      if pct then
        b.bar:SetMinMaxValues(0, 100)
        b.bar:SetValue(pct)
        b.bar:SetStatusBarColor(pct < 35 and 0.9 or 0.2, pct < 35 and 0.2 or 0.75, 0.2)
      elseif not dead then
        -- the game may hide exact health in fights: the bar still takes the hidden values
        pcall(b.bar.SetMinMaxValues, b.bar, 0, UnitHealthMax(u))
        pcall(b.bar.SetValue, b.bar, UnitHealth(u))
      else
        b.bar:SetValue(0)
      end
      b.text:SetText(nameOf(u) .. (pct and ("  " .. pct .. "%") or (dead and FF:T("  dead") or "")))
      if low and UnitIsUnit(u, low) then b.mark:Show() else b.mark:Hide() end
    else
      b:SetAlpha(0.25)
      b.bar:SetValue(0)
      b.text:SetText("")
      b.mark:Hide()
    end
  end
  hint:SetText(self:Hint())
end

function H:Apply()
  if InCombatLockdown() then pending = true return end
  pending = false
  if self:Enabled() then
    if not frame then create() end
    local sp = self:Spells()
    for _, b in ipairs(rows) do self:SetClicks(b, sp) end
    frame:Show()
    self:Update()
  elseif frame then
    frame:Hide()
  end
end

function H:SetHealer(onOff)
  if InCombatLockdown() then FF:Print(FF:T("Can't change this during a fight.")) return end
  FlipForeverDB.settings.combatHealer = onOff and true or false
  self:Apply()
end

-- After-fight tips (switch healTips): overhealing and mana used ------------------------------------
H.fight = nil
function H:FightStart()
  self.fight = { casts = 0, wasted = 0, mana = self:ManaPct() }
end

-- one of this class's heals (English or client name)
function H:IsHeal(name)
  local en = FF.Spells and FF.Spells:English(name) or name
  for _, list in pairs(self.HEALS[self:Class()] or {}) do
    for _, s in ipairs(list) do if s == en or s == name then return true end end
  end
  return false
end

function H:OnHealCast(wasted)
  if not self.fight then return end
  self.fight.casts = self.fight.casts + 1
  if wasted then self.fight.wasted = self.fight.wasted + 1 end
end

function H:Tips()
  local f = self.fight
  self.fight = nil
  if not f or not on("healTips") or not self:IsHealer() then return {} end
  local tips = {}
  if f.casts >= 3 then
    local share = math.floor(f.wasted / f.casts * 100 + 0.5)
    if share >= 30 then
      tips[#tips + 1] = FF:T("%d%% of your heals landed when everyone was above 90%% health - use the smaller heal (Right-click) on small damage or wait a moment longer."):format(share)
    end
  end
  local now = self:ManaPct()
  if f.mana and now and f.mana - now >= 60 then
    tips[#tips + 1] = FF:T("That fight cost %d%% of your mana - drink before the next pull and let heals over time do more."):format(f.mana - now)
  end
  return tips
end

FF:On("PLAYER_REGEN_DISABLED", function() H:FightStart() end)
FF:On("PLAYER_REGEN_ENABLED", function()
  for _, t in ipairs(H:Tips()) do FF:Print(FF:T("Healing tip: ") .. t) end
  if pending then H:Apply() end
end)
-- no combat log (this client blocks it for addons): a heal you finish while nobody in the group
-- is below 90% health counts as overhealing
pcall(FF.On, FF, "UNIT_SPELLCAST_SUCCEEDED", function(unit, _, spellID)
  if unit ~= "player" or not H.fight then return end
  local name = spellID and (C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(spellID) or (GetSpellInfo and GetSpellInfo(spellID)))
  name = plain(name)
  if name and H:IsHeal(name) then H:OnHealCast(H:Lowest() == nil) end
end)
for _, ev in ipairs({ "GROUP_ROSTER_UPDATE", "PARTY_MEMBERS_CHANGED", "SPELLS_CHANGED", "PLAYER_LEVEL_UP" }) do
  pcall(FF.On, FF, ev, function() if FlipForeverDB then H:Apply() end end)
end
FF:On("PLAYER_LOGIN", function() C_Timer.After(3, function() H:Apply() end) end)
