-- FlipForever reputation tracker (switch reputationTracker).
-- Remembers each character's faction standings (on login and whenever reputation changes), with the
-- progress to the next level. /ff rep lists them with the known ways to raise each faction; the
-- Overview names the faction closest to its next level. The app's Dashboard shows every character.
local FF = FlipForever
local R = {}
FF.Reputation = R

R.LABELS = { "Hated", "Hostile", "Unfriendly", "Neutral", "Friendly", "Honored", "Revered", "Exalted" }

-- known ways to raise a faction, by faction ID (name as a fallback for clients without IDs)
R.WAYS = {
  [529] = { "Argent Dawn", "Scourgestones and Insignias in the Plaguelands, Stratholme and Scholomance, quests at Light's Hope Chapel" },
  [576] = { "Timbermaw Hold", "Deadwood furbolgs in Felwood and Winterfall furbolgs in Winterspring, feather and bead turn-ins" },
  [609] = { "Cenarion Circle", "Silithus quests, Twilight cultists and their texts, Ruins of Ahn'Qiraj" },
  [59] = { "Thorium Brotherhood", "Turn-ins at Thorium Point and in Blackrock Depths: Dark Iron ore, Fiery Cores, Lava Cores" },
  [749] = { "Hydraxian Waterlords", "Quests from Duke Hydraxis in Azshara, then the bosses and elementals of Molten Core" },
  [270] = { "Zandalar Tribe", "Zul'Gurub bosses and trash, coins and bijous turned in on Yojamba Isle" },
  [910] = { "Brood of Nozdormu", "Temple of Ahn'Qiraj bosses and trash" },
  [87] = { "Bloodsail Buccaneers", "Killing Booty Bay guards and goblins (lowers the Steamwheedle factions)" },
  [349] = { "Ravenholdt", "Syndicate members in Alterac Mountains and Hillsbrad, Thieves' Tools turn-ins" },
  [909] = { "Darkmoon Faire", "Darkmoon Faire turn-ins: crafted items, Small Furry Paws, Torn Bear Pelts and other drops" },
  [589] = { "Wintersaber Trainers", "Daily-style quests in Winterspring (Alliance)" },
  [729] = { "Frostwolf Clan", "Alterac Valley (Horde)" },
  [730] = { "Stormpike Guard", "Alterac Valley (Alliance)" },
  [889] = { "Warsong Outriders", "Warsong Gulch (Horde)" },
  [890] = { "Silverwing Sentinels", "Warsong Gulch (Alliance)" },
  [510] = { "The Defilers", "Arathi Basin (Horde)" },
  [509] = { "The League of Arathor", "Arathi Basin (Alliance)" },
  [21] = { "Booty Bay", "Quests in Stranglethorn and Tanaris, killing Bloodsail pirates" },
  [369] = { "Gadgetzan", "Tanaris quests, killing Wastewander and Bloodsail pirates" },
  [470] = { "Ratchet", "Barrens quests, killing Bloodsail pirates" },
  [577] = { "Everlook", "Winterspring quests, killing Bloodsail pirates" },
  [72] = { "Stormwind", "Quests, and cloth donations to the city's cloth quartermaster" },
  [47] = { "Ironforge", "Quests, and cloth donations to the city's cloth quartermaster" },
  [69] = { "Darnassus", "Quests, and cloth donations to the city's cloth quartermaster" },
  [54] = { "Gnomeregan Exiles", "Quests, and cloth donations to the city's cloth quartermaster" },
  [76] = { "Orgrimmar", "Quests, and cloth donations to the city's cloth quartermaster" },
  [81] = { "Thunder Bluff", "Quests, and cloth donations to the city's cloth quartermaster" },
  [68] = { "Undercity", "Quests, and cloth donations to the city's cloth quartermaster" },
  [530] = { "Darkspear Trolls", "Quests, and cloth donations to the city's cloth quartermaster" },
}
local byName = {}
for id, w in pairs(R.WAYS) do byName[w[1]] = id end

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function R:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.reputationTracker ~= false end

function R:Label(s)
  return (_G and _G["FACTION_STANDING_LABEL" .. tostring(s)]) or FF:T(self.LABELS[s] or "?")
end

function R:Ways(e)
  local w = (e.id and self.WAYS[e.id]) or self.WAYS[byName[e.f] or 0]
  return w and FF:T(w[2]) or nil
end

-- read the reputation panel of the playing character: { f, id, s, v (into the level), m (level size) }
function R:Read()
  local out = {}
  if not GetNumFactions or not GetFactionInfo then return out end
  for i = 1, tonumber(plain(GetNumFactions())) or 0 do
    local name, _, s, bmin, bmax, bval, _, _, header, _, hasRep, _, _, id = GetFactionInfo(i)
    name, s = plain(name), tonumber(plain(s))
    if name and s and (not header or plain(hasRep)) then
      bmin, bmax, bval = tonumber(plain(bmin)) or 0, tonumber(plain(bmax)) or 0, tonumber(plain(bval)) or 0
      out[#out + 1] = { f = name, id = tonumber(plain(id)), s = s, v = math.max(0, bval - bmin), m = math.max(0, bmax - bmin) }
    end
  end
  return out
end

function R:Save()
  if not self:Enabled() or not FF.Advisor or not FF.Advisor.CharStore then return nil end
  local list = self:Read()
  if #list == 0 then return nil end
  local e = { list = list, t = time() }
  FF.Advisor:CharStore().reps = e
  return e
end

-- factions worth working on: Neutral to Revered, closest to the next level first
function R:Open(list)
  local out = {}
  for _, e in ipairs(list or {}) do
    if e.s >= 4 and e.s < 8 and e.m > 0 then out[#out + 1] = e end
  end
  table.sort(out, function(a, b)
    local pa, pb = a.v / a.m, b.v / b.m
    if pa ~= pb then return pa > pb end
    return a.f < b.f
  end)
  return out
end

function R:Mine()
  local cs = FF.Advisor and FF.Advisor.CharStore and FF.Advisor:CharStore()
  return cs and cs.reps and cs.reps.list or {}
end

-- one Overview line ("" when off or nothing known)
function R:Line()
  if not self:Enabled() then return "" end
  local e = self:Open(self:Mine())[1]
  if not e then return "" end
  return FF:T("Reputation: %s %s, %d%% to %s"):format(e.f, self:Label(e.s), math.floor(e.v / e.m * 100), self:Label(e.s + 1))
end

-- /ff rep
function R:Command()
  if not self:Enabled() then FF:Print(FF:T("The reputation tracker is off (Settings, Features).")); return end
  self:Save()
  local list = self:Mine()
  if #list == 0 then FF:Print(FF:T("No reputation known yet.")); return end
  FF:Print(FF:T("Reputation of this character (closest to the next level first):"))
  local shown = {}
  for _, e in ipairs(self:Open(list)) do
    shown[e] = true
    local ways = self:Ways(e)
    FF:Print(("  %s: %s %d/%d (%d to %s)%s"):format(e.f, self:Label(e.s), e.v, e.m, e.m - e.v, self:Label(e.s + 1), ways and (" - " .. ways) or ""))
  end
  for _, e in ipairs(list) do
    if not shown[e] then FF:Print(("  %s: %s"):format(e.f, self:Label(e.s))) end
  end
end

local function save() pcall(R.Save, R) end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "UPDATE_FACTION", save)
pcall(FF.On, FF, "PLAYER_LOGOUT", save)
