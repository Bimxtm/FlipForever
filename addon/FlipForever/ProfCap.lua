-- FlipForever profession cap reminder (switch profCapReminder).
-- When a profession reaches the top of its rank (75, 150, 225), a note names the next rank, the level it
-- needs and the nearest trainer for that profession you have met (remembered when you open a trainer's
-- window). /ff profcap lists every capped profession and points the arrow at that trainer.
local FF = FlipForever
local PC = {}
FF.ProfCap = PC

PC.PROFS = { "Alchemy", "Blacksmithing", "Enchanting", "Engineering", "Herbalism", "Leatherworking",
             "Mining", "Skinning", "Tailoring", "Cooking", "First Aid", "Fishing" }
-- cap -> { next rank, new cap, level needed }
PC.NEXT = { [75] = { "Journeyman", 150, 10 }, [150] = { "Expert", 225, 20 }, [225] = { "Artisan", 300, 35 } }
-- secondary skills learn Expert and Artisan from a book or a quest, not from the trainer
PC.SPECIAL = {
  ["First Aid"] = { [150] = "the book Expert First Aid - Under Wraps (First Aid vendors and some trainers)",
                    [225] = "the quest Triage (Theramore Isle or Hammerfall)" },
  ["Cooking"] = { [150] = "the Expert Cookbook (cooking supply vendors)",
                  [225] = "Dirge Quikcleave's quest in Gadgetzan" },
  ["Fishing"] = { [150] = "the book Expert Fishing - The Bass and You (Booty Bay)",
                  [225] = "Nat Pagle's quest in Dustwallow Marsh" },
}

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

-- skill line of each profession: the client gives its name in the game's language
PC.LINE = { Alchemy = 171, Blacksmithing = 164, Enchanting = 333, Engineering = 202, Herbalism = 182, Leatherworking = 165,
            Mining = 186, Skinning = 393, Tailoring = 197, Cooking = 185, ["First Aid"] = 129, Fishing = 356 }

-- the English name of a profession named in the game's language (nil when it is not a profession)
function FF:ProfKey(name)
  if not name then return nil end
  if PC.LINE[name] then return name end
  local get = C_TradeSkillUI and C_TradeSkillUI.GetTradeSkillDisplayName
  if not get then return nil end
  for key, line in pairs(PC.LINE) do
    local ok, own = pcall(get, line)
    if ok and plain(own) == name then return key end
  end
end

function PC:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.profCapReminder ~= false end

-- trainer spots, shared by all characters (the world is the same on every realm):
-- spots[profession][npc] = { m, x, y, t }
function PC:Spots()
  FlipForeverDB.trainerSpots = FlipForeverDB.trainerSpots or {}
  return FlipForeverDB.trainerSpots
end

local function playerSpot()
  if not (C_Map and C_Map.GetBestMapForUnit and C_Map.GetPlayerMapPosition) then return nil end
  local m = plain(C_Map.GetBestMapForUnit("player"))
  local pos = m and C_Map.GetPlayerMapPosition(m, "player")
  if not pos then return m end
  local x, y
  if pos.GetXY then x, y = pos:GetXY() else x, y = pos.x, pos.y end
  return m, plain(x), plain(y)
end

-- remember the open trainer for each profession it teaches
function PC:Record()
  if not (GetNumTrainerServices and GetTrainerServiceSkillLine) then return nil end
  local npc = UnitName and plain(UnitName("npc"))
  if not npc then return nil end
  local m, x, y = playerSpot()
  if not (m and x and y) then return nil end
  local found
  for i = 1, tonumber(plain(GetNumTrainerServices())) or 0 do
    local line = FF:ProfKey(plain(GetTrainerServiceSkillLine(i)))
    if line and not (found and found[line]) then
      found = found or {}
      found[line] = true
      local s = self:Spots()
      s[line] = s[line] or {}
      s[line][npc] = { m = m, x = x, y = y, t = time() }
    end
  end
  return found
end

