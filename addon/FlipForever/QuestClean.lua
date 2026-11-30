-- FlipForever quest log cleanup (switch questLogCleanup).
-- When your quest log is nearly full (18 of 20), names the quests worth dropping: the ones grey for your
-- level (they give little XP now), then low ones in zones other than the one you are in. Quests ready to
-- hand in are left out. /ff questclean lists them any time. You drop quests yourself.
local FF = FlipForever
local QC = {}
FF.QuestClean = QC

QC.FULL = 20
QC.NEARLY = 18
QC.MAX = 5

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function QC:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.questLogCleanup ~= false end

-- highest quest level that is grey for a player level
function QC:GreyLevel(lvl)
  if lvl <= 5 then return 0 end
  if lvl <= 39 then return lvl - math.floor(lvl / 10) - 5 end
  if lvl <= 59 then return lvl - math.floor(lvl / 5) - 1 end
  return lvl - 9
end

-- the quest log: { id, title, level, zone (its header), complete }
function QC:Read()
  local out = {}
  local QL = C_QuestLog
  if not (QL and QL.GetNumQuestLogEntries and QL.GetInfo) then return out end
  local ok, n = pcall(QL.GetNumQuestLogEntries)
  local zone
  for i = 1, (ok and tonumber(plain(n)) or 0) do
    local info = QL.GetInfo(i)
    if info then
      if plain(info.isHeader) then
        zone = plain(info.title)
      elseif plain(info.questID) then
        local id = plain(info.questID)
        local okC, done = pcall(QL.IsComplete or function() return false end, id)
        out[#out + 1] = { id = id, title = plain(info.title) or ("Quest " .. id), level = tonumber(plain(info.level)) or 0,
                          zone = zone, complete = okC and done and true or false }
      end
    end
  end
  return out
end

-- quests worth dropping, best candidates first: { title, level, zone, why ("grey" / "elsewhere") }
function QC:Candidates(log, level, here)
  local grey = self:GreyLevel(level)
  local out = {}
  for _, q in ipairs(log) do
    if not q.complete and q.level > 0 then
      if q.level <= grey then
        out[#out + 1] = { title = q.title, level = q.level, zone = q.zone, why = "grey", rank = 0 }
      elseif here and q.zone and q.zone ~= here and q.level <= level - 3 then
        out[#out + 1] = { title = q.title, level = q.level, zone = q.zone, why = "elsewhere", rank = 1 }
      end
    end
  end
  table.sort(out, function(a, b)
    if a.rank ~= b.rank then return a.rank < b.rank end
    if a.level ~= b.level then return a.level < b.level end
    return a.title < b.title
  end)
  return out
end

function QC:Text(c)
  if c.why == "grey" then return FF:T("%s (level %d, grey)"):format(c.title, c.level) end
  return FF:T("%s (level %d, in %s)"):format(c.title, c.level, c.zone or "?")
end

function QC:List()
  local level = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local here = GetRealZoneText and plain(GetRealZoneText()) or nil
  local log = self:Read()
  return self:Candidates(log, level, here), #log
end

QC.warnedAt = nil
-- when the log grows to nearly full: one note with the candidates
function QC:Check()
  if not self:Enabled() then return nil end
  local list, count = self:List()
  if count < self.NEARLY then QC.warnedAt = nil; return nil end
  if self.warnedAt and count <= self.warnedAt then return nil end
  self.warnedAt = count
  if #list == 0 then return nil end
  local parts = {}
  for i, c in ipairs(list) do
    if i > self.MAX then break end
    parts[#parts + 1] = self:Text(c)
  end
  local text = FF:T("Quest log %d/%d. Worth dropping: %s"):format(count, self.FULL, table.concat(parts, ", "))
  FF:Print(text)
  return text
end

-- /ff questclean
function QC:Command()
  if not self:Enabled() then FF:Print(FF:T("The quest log cleanup is off (Settings, Features).")); return end
  local list, count = self:List()
  if #list == 0 then FF:Print(FF:T("Quest log %d/%d: no grey or far-off quests to drop."):format(count, self.FULL)); return end
  FF:Print(FF:T("Quest log %d/%d. Worth dropping:"):format(count, self.FULL))
  for _, c in ipairs(list) do FF:Print("  " .. self:Text(c)) end
end

pcall(FF.On, FF, "QUEST_ACCEPTED", function() pcall(QC.Check, QC) end)
