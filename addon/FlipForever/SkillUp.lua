-- FlipForever crafting skill-up planner (switch skillUpPlanner).
-- For each crafting profession this character has opened (Alchemy, Blacksmithing, Leatherworking,
-- Tailoring, Engineering, Enchanting): the points left to the rank's cap, what reaching it should cost at
-- your scanned prices (materials minus what the crafts sell back for, at today's recipe colours, so an
-- estimate), and the cheapest recipes with the crafts for the next 10 points (fewer when the cap is closer). Builds on the profession
-- planner's numbers (Professions.lua). /ff skillup [profession] lists it.
local FF = FlipForever
local SU = {}
FF.SkillUp = SU

SU.CRAFT = { Alchemy = true, Blacksmithing = true, Leatherworking = true, Tailoring = true, Engineering = true, Enchanting = true }
SU.NEXT = 10
SU.TOP = 3

function SU:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.skillUpPlanner ~= false end

-- the crafting professions with a saved window: { name = data }
function SU:Saved()
  local out = {}
  local P = FF.Professions
  if not (P and P.Store and FF.Advisor and FF.Advisor.CharStore) then return out end
  local ok, store = pcall(P.Store, P)
  for name, data in pairs(ok and store or {}) do
    if self.CRAFT[FF:ProfKey(name) or ""] and type(data) == "table" and data.recipes then out[name] = data end
  end
  return out
end

-- the plan for one profession: { name, skill, max, points, low, high, profit, top = { { name, perPoint, chance, crafts, learn } } }
function SU:Route(name)
  local P = FF.Professions
  local ok, recs, data = pcall(P.Plan, P, name)
  if not ok or not data then return nil end
  local r = { name = name, skill = data.skill or 0, max = data.max or 0, top = {} }
  r.points = math.max(0, r.max - r.skill)
  local priced = {}
  for _, e in ipairs(recs or {}) do
    if not e.unknown and e.chance > 0 then priced[#priced + 1] = e end
  end
  table.sort(priced, function(a, b) return a.perPoint < b.perPoint end)
  for i = 1, math.min(self.TOP, #priced) do
    local e = priced[i]
    r.next = math.min(self.NEXT, r.points)
    r.top[i] = { name = e.recipe.name, perPoint = e.perPoint, chance = e.chance,
                 crafts = math.ceil(r.next / e.chance), learn = e.learnable }
  end
  if #priced > 0 and r.points > 0 then
    -- low: the cheapest recipe all the way; high: the average of the cheapest few (recipes turn grey)
    local best = priced[1].perPoint
    local sum, n = 0, 0
    for i = 1, math.min(self.TOP, #priced) do sum, n = sum + priced[i].perPoint, n + 1 end
    r.low, r.high = math.floor(best * r.points), math.floor(sum / n * r.points)
    if r.high < r.low then r.low, r.high = r.high, r.low end
    r.profit = r.high <= 0
  end
  return r
end

local function money(v)
  if v < 0 then return FF:T("%s profit"):format(FF:Money(-v)) end
  return FF:Money(v)
end

-- /ff skillup [profession]
function SU:Command(rest)
  if not self:Enabled() then FF:Print(FF:T("The crafting skill-up planner is off (Settings, Features).")); return end
  local saved = self:Saved()
  local want = rest and rest:match("^%s*(.-)%s*$"):lower() or ""
  local names = {}
  for name in pairs(saved) do
    if want == "" or name:lower():find(want, 1, true) then names[#names + 1] = name end
  end
  table.sort(names)
  if #names == 0 then
    FF:Print(FF:T("Open your crafting profession's window once, then try again (/ff skillup [profession])."))
    return
  end
  for _, name in ipairs(names) do
    local r = self:Route(name)
    if r then
      if r.points == 0 then
        FF:Print(FF:T("%s %d/%d: at the cap of this rank - train the next rank to go on (/ff profcap)."):format(FF:T(name), r.skill, r.max))
      elseif not r.low then
        FF:Print(FF:T("%s %d/%d: no priced skill-up recipe yet - scan the auction house for the materials."):format(FF:T(name), r.skill, r.max))
      else
        local cost = r.low == r.high and money(r.low) or FF:T("%s to %s"):format(money(r.low), money(r.high))
        FF:Print(FF:T("%s %d/%d: %d points to %d, about %s (an estimate at today's recipe colours)."):format(
          FF:T(name), r.skill, r.max, r.points, r.max, cost))
        for _, t in ipairs(r.top) do
          FF:Print(FF:T("  %s%s: %s per point, %d crafts for the next %d points"):format(t.name,
            t.learn and FF:T(" (learn at the trainer)") or "", money(math.floor(t.perPoint)), t.crafts, r.next))
        end
      end
    end
  end
end