-- your professions: { { name (English), label (as the game shows it), rank, max } }
function PC:Professions()
  local out = {}
  if not (GetNumSkillLines and GetSkillLineInfo) then return out end
  for i = 1, tonumber(plain(GetNumSkillLines())) or 0 do
    local name, header, _, rank, _, _, max = GetSkillLineInfo(i)
    name = plain(name)
    local key = not plain(header) and FF:ProfKey(name)
    if key then
      out[#out + 1] = { name = key, label = name, rank = tonumber(plain(rank)) or 0, max = tonumber(plain(max)) or 0 }
    end
  end
  return out
end

-- capped professions: { { name, rank, max, nextRank, newCap, level, how } }
function PC:Capped()
  local out = {}
  for _, p in ipairs(self:Professions()) do
    local n = self.NEXT[p.max]
    if n and p.rank >= p.max then
      p.nextRank, p.newCap, p.level = n[1], n[2], n[3]
      p.how = self.SPECIAL[p.name] and self.SPECIAL[p.name][p.max]
      out[#out + 1] = p
    end
  end
  return out
end

-- the nearest remembered trainer for a profession: npc, spot (same map nearest first, else the latest)
function PC:Nearest(prof)
  local list = self:Spots()[prof]
  if not list then return nil end
  local m, x, y = playerSpot()
  local best, bestSpot, bestD, latest, latestSpot
  for npc, s in pairs(list) do
    if m and x and s.m == m then
      local d = (s.x - x) ^ 2 + (s.y - y) ^ 2
      if not bestD or d < bestD then best, bestSpot, bestD = npc, s, d end
    end
    if not latestSpot or (s.t or 0) > (latestSpot.t or 0) then latest, latestSpot = npc, s end
  end
  if best then return best, bestSpot end
  return latest, latestSpot
end

local function zone(m)
  local info = C_Map and C_Map.GetMapInfo and C_Map.GetMapInfo(m)
  return info and plain(info.name) or ("map " .. tostring(m))
end

-- one line for a capped profession
function PC:Line(p)
  local level = UnitLevel and tonumber(plain(UnitLevel("player"))) or 0
  local text = FF:T("%s %d/%d: train %s (up to %d)"):format(p.label, p.rank, p.max, FF:T(p.nextRank), p.newCap)
  if level < p.level then text = text .. FF:T(" from level %d"):format(p.level) end
  if p.how then return text .. " - " .. FF:T("from %s."):format(FF:T(p.how)) end
  local npc, s = self:Nearest(p.name)
  if npc then
    return text .. " - " .. FF:T("nearest trainer you met: %s, %s (%.0f, %.0f)."):format(npc, zone(s.m), s.x * 100, s.y * 100)
  end
  return text .. " - " .. FF:T("at a %s trainer in a capital city."):format(p.label)
end

-- note once per profession and cap (per character)
function PC:Check()
  if not self:Enabled() or not (FF.Advisor and FF.Advisor.CharStore) then return nil end
  local store = FF.Advisor:CharStore()
  store.capNoted = store.capNoted or {}
  local lines
  for _, p in ipairs(self:Capped()) do
    if store.capNoted[p.name] ~= p.max then
      store.capNoted[p.name] = p.max
      lines = lines or {}
      lines[#lines + 1] = self:Line(p)
      FF:Print(lines[#lines] .. ((not p.how and self:Nearest(p.name)) and (" " .. FF:T("(/ff profcap points the arrow)")) or ""))
    end
  end
  return lines
end

-- /ff profcap
function PC:Command()
  if not self:Enabled() then FF:Print(FF:T("The profession cap reminder is off (Settings, Features).")); return end
  local capped = self:Capped()
  if #capped == 0 then FF:Print(FF:T("None of your professions is at the top of its rank.")); return end
  local pointed
  for _, p in ipairs(capped) do
    FF:Print(self:Line(p))
    if not pointed and not p.how and FF.Arrow and FF.Arrow.SetTarget then
      local npc, s = self:Nearest(p.name)
      if npc then pointed = true; FF.Arrow:SetTarget(s.m, s.x, s.y, npc) end
    end
  end
end

-- this character's professions for the app's alt profession overview: { { n = name, r = rank, m = max } }
function PC:SaveSkills()
  if not (FF.Advisor and FF.Advisor.CharStore) then return nil end
  local lines = GetNumSkillLines and tonumber(plain(GetNumSkillLines())) or 0
  if lines == 0 then return nil end   -- the skill list is not loaded yet
  local list = {}
  for _, p in ipairs(self:Professions()) do list[#list + 1] = { n = p.name, r = p.rank, m = p.max } end
  FF.Advisor:CharStore().skills = list
  return list
end

pcall(FF.On, FF, "TRAINER_SHOW", function() if FlipForeverDB then pcall(PC.Record, PC) end end)
pcall(FF.On, FF, "SKILL_LINES_CHANGED", function()
  if FlipForeverDB then pcall(PC.Check, PC); pcall(PC.SaveSkills, PC) end
end)
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function() if FlipForeverDB then pcall(PC.SaveSkills, PC) end end)
