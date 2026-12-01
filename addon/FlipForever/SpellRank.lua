-- FlipForever spell rank check (switch spellRankCheck).
-- After you learn a spell at the trainer, names the spells on your action bars that still use a lower
-- rank than the highest one you know, so you can drag the new rank onto the bar from your spellbook.
-- /ff ranks lists them any time. FlipForever never changes your action bars itself.
local FF = FlipForever
local SR = {}
FF.SpellRank = SR

SR.SLOTS = 120
SR.MAX = 6

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function SR:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.spellRankCheck ~= false end

-- "Rank 3" -> 3 (nil for spells without ranks)
function SR:RankOf(sub)
  sub = plain(sub)
  if type(sub) ~= "string" then return nil end
  return tonumber(sub:match("(%d+)%s*$"))
end

-- highest rank you know per spell name, from the spellbook
function SR:Known()
  local best = {}
  local function add(name, sub)
    name = plain(name)
    local r = self:RankOf(sub)
    if name and r and r > (best[name] or 0) then best[name] = r end
  end
  if C_SpellBook and C_SpellBook.GetNumSpellBookSkillLines and Enum and Enum.SpellBookSpellBank then
    for i = 1, C_SpellBook.GetNumSpellBookSkillLines() do
      local info = C_SpellBook.GetSpellBookSkillLineInfo(i)
      if info then
        for j = info.itemIndexOffset + 1, info.itemIndexOffset + info.numSpellBookItems do
          local ok, name, sub = pcall(C_SpellBook.GetSpellBookItemName, j, Enum.SpellBookSpellBank.Player)
          if ok then add(name, sub) end
        end
      end
    end
  elseif GetNumSpellTabs and GetSpellTabInfo and GetSpellBookItemName then
    for t = 1, GetNumSpellTabs() do
      local _, _, offset, num = GetSpellTabInfo(t)
      for j = (offset or 0) + 1, (offset or 0) + (num or 0) do add(GetSpellBookItemName(j, BOOKTYPE_SPELL or "spell")) end
    end
  end
  return best
end

local function spellName(id)
  if C_Spell and C_Spell.GetSpellName then return plain(C_Spell.GetSpellName(id)) end
  if GetSpellInfo then return plain((GetSpellInfo(id))) end
end

local function spellSub(id)
  if C_Spell and C_Spell.GetSpellSubtext then return plain(C_Spell.GetSpellSubtext(id)) end
  if GetSpellSubtext then return plain(GetSpellSubtext(id)) end
end

-- spells on the action bars with a lower rank than known: { name, rank, best, slot }, one per spell
function SR:Outdated(known)
  known = known or self:Known()
  local out, seen = {}, {}
  if not GetActionInfo then return out end
  for slot = 1, self.SLOTS do
    local ok, kind, id = pcall(GetActionInfo, slot)
    kind, id = ok and plain(kind), ok and plain(id)
    if kind == "spell" and id then
      local name = spellName(id)
      local r = self:RankOf(spellSub(id))
      local best = name and known[name]
      if r and best and r < best and not seen[name] then
        seen[name] = true
        out[#out + 1] = { name = name, rank = r, best = best, slot = slot }
      end
    end
  end
  return out
end

function SR:Text(o)
  return FF:T("%s (rank %d of %d)"):format(o.name, o.rank, o.best)
end

-- after learning: one note with the spells to update
function SR:Check()
  if not self:Enabled() then return nil end
  local list = self:Outdated()
  if #list == 0 then return nil end
  local parts = {}
  for i, o in ipairs(list) do
    if i > self.MAX then parts[#parts + 1] = FF:T("and %d more"):format(#list - self.MAX); break end
    parts[#parts + 1] = self:Text(o)
  end
  local text = FF:T("Lower ranks on your action bars: %s. Drag the new rank from your spellbook."):format(table.concat(parts, ", "))
  FF:Print(text)
  return text
end

-- /ff ranks
function SR:Command()
  if not self:Enabled() then FF:Print(FF:T("The spell rank check is off (Settings, Features).")); return end
  local list = self:Outdated()
  if #list == 0 then FF:Print(FF:T("Your action bars use the highest ranks you know.")); return end
  FF:Print(FF:T("Lower ranks on your action bars:"))
  for _, o in ipairs(list) do FF:Print("  " .. self:Text(o)) end
end

local function later()
  if C_Timer and C_Timer.After then C_Timer.After(2, function() pcall(SR.Check, SR) end) else pcall(SR.Check, SR) end
end
pcall(FF.On, FF, "LEARNED_SPELL_IN_TAB", later)
