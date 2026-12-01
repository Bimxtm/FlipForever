-- FlipForever cooking skill-up guide (switch cookingGuide).
-- Uses the recipes the profession window saved for this character (their colour and reagents) to list
-- the cooking recipes you know that still give skill-ups, orange first, with how many you can make from
-- your bags and what the missing reagents cost. A short route names the next recipe to learn and where.
-- /ff cooking prints it; a short note shows the first time you open Cooking in a session.
local FF = FlipForever
local C = {}
FF.Cooking = C

C.COLOUR = { [0] = "orange", [1] = "yellow", [2] = "green" }
-- { recipe, skill to learn, reliable skill-ups until, { { reagent, count } }, where to learn it }
C.ROUTE = {
  { "Spice Bread", 1, 40, { { "Simple Flour", 1 }, { "Mild Spices", 1 } }, "any Cooking trainer" },
  { "Smoked Bear Meat", 40, 80, { { "Bear Meat", 1 } }, "a cooking supply vendor (Loch Modan or Silverpine Forest)" },
  { "Crab Cake", 75, 115, { { "Crawler Meat", 1 }, { "Mild Spices", 1 } }, "any Cooking trainer" },
  { "Goblin Deviled Clams", 125, 165, { { "Tangy Clam Meat", 1 } }, "any Cooking trainer" },
  { "Curiously Tasty Omelet", 130, 170, { { "Raptor Egg", 1 }, { "Hot Spices", 1 } }, "a cooking supply vendor (Stormwind or Hammerfall)" },
  { "Roast Raptor", 175, 215, { { "Raptor Flesh", 1 }, { "Hot Spices", 1 } }, "a cooking supply vendor (Arathi Highlands or Stranglethorn Vale)" },
  { "Spider Sausage", 200, 240, { { "White Spider Meat", 2 } }, "any Cooking trainer (Artisan from 200)" },
  { "Monster Omelet", 225, 265, { { "Giant Egg", 1 }, { "Soothing Spices", 2 } }, "a cooking supply vendor (Artisan recipes)" },
  { "Tender Wolf Steak", 225, 265, { { "Tender Wolf Meat", 1 }, { "Soothing Spices", 1 } }, "a cooking supply vendor (Artisan recipes)" },
  { "Nightfin Soup", 250, 290, { { "Raw Nightfin Snapper", 1 }, { "Refreshing Spring Water", 1 } }, "a fishing and cooking vendor (Artisan recipes)" },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

local function count(item)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  return get and tonumber(plain(get(item))) or 0
end

function C:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.cookingGuide ~= false end

-- the saved Cooking window of this character (or nil when it was never opened)
function C:Saved()
  if not (FF.Professions and FF.Advisor and FF.Advisor.CharStore) then return nil end
  local store = FF.Professions:Store()
  local want = (_G and _G.PROFESSIONS_COOKING) or "Cooking"
  return store[want] or store.Cooking
end

-- Cooking rank, max: from the skill list, else from the saved window
function C:Skill()
  if GetNumSkillLines and GetSkillLineInfo then
    local want = (_G and _G.PROFESSIONS_COOKING) or "Cooking"
    for i = 1, tonumber(plain(GetNumSkillLines())) or 0 do
      local name, header, _, rank, _, _, max = GetSkillLineInfo(i)
      name = plain(name)
      if name and not plain(header) and (name == want or name == "Cooking") then
        return tonumber(plain(rank)) or 0, tonumber(plain(max)) or 0
      end
    end
  end
  local s = self:Saved()
  if s then return s.skill or 0, s.max or 0 end
  return nil
end

-- known recipes that still give skill-ups, orange first:
-- { { name, diff, make (from bags), missing = { { id, n } } } }
function C:Known()
  local s = self:Saved()
  local out = {}
  for _, r in ipairs(s and s.recipes or {}) do
    local d = tonumber(r.diff)
    if r.learned and d and d < 3 then
      local make, missing = nil, {}
      for _, m in ipairs(r.mats or {}) do
        local have = count(m[1])
        local n = math.floor(have / math.max(1, m[2]))
        make = make and math.min(make, n) or n
        if have < m[2] then missing[#missing + 1] = { m[1], m[2] - have } end
      end
      out[#out + 1] = { name = r.name, diff = d, make = make or 0, missing = missing }
    end
  end
  table.sort(out, function(a, b)
    if a.diff ~= b.diff then return a.diff < b.diff end
    if a.make ~= b.make then return a.make > b.make end
    return a.name < b.name
  end)
  return out
end

-- the next route recipe worth learning at `rank` that you don't know yet (nil when none)
function C:Next(rank, known)
  local have = {}
  for _, k in ipairs(known or {}) do have[k.name] = true end
  local s = self:Saved()
  for _, r in ipairs(s and s.recipes or {}) do if r.learned then have[r.name] = true end end
  local later
  for _, e in ipairs(self.ROUTE) do
    if not have[e[1]] then
      if e[2] <= rank and rank < e[3] then return e, true end
      if e[2] > rank and not later then later = e end
    end
  end
  return later, false
end

local function reagents(e)
  local parts = {}
  for _, m in ipairs(e[4]) do
    local id = FF.IdFromName and FF:IdFromName(m[1])
    local p = id and FF.PriceOf and FF:PriceOf(id)
    parts[#parts + 1] = m[2] .. "x " .. FF:T(m[1]) .. (p and p > 0 and (" (" .. FF:Money(p) .. ")") or "")
  end
  return table.concat(parts, ", ")
end

-- one line for the note when the Cooking window opens
function C:Note()
  if not self:Enabled() then return nil end
  local rank, max = self:Skill()
  if not rank then return nil end
  local k = self:Known()[1]
  if k and k.diff <= 1 then
    return FF:T("Cooking %d/%d: %s still gives skill-ups (%s), you can make %d."):format(rank, max, k.name, FF:T(self.COLOUR[k.diff]), k.make)
  end
  local e, now = self:Next(rank, self:Known())
  if e and now then return FF:T("Cooking %d/%d: learn %s for skill-ups (%s)."):format(rank, max, e[1], FF:T(e[5])) end
  if max > 0 and rank >= max then return FF:T("Cooking %d/%d: skill cap reached, train the next rank."):format(rank, max) end
  return nil
end

-- /ff cooking
function C:Command()
  if not self:Enabled() then FF:Print(FF:T("The cooking guide is off (Settings, Features).")); return end
  local rank, max = self:Skill()
  if not rank then FF:Print(FF:T("You have not learned Cooking yet (any Cooking trainer teaches it).")); return end
  FF:Print(FF:T("Cooking %d/%d."):format(rank, max))
  if max > 0 and rank >= max then FF:Print(FF:T("Skill cap reached: train the next rank at a Cooking trainer.")) end
  local known = self:Known()
  if not self:Saved() then
    FF:Print(FF:T("Open your Cooking window once so FlipForever can read your recipes."))
  elseif #known == 0 then
    FF:Print(FF:T("None of your known recipes gives skill-ups any more."))
  end
  for i = 1, math.min(6, #known) do
    local k = known[i]
    local miss = {}
    for _, m in ipairs(k.missing) do
      local name = (C_Item and C_Item.GetItemNameByID and plain(C_Item.GetItemNameByID(m[1]))) or ("item " .. m[1])
      local p = FF.PriceOf and FF:PriceOf(m[1])
      miss[#miss + 1] = m[2] .. "x " .. name .. (p and p > 0 and (" (" .. FF:Money(p) .. ")") or "")
    end
    FF:Print(("  %s (%s): %s"):format(k.name, FF:T(self.COLOUR[k.diff]),
      k.make > 0 and FF:T("you can make %d"):format(k.make) or FF:T("missing ") .. table.concat(miss, ", ")))
  end
  local e, now = self:Next(rank, known)
  if e and now then
    FF:Print(FF:T("Learn next: %s from %s - %s."):format(e[1], FF:T(e[5]), reagents(e)))
  elseif e then
    FF:Print(FF:T("At %d: %s from %s - %s."):format(e[2], e[1], FF:T(e[5]), reagents(e)))
  end
end

local noted = false
FF:On("TRADE_SKILL_SHOW", function()
  if noted or not FlipForeverDB or not C_Timer then return end
  C_Timer.After(0.8, function()
    local s = C:Saved()
    if noted or not s or not FF.Professions or FF.Professions.current ~= ((_G and _G.PROFESSIONS_COOKING) or "Cooking") then return end
    local line = C:Note()
    if line then noted = true; FF:Print(line) end
  end)
end)
