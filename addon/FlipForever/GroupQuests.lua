-- FlipForever group quest helper (switch groupQuestHelper).
-- Names the quests in your log that need a group (elite, group or dungeon quests, or a suggested group
-- size above 1) and writes a ready-made looking-for-group line for each. /ff groupquests lists them;
-- /ff lfg [number] puts the line into your chat box for the General channel, and you send it yourself.
-- FlipForever never sends chat messages on its own.
local FF = FlipForever
local GQ = {}
FF.GroupQuests = GQ

GQ.TAGS = { Elite = true, Group = true, Dungeon = true, Raid = true }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function GQ:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.groupQuestHelper ~= false end

local function tagOf(id)
  local fn = (C_QuestLog and C_QuestLog.GetQuestTagInfo) or nil
  if fn then
    local ok, info = pcall(fn, id)
    if ok and type(info) == "table" then return plain(info.tagName) end
  elseif GetQuestTagInfo then
    local ok, _, name = pcall(GetQuestTagInfo, id)
    if ok then return plain(name) end
  end
end

-- group quests in the log, not finished yet: { id, title, level, size, tag, zone }
function GQ:List()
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
        local size = tonumber(plain(info.suggestedGroup)) or 0
        local tag = tagOf(id)
        local okC, done = pcall(QL.IsComplete or function() return false end, id)
        if (size > 1 or (tag and self.TAGS[tag])) and not (okC and done) then
          out[#out + 1] = { id = id, title = plain(info.title) or ("Quest " .. id), level = tonumber(plain(info.level)) or 0,
                            size = size, tag = tag, zone = zone }
        end
      end
    end
  end
  return out
end

-- the looking-for-group line for a quest
function GQ:LfgLine(q)
  local _, class = UnitClass("player")
  local cls = plain((UnitClass("player"))) or plain(class) or ""
  local lvl = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local need = q.size > 1 and FF:T(", %d players"):format(q.size) or ""
  return FF:T("LFG %s (level %d%s) - level %d %s, happy to help others with it too"):format(q.title, q.level, need, lvl, cls)
end

-- puts the line into the chat box, set to the General channel when it is joined; the player sends it
function GQ:Open(q)
  local text = self:LfgLine(q)
  if not ChatFrame_OpenChat then FF:Print(text); return text end
  ChatFrame_OpenChat(text, DEFAULT_CHAT_FRAME)
  local box = ChatEdit_GetActiveWindow and ChatEdit_GetActiveWindow()
  local num = GetChannelName and plain((GetChannelName("General")))
  if box and num and num > 0 then
    pcall(function()
      box:SetAttribute("chatType", "CHANNEL")
      box:SetAttribute("channelTarget", num)
      if ChatEdit_UpdateHeader then ChatEdit_UpdateHeader(box) end
    end)
  end
  return text
end

-- a note when you accept a group quest
function GQ:Accepted(id)
  if not self:Enabled() then return nil end
  for i, q in ipairs(self:List()) do
    if q.id == id then
      local text = FF:T("Group quest: %s (level %d%s). /ff lfg %d writes a looking-for-group line for you to send."):format(
        q.title, q.level, q.size > 1 and FF:T(", %d players"):format(q.size) or "", i)
      FF:Print(text)
      return text
    end
  end
  return nil
end

-- /ff groupquests
function GQ:Command()
  if not self:Enabled() then FF:Print(FF:T("The group quest helper is off (Settings, Features).")); return end
  local list = self:List()
  if #list == 0 then FF:Print(FF:T("No group quests in your quest log.")); return end
  FF:Print(FF:T("Group quests in your log (/ff lfg <number> writes the line):"))
  for i, q in ipairs(list) do
    FF:Print(("  %d. %s (level %d%s)%s"):format(i, q.title, q.level, q.size > 1 and FF:T(", %d players"):format(q.size) or "",
      q.zone and (" - " .. q.zone) or ""))
  end
end

-- /ff lfg [number]
function GQ:Lfg(arg)
  if not self:Enabled() then FF:Print(FF:T("The group quest helper is off (Settings, Features).")); return end
  local list = self:List()
  if #list == 0 then FF:Print(FF:T("No group quests in your quest log.")); return end
  local q = list[tonumber(arg) or 1]
  if not q then FF:Print(FF:T("Pick a number from /ff groupquests.")); return end
  return self:Open(q)
end

pcall(FF.On, FF, "QUEST_ACCEPTED", function(a, b)
  local id = tonumber(b) or tonumber(a)
  if C_Timer and C_Timer.After then C_Timer.After(1, function() pcall(GQ.Accepted, GQ, id) end) else pcall(GQ.Accepted, GQ, id) end
end)
