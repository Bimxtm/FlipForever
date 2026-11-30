-- FlipForever hearthstone tracker (switch hearthTracker).
-- Remembers where each character's hearthstone is set and when it is ready again (on login, when the
-- stone is bound or used, and on logout). The Overview names this realm's characters, the one you play
-- first; /ff hearth lists them all. The app's Dashboard shows every character on every realm.
local FF = FlipForever
local HS = {}
FF.Hearth = HS

HS.ITEM = 6948 -- Hearthstone

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function HS:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.hearthTracker ~= false end

-- seconds until the hearthstone is ready (0 = ready), nil when it is not in the bags
function HS:Remaining()
  local count = GetItemCount and tonumber(plain(GetItemCount(self.ITEM))) or 0
  if count <= 0 then return nil end
  local fn = (C_Container and C_Container.GetItemCooldown) or GetItemCooldown
  if not fn then return 0 end
  local start, duration = fn(self.ITEM)
  start, duration = tonumber(plain(start)) or 0, tonumber(plain(duration)) or 0
  if start <= 0 or duration <= 1.5 then return 0 end -- 1.5 s or less is only the global cooldown
  return math.max(0, start + duration - GetTime())
end

-- save the playing character's bind location and ready time
function HS:Save()
  if not self:Enabled() or not FF.Advisor or not FF.Advisor.CharStore then return nil end
  local loc = plain(GetBindLocation and GetBindLocation())
  if not loc or loc == "" then return nil end
  local left, now = self:Remaining(), time()
  local e = { loc = loc, t = now, has = left ~= nil, ready = left and math.floor(now + left + 0.5) or 0 }
  FF.Advisor:CharStore().hearth = e
  return e
end

-- every character on this realm with a known hearthstone, the one you play first, then by name:
-- { char, loc, left (seconds, 0 = ready), has }
function HS:List(now)
  now = now or time()
  local me, out = UnitName and UnitName("player"), {}
  for char, cs in pairs(FF:DB().chars or {}) do
    local e = type(cs) == "table" and cs.hearth
    if type(e) == "table" and e.loc then
      out[#out + 1] = { char = char, loc = e.loc, has = e.has ~= false, left = math.max(0, (e.ready or 0) - now), me = char == me }
    end
  end
  table.sort(out, function(a, b)
    if a.me ~= b.me then return a.me end
    return a.char < b.char
  end)
  return out
end

function HS:When(e)
  if not e.has then return FF:T("no stone in bags") end
  if e.left <= 0 then return FF:T("ready") end
  return FF:T("in %s"):format(FF.Cooldowns and FF.Cooldowns:Left(e.left) or (math.ceil(e.left / 60) .. " min"))
end

-- one Overview line ("" when off or nothing known)
function HS:Line(max)
  if not self:Enabled() then return "" end
  local parts = {}
  for i, e in ipairs(self:List()) do
    if i > (max or 3) then break end
    parts[#parts + 1] = ("%s %s (%s)"):format(e.char, e.loc, self:When(e))
  end
  if #parts == 0 then return "" end
  return FF:T("Hearthstone: ") .. table.concat(parts, ", ")
end

-- /ff hearth
function HS:Command()
  if not self:Enabled() then FF:Print(FF:T("The hearthstone tracker is off (Settings, Features).")); return end
  self:Save()
  local list = self:List()
  if #list == 0 then FF:Print(FF:T("No hearthstone known yet.")); return end
  FF:Print(FF:T("Hearthstones on this realm:"))
  for _, e in ipairs(list) do
    FF:Print(("  %s: %s, %s"):format(e.char, e.loc, self:When(e)))
  end
end

local function save() pcall(HS.Save, HS) end
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", save)
pcall(FF.On, FF, "HEARTHSTONE_BOUND", save)
pcall(FF.On, FF, "BAG_UPDATE_COOLDOWN", save)
pcall(FF.On, FF, "PLAYER_LOGOUT", save)
