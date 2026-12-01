-- FlipForever key and attunement tracker (switch keyTracker).
-- Per character, the dungeon keys and attunements you have (bags and key ring) and the ones still missing
-- that matter at your level, with where the next step starts. Saved on login, when your bags change and
-- on logout, so /ff keys and the app's Dashboard show every character.
local FF = FlipForever
local KT = {}
FF.Keys = KT

-- { name, level it matters from, how to get it, item name (nil: a quest), quest ID for attunements, faction }
KT.DATA = {
  { "Workshop Key", 30, "found in Gnomeregan; opens the workshop doors", "Workshop Key" },
  { "Scarlet Key", 35, "in a chest at the end of the Library wing of the Scarlet Monastery", "The Scarlet Key" },
  { "Shadowforge Key", 50, "Dark Iron Legacy: Franclorn Forgewright's spirit in Blackrock Mountain, then Fineous Darkvire in Blackrock Depths", "Shadowforge Key" },
  { "Molten Core attunement", 55, "Attunement to the Core: Lothos Riftwaker in Blackrock Mountain, with a Core Fragment from Blackrock Depths", nil, 7848 },
  { "Seal of Ascension", 55, "Vaelan in Lower Blackrock Spire starts the quest", "Seal of Ascension" },
  { "Key to the City", 55, "drops from Magistrate Barthilas in Stratholme; opens the back gate", "Key to the City" },
  { "Skeleton Key", 55, "Barov family quests from Chillwind Camp or the Bulwark, Western Plaguelands", "Skeleton Key" },
  { "Crescent Key", 55, "drops from Pusillin in Dire Maul East", "Crescent Key" },
  { "Onyxia attunement", 58, "Dragonkin Menace from Helendis Riverhorn, Burning Steppes", "Drakefire Amulet", nil, "Alliance" },
  { "Onyxia attunement", 58, "Warlord's Command from Warlord Goretooth in Kargath, Badlands", "Drakefire Amulet", nil, "Horde" },
}
KT.SOON = 5   -- missing keys shown from this many levels before they matter
KT.PAST = 15  -- ... and until this many levels after (older dungeons drop off)

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function KT:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.keyTracker ~= false end

-- item names in the bags and the key ring
function KT:Owned()
  local owned = {}
  local C = C_Container
  if not (C and C.GetContainerNumSlots and C.GetContainerItemInfo) then return owned end
  local bags = { -2 }
  for b = 0, (NUM_BAG_SLOTS or 4) do bags[#bags + 1] = b end
  for _, bag in ipairs(bags) do
    local okN, n = pcall(C.GetContainerNumSlots, bag)
    for s = 1, (okN and tonumber(plain(n)) or 0) do
      local okI, info = pcall(C.GetContainerItemInfo, bag, s)
      if okI and info then
        local id = plain(info.itemID)
        local name = id and C_Item and C_Item.GetItemNameByID and plain(C_Item.GetItemNameByID(id))
        if not name and type(plain(info.hyperlink)) == "string" then name = info.hyperlink:match("%[(.-)%]") end
        if name then owned[name] = true end
      end
    end
  end
  return owned
end

local function questDone(id)
  local fn = (C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted) or IsQuestFlaggedCompleted
  if not (fn and id) then return false end
  local ok, done = pcall(fn, id)
  return ok and plain(done) and true or false
end

-- { have = { names }, missing = { { name, level, how } } } for this character (missing: due within SOON levels)
function KT:Read(level, faction)
  level = level or tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  faction = faction or plain(UnitFactionGroup and UnitFactionGroup("player"))
  local owned = self:Owned()
  local out = { have = {}, missing = {} }
  local seen = {}
  for _, k in ipairs(self.DATA) do
    if (k[6] == nil or k[6] == faction) and not seen[k[1]] then
      seen[k[1]] = true
      local has = (k[4] and owned[k[4]]) or (k[5] and questDone(k[5])) or false
      if has then
        out.have[#out.have + 1] = k[1]
      elseif level >= k[2] - self.SOON and level <= k[2] + self.PAST then
        out.missing[#out.missing + 1] = { name = k[1], level = k[2], how = k[3] }
      end
    end
  end
  return out
end

-- saved per character for /ff keys on other characters and the app
function KT:Save()
  if not self:Enabled() or not FF.Advisor or not FF.Advisor.CharStore then return nil end
  local r = self:Read()
  local miss = {}
  for _, m in ipairs(r.missing) do miss[#miss + 1] = m.name end
  FF.Advisor:CharStore().keys = { have = r.have, miss = miss, t = time() }
  return r
end

-- /ff keys
function KT:Command()
  if not self:Enabled() then FF:Print(FF:T("The key and attunement tracker is off (Settings, Features).")); return end
  local r = self:Save() or self:Read()
  FF:Print(FF:T("Keys and attunements: %s"):format(#r.have > 0 and table.concat(r.have, ", ") or FF:T("none yet")))
  for _, m in ipairs(r.missing) do FF:Print(("  |cffffd200%s|r (%d): %s"):format(m.name, m.level, m.how)) end
  local me = UnitName and UnitName("player")
  for char, cs in pairs(FF:DB().chars or {}) do
    local k = type(cs) == "table" and cs.keys
    if char ~= me and type(k) == "table" and k.have and #k.have > 0 then
      FF:Print(("  %s: %s"):format(char, table.concat(k.have, ", ")))
    end
  end
end

local pending = false
local function save()
  if pending then return end
  pending = true
  local function run() pending = false; pcall(KT.Save, KT) end
  if C_Timer and C_Timer.After then C_Timer.After(2, run) else run() end
end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "BAG_UPDATE_DELAYED", save)
pcall(FF.On, FF, "QUEST_TURNED_IN", save)
pcall(FF.On, FF, "PLAYER_LOGOUT", function() pcall(KT.Save, KT) end)
