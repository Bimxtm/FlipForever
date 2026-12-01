-- FlipForever mount savings goal (switch mountGoal).
-- From level 20 until you can ride: the gold you still need for riding training and your first mount at
-- level 40, with the reputation discount (Honored or better with your home city) taken off. Paladins and
-- warlocks get their first mount from a class quest, so they need no gold. The Overview shows the
-- progress, /ff mount the details, and the app's Dashboard every character on every realm.
local FF = FlipForever
local MG = {}
FF.MountGoal = MG

MG.LEVEL = 40
MG.FROM = 20
MG.TRAINING = 900000  -- 90 gold, riding training at 40
MG.MOUNT = 100000     -- 10 gold, the cheapest racial mount
MG.DISCOUNT = 0.10    -- Honored or better with the trainer's and vendor's faction
MG.HONORED = 6
MG.FREE = { PALADIN = true, WARLOCK = true }
-- home faction per race (riding trainer and mount vendor)
MG.HOME = { Human = "Stormwind", Dwarf = "Ironforge", Gnome = "Gnomeregan Exiles", ["Night Elf"] = "Darnassus",
            NightElf = "Darnassus", Orc = "Orgrimmar", Troll = "Darkspear Trolls", Tauren = "Thunder Bluff",
            Undead = "Undercity", Scourge = "Undercity" }

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function MG:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.mountGoal ~= false end

-- true when the character already rides (Riding skill)
function MG:Rides()
  if GetNumSkillLines and GetSkillLineInfo then
    for i = 1, tonumber(plain(GetNumSkillLines())) or 0 do
      local name, header = GetSkillLineInfo(i)
      if not plain(header) and plain(name) == "Riding" then return true end
    end
  end
  return false
end

-- Honored or better with the race's home faction
function MG:Discounted(race)
  local home = race and self.HOME[race]
  if not home or not (FF.Reputation and FF.Reputation.Read) then return false end
  for _, e in ipairs(FF.Reputation:Read()) do
    if e.f == home then return e.s >= self.HONORED end
  end
  return false
end

-- the goal in copper: total cost, still needed, gold you have
function MG:Goal(money, discounted)
  local cost = self.TRAINING + self.MOUNT
  if discounted then cost = math.floor(cost * (1 - self.DISCOUNT)) end
  return cost, math.max(0, cost - (money or 0))
end

-- the playing character's goal: { cost, need, have, level, disc } or nil (off, too low, rides, class mount)
function MG:Read()
  if not self:Enabled() then return nil end
  local level = tonumber(plain(UnitLevel and UnitLevel("player"))) or 1
  local _, class = UnitClass("player")
  if level < self.FROM or self.FREE[plain(class) or ""] or self:Rides() then return nil end
  local _, race = UnitRace("player")
  local money = tonumber(plain(GetMoney and GetMoney())) or 0
  local disc = self:Discounted(plain(race))
  local cost, need = self:Goal(money, disc)
  return { cost = cost, need = need, have = money, level = level, disc = disc }
end

-- saved per character for the app (nil clears it once the character rides)
function MG:Save()
  if not FF.Advisor or not FF.Advisor.CharStore then return nil end
  local g = self:Read()
  local cs = FF.Advisor:CharStore()
  cs.mount = g and { cost = g.cost, need = g.need, level = g.level, t = time() } or nil
  return g
end

function MG:Text(g)
  if g.need <= 0 then
    if g.level >= self.LEVEL then return FF:T("Mount: you have the %s for riding and your first mount - see your riding trainer."):format(FF:Money(g.cost)) end
    return FF:T("Mount: the %s for level %d is saved."):format(FF:Money(g.cost), self.LEVEL)
  end
  local pct = math.floor(100 * math.min(g.have, g.cost) / g.cost)
  return FF:T("Mount: %d%% saved, %s still needed for level %d%s"):format(pct, FF:Money(g.need), self.LEVEL,
    g.disc and FF:T(" (Honored discount)") or "")
end

-- one Overview line ("" when nothing to show)
function MG:Line()
  local ok, g = pcall(self.Read, self)
  return (ok and g) and self:Text(g) or ""
end

-- /ff mount
function MG:Command()
  if not self:Enabled() then FF:Print(FF:T("The mount savings goal is off (Settings, Features).")); return end
  local _, class = UnitClass("player")
  if self.FREE[plain(class) or ""] then FF:Print(FF:T("Your first mount comes from your class quest at level %d; no gold needed."):format(self.LEVEL)); return end
  if self:Rides() then FF:Print(FF:T("You can ride already.")); return end
  local _, race = UnitRace("player")
  local money = tonumber(plain(GetMoney and GetMoney())) or 0
  local disc = self:Discounted(plain(race))
  local cost, need = self:Goal(money, disc)
  FF:Print(FF:T("Riding at level %d: training %s, mount %s%s = %s."):format(self.LEVEL, FF:Money(self.TRAINING), FF:Money(self.MOUNT),
    disc and FF:T(", 10% off at Honored") or "", FF:Money(cost)))
  if need > 0 then FF:Print(FF:T("Still needed: %s."):format(FF:Money(need))) else FF:Print(FF:T("You have enough gold.")) end
end

local function save() pcall(MG.Save, MG) end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "PLAYER_LEVEL_UP", save)
pcall(FF.On, FF, "PLAYER_LOGOUT", save)
