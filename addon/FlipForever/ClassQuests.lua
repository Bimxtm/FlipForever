-- FlipForever class quest tracker (switch classQuestTracker).
-- Lists the class quests of your class (pets, forms, totems, weapon and armor quests from the guide data):
-- the ones open to you now with where they start and your next step, then the ones coming at later levels.
-- A quest counts as done when you know its reward spell or own its reward item. When a level-up opens a new
-- class quest, one note names it. /ff classquests shows the full list.
local FF = FlipForever
local CQ = {}
FF.ClassQuests = CQ

CQ.LATER = 3

function CQ:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.classQuestTracker ~= false end

local function factionOK(f, p) return f == nil or f == p.faction end

-- the quest log entry for a class quest (its title is part of the guide text), or nil
local function logEntry(log, text)
  for _, lq in ipairs(log) do
    if lq.title and lq.title ~= "" and text:find(lq.title, 1, true) then return lq end
  end
end

-- the next step: in the log -> first unfinished objective or hand-in; otherwise where it starts
function CQ:NextStep(q, p, lq)
  if lq then
    if lq.complete then return FF:T("in your quest log, ready to hand in") end
    for _, o in ipairs(lq.objectives or {}) do
      if not o.done and o.text ~= "" then return FF:T("in your quest log, next: %s"):format(o.text) end
    end
    return FF:T("in your quest log")
  end
  local QS = FF.QuestStarts
  local s = QS and QS:Find(p.class, q.text, p.faction, p.race)
  if s then
    return FF:T("starts with %s (%s)%s"):format(s.npc, s.zone, s.after and (", " .. s.after) or "")
  end
  return FF:T("ask your class trainer")
end

-- { open = {...}, later = {...}, done = n } for this character; open/later entries: { level, text, step }
function CQ:List(p)
  local AD = FF.Advisor
  local out = { open = {}, later = {}, done = 0 }
  if not (AD and FF.Guide) then return out end
  p = p or AD:Player()
  local cd = FF.Guide.CLASSES[p.class]
  if not cd then return out end
  local known = AD:KnownSpells()
  local owned = AD:Gear()
  local log = FF.QuestHelper and FF.QuestHelper:Log() or {}
  for _, q in ipairs(cd.quests or {}) do
    if factionOK(q.faction, p) then
      local done = (q.done and known[q.done]) or false
      if q.items then for _, it in ipairs(q.items) do if owned[it] then done = true end end end
      if done then
        out.done = out.done + 1
      elseif q.level <= p.level then
        out.open[#out.open + 1] = { level = q.level, text = q.text, step = self:NextStep(q, p, logEntry(log, q.text)) }
      else
        out.later[#out.later + 1] = { level = q.level, text = q.text }
      end
    end
  end
  table.sort(out.open, function(a, b) return a.level < b.level end)
  table.sort(out.later, function(a, b) return a.level < b.level end)
  return out
end

-- on level-up: one note per class quest that opens at exactly this level
function CQ:LevelUp(level)
  if not self:Enabled() then return nil end
  local AD = FF.Advisor
  if not AD then return nil end
  local p = AD:Player()
  p.level = tonumber(level) or p.level
  local notes = {}
  for _, q in ipairs(self:List(p).open) do
    if q.level == p.level then
      notes[#notes + 1] = FF:T("New class quest: %s - %s."):format(q.text, q.step)
    end
  end
  for _, t in ipairs(notes) do FF:Print(t) end
  return #notes > 0 and table.concat(notes, " ") or nil
end

-- /ff classquests
function CQ:Command()
  if not self:Enabled() then FF:Print(FF:T("The class quest tracker is off (Settings, Features).")); return end
  local l = self:List()
  if #l.open == 0 and #l.later == 0 then
    FF:Print(l.done > 0 and FF:T("Class quests: all %d done."):format(l.done) or FF:T("No class quests known for your class."))
    return
  end
  FF:Print(FF:T("Class quests (%d done):"):format(l.done))
  if #l.open == 0 then FF:Print("  " .. FF:T("None open at your level.")) end
  for _, q in ipairs(l.open) do FF:Print(("  |cffffd200%d|r %s - %s"):format(q.level, q.text, q.step)) end
  for i, q in ipairs(l.later) do
    if i > self.LATER then break end
    FF:Print(("  |cff888888%s|r"):format(FF:T("At level %d: %s"):format(q.level, q.text)))
  end
end

pcall(FF.On, FF, "PLAYER_LEVEL_UP", function(level)
  if C_Timer and C_Timer.After then C_Timer.After(3, function() pcall(CQ.LevelUp, CQ, level) end) else pcall(CQ.LevelUp, CQ, level) end
end)
