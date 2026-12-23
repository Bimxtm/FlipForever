"""Addon tests: loads every addon file in a real Lua VM (lupa) with a mocked WoW API.
Run: python tests/test_addon.py   (needs: pip install lupa)"""
"""Load the addon in a real Lua VM with a mocked WoW API and drive scan/buy/sell flows."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent / "luapkg"))  # optional local copy: pip install --target tests/luapkg lupa
import lupa  # noqa: E402

ADDON = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent / "addon" / "FlipForever"
lua = lupa.LuaRuntime(unpack_returned_tuples=True)

MOCK = r"""
unpack = table.unpack
local timers = {}
NOW = 1800000000
function time(t) if t then return os.time(t) end return NOW end
function date(fmt, t) return os.date(fmt, t or NOW) end
TT_HOOKS = {}
Enum_TT = { Item = 0 }
TooltipDataProcessor = { AddTooltipPostCall = function(kind, fn) TT_HOOKS[kind] = fn end }
function GetTime() return NOW end
CLOCK = 0   -- mock time for C_Timer: timers keep their due time until it comes
C_Timer = { After = function(d, fn) table.insert(timers, {due = CLOCK + (d or 0), fn = fn}) end }
TICKERS = {}
function C_Timer.NewTicker(d, fn)
  local t = { fn = fn, cancelled = false }
  function t:Cancel() self.cancelled = true end
  table.insert(TICKERS, t)
  return t
end
-- fire every live ticker once (simulates `secs` seconds passing per call)
function RunTickers()
  for _, t in ipairs(TICKERS) do if not t.cancelled then t.fn() end end
end
function hooksecurefunc(tbl, name, hook)
  local orig = tbl[name]
  tbl[name] = function(...) local r = {orig(...)} hook(...) return table.unpack(r) end
end
function InCombatLockdown() return false end
function GetBindingAction(k) return "" end
SOUNDKIT = { RAID_WARNING = 8959, READY_CHECK = 8960 }
ALERTS = {}
function PlaySound(k) table.insert(ALERTS, "sound:" .. k) end
RaidWarningFrame = {}
ChatTypeInfo = { RAID_WARNING = {} }
function RaidNotice_AddMessage(f, text) table.insert(ALERTS, "rw:" .. text) end
function FlashClientIcon() table.insert(ALERTS, "flash") end
-- secure handler mock: compile the restricted snippet as plain Lua
WRAPS = {}
function SecureHandlerWrapScript(frame, script, header, body)
  local fn = assert(load("local self, button, down = ...; " .. body))
  WRAPS[frame] = WRAPS[frame] or {}
  WRAPS[frame][script] = fn
end
-- simulate a click: secure action, then the wrapped PostClick, then hooks
CASTS = {}
function ClickButton(frame, down)
  table.insert(CASTS, frame:GetAttribute("macrotext") or frame:GetAttribute("spell"))
  local w = WRAPS[frame] and WRAPS[frame].PostClick
  if w then w(frame, "LeftButton", down) end
  for _, h in ipairs(frame.hooks.PostClick or {}) do h(frame, "LeftButton", down) end
end
function GetCVarBool(name) return false end
TARGET = nil  -- {name=, ctype=, level=, class=, power=}
function UnitExists(u) return u == "target" and TARGET ~= nil or u == "player" end
function UnitCanAttack() return TARGET ~= nil end
function UnitCreatureType() return TARGET and TARGET.ctype end
function UnitClassification() return TARGET and TARGET.class or "normal" end
function UnitPowerType() return TARGET and TARGET.power or 1 end
COMBAT = false
function InCombatLockdown() return COMBAT end
function IsShiftKeyDown() return false end
C_Spell = { GetSpellTexture = function(name) return "icon:" .. tostring(name) end }
MODS = {}
function IsAltKeyDown() return MODS.alt end
function IsControlKeyDown() return MODS.ctrl end
function IsShiftKeyDown() return MODS.shift end
COMPARTMENT = {}
AddonCompartmentFrame = { RegisterAddon = function(self, info) table.insert(COMPARTMENT, info.text) end }
function RunTimers(maxd)
  local guard = 0
  -- run everything due within the next maxd seconds (including timers those schedule); later ones wait
  local limit = CLOCK + (maxd or 1e9)
  while guard < 10000 do
    guard = guard + 1
    table.sort(timers, function(a,b) return a.due < b.due end)
    local t = timers[1]
    if not t or t.due > limit then break end
    table.remove(timers, 1)
    if t.due > CLOCK then CLOCK = t.due end
    t.fn()
  end
  if maxd then CLOCK = limit end
end
function PendingTimers() return #timers end
function DropTimers() timers = {} end
printed = {}
function print(...) local p = {} for i=1,select('#',...) do p[#p+1]=tostring(select(i,...)) end table.insert(printed, table.concat(p," ")) end
function GetRealmName() return "Testrealm" end
function UnitFactionGroup() return "Horde" end
function UnitName() return "Tester" end
function UnitClass() return "Mage", "MAGE" end
PLEVEL = 22
function UnitLevel() return PLEVEL end
function UnitRace() return "Skyborne", "Skyborne" end
C_AddOns = { GetAddOnEnableState = function(name, char) return OREFARMER_ON and 2 or 0 end }
UISpecialFrames = {}
tinsert = table.insert
issecretvalue = function() return false end
-- spellbook (classic API)
KNOWN = { "Frostbolt", "Fireball", "Frost Nova" }
function GetNumSpellTabs() return 1 end
function GetSpellTabInfo(t) return "General", nil, 0, #KNOWN end
function GetSpellBookItemName(i) return KNOWN[i] end
-- gear: slot -> {id, name, quality, ilvl}
GEAR = { [16] = {id=100, name="Apprentice's Staff", q=1} , [5] = {id=101, name="Robe", q=2} }
ITEMNAMES = { [100] = "Apprentice's Staff", [101] = "Robe" }
function GetInventoryItemID(u, s) return GEAR[s] and GEAR[s].id end
function GetInventoryItemQuality(u, s) return GEAR[s] and GEAR[s].q end
function GetInventoryItemLink(u, s) return nil end
-- talents (classic): tab, index -> name, icon, tier, col, rank, max
TALENTS = { {"Improved Frostbolt", 5, 5}, {"Precision", 3, 3}, {"Frostbite", 3, 3}, {"Ice Shards", 1, 3}, {"Ice Lance", 0, 1} }
function GetNumTalentTabs() return 1 end
function GetNumTalents(tab) return #TALENTS end
function GetTalentInfo(tab, i) local t = TALENTS[i] return t[1], nil, 1, 1, t[2], t[3] end
UNSPENT = 2
function UnitCharacterPoints() return UNSPENT end
-- professions
PROFS = {}
function GetProfessions() return PROFS[1], PROFS[2] end
function GetProfessionInfo(idx) local p = PROFS_INFO[idx] return p[1], nil, p[2], 300 end
PROFS_INFO = {}
QUESTS = {}
C_QuestLog = { GetNumQuestLogEntries = function() return #QUESTS end, GetInfo = function(i) return { title = QUESTS[i] } end }
function GetMoney() return 1000000 end
ERR_AUCTION_SOLD_S = "A buyer has been found for your auction of %s."
ERR_AUCTION_EXPIRED_S = "Your auction of %s has expired."
SlashCmdList = {}
Enum = { AuctionHouseSortOrder = { Price = 0 }, TooltipDataType = { Item = 0 } }
NUM_BAG_SLOTS = 4

local frames = {}
local function newFrame()
  local f = { events = {}, shown = true }
  function f:RegisterEvent(e) self.events[e] = true end
  function f:SetScript(k, fn) self[k] = fn end
  local noop = function() end
  setmetatable(f, { __index = function(t, k)
    if type(k) == "string" and k:match("^Create") and k ~= "CreateFontString" then
      return function() return newFrame() end
    end
    return function(self, ...) return nil end
  end })
  f.Show = function(self) self.shown = true end
  f.Hide = function(self) self.shown = false end
  f.IsShown = function(self) return self.shown end
  f.CreateFontString = function() return setmetatable({}, { __index = function() return function() end end }) end
  f.SetText = function(self, t) self.text = t end
  f.SetEnabled = function(self, e) self.enabled = e end
  f.attrs = {}
  f.SetAttribute = function(self, k, v) self.attrs[k] = v end
  f.GetAttribute = function(self, k) return self.attrs[k] end
  f.hooks = {}
  f.HookScript = function(self, script, fn) self.hooks[script] = self.hooks[script] or {} table.insert(self.hooks[script], fn) end
  f.SetTexture = function(self, t) self.texture = t end
  f.SetChecked = function(self, v) self.checked = v and true or false end
  f.GetChecked = function(self) return self.checked end
  f.SetScript = function(self, k, fn) self[k] = fn end
  f.GetWidth = function() return 140 end
  f.CreateTexture = function() return newFrame() end
  table.insert(frames, f)
  return f
end
function CreateFrame(kind, name, parent, template)
  local f = newFrame()
  if name then _G[name] = f end
  if parent then f.GetParent = function() return parent end end
  return f
end
UIParent = newFrame()
Minimap = newFrame()
AuctionHouseFrame = newFrame()
function ClearOverrideBindings() end
function SetOverrideBindingClick(...) LAST_BIND = {...} end
function Fire(event, ...)
  for _, f in ipairs(frames) do
    if f.events[event] and f.OnEvent then f.OnEvent(f, event, ...) end
  end
end

-- auction house mock
calls = {}
local function rec(name) return function(...) table.insert(calls, {name, ...}) end end
REPL = {}
COMMODITY = {}  -- itemID -> rows
C_AuctionHouse = {
  ReplicateItems = rec("ReplicateItems"),
  GetNumReplicateItems = function() return #REPL end,
  GetReplicateItemInfo = function(i)
    local r = REPL[i + 1]
    if not r then error("replicate index out of range " .. i) end
    return r.name, nil, r.count, 1, true, 1, 0, 0, 0, r.buyout, 0, false, nil, "x", "x", 0, r.id, true
  end,
  SendSearchQuery = function(key, sorts, sep) table.insert(calls, {"SendSearchQuery", key.itemID}) end,
  MakeItemKey = function(id) return { itemID = id, itemLevel = 0, itemSuffix = 0 } end,
  IsThrottledMessageSystemReady = function() return true end,
  GetNumCommoditySearchResults = function(id) return #(COMMODITY[id] or {}) end,
  GetCommoditySearchResultInfo = function(id, i) return COMMODITY[id][i] end,
  StartCommoditiesPurchase = rec("StartCommoditiesPurchase"),
  ConfirmCommoditiesPurchase = rec("ConfirmCommoditiesPurchase"),
  CancelCommoditiesPurchase = rec("CancelCommoditiesPurchase"),
  PlaceBid = rec("PlaceBid"),
  PostCommodity = rec("PostCommodity"),
  PostItem = rec("PostItem"),
  CalculateCommodityDeposit = function(id, d, q) return 15 * q end,
  IsSellItemValid = function() return true end,
  GetItemKeyInfo = function() return nil end,
}
C_Item = { GetItemNameByID = function(id) return ITEMNAMES and ITEMNAMES[id] end, GetItemCount = function(id) return BAGCOUNT[id] or 0 end }
BAGCOUNT = {}
BAGS = {}  -- [bag][slot] = {itemID=, stackCount=}
C_Container = {
  GetContainerNumSlots = function(bag) return 16 end,
  GetContainerItemInfo = function(bag, slot) return BAGS[bag] and BAGS[bag][slot] end,
}
ItemLocation = { CreateFromBagAndSlot = function(self, b, s) return { bag = b, slot = s } end }
function GetInboxNumItems() return #INBOX end
INBOX = {}
function GetInboxInvoiceInfo(i) local m = INBOX[i] if m.kind == "none" then return nil end return m.kind or "seller", m.name, "Buyer", m.bid, m.bid, m.dep, m.cut, 0, 0, 0, m.count end
function GetInboxHeaderInfo(i) local m = INBOX[i] return nil, nil, "AH", "Sold", m.money or (m.bid - (m.cut or 0)), m.cod or 0, m.daysLeft, m.items end
TAKEN = {}
-- the server hands the money over a moment later; the sale mail then disappears
function TakeInboxMoney(i) local m = INBOX[i] table.insert(TAKEN, m.name) C_Timer.After(0.3, function() for k, x in ipairs(INBOX) do if x == m then table.remove(INBOX, k) break end end end) end
"""
lua.execute(MOCK)
toc = (ADDON / "FlipForever.toc").read_text(encoding="utf-8").splitlines()
files = [l.strip() for l in toc if l.strip().endswith(".lua")]
print("load order from TOC:", files)
assert len(files) == len(set(f.lower() for f in files)), "a file is listed twice in the TOC (the game warns: Duplicate File Load)"
shared_ns = lua.table()   # WoW gives every file of one addon the same private table
for f in files:
    src = (ADDON / f.replace("\\", "/")).read_text(encoding="utf-8")
    fn = lua.eval("function(src, name) local f, err = load(src, '@'..name) if not f then error(err) end return f end")(src, f)
    fn("FlipForever", shared_ns)
print("all files compile and load")

L = lua.eval
lua.execute("""
Fire("ADDON_LOADED", "FlipForever")
AUTO_SHIPPED = FlipForever.Auto.AVAILABLE
FlipForever.Auto.AVAILABLE = true             -- the autopilot is off for players, but its code stays tested
FlipForeverDB.settings.livePlanning = false   -- in-game planning is tested on its own (Beta 4 block)
FlipForeverDB.settings.combatSmart = false    -- the step mode is tested first; smart mode has its own block
Fire("PLAYER_LOGIN")
Fire("AUCTION_HOUSE_SHOW")
""")

# --- full scan
lua.execute("""
REPL = {
  {name="Linen Cloth", id=2589, count=20, buyout=20*50},
  {name="Linen Cloth", id=2589, count=10, buyout=10*40},
  {name="Linen Cloth", id=2589, count=40, buyout=40*70},
  {name="Copper Ore", id=2770, count=5, buyout=5*100},
}
FlipForeverDB.lastReplicate = 0
FlipForever.Scan:StartFull()
Fire("REPLICATE_ITEM_LIST_UPDATE")
for i = 1, 6 do RunTickers() end
RunTimers(5)
""")
db = L("FlipForeverDB.realms['Testrealm - Horde']")
if not db.scans[1]:
    print("DEBUG busy:", L("FlipForever.Scan.busy"), "| status:", L("FlipForever.status"), "| printed:", list(L("printed").values()),
          "| watch:", L("FlipForever.Scan.watch and FlipForever.Scan.watch.stable"), "| tickers:", L("#TICKERS"))
print("scan:", db.scans[1].src, db.scans[1].d, "| names:", db.names[2589])
assert db.scans[1].src == "full"
assert "2589:40:50:70:3" in db.scans[1].d, db.scans[1].d

# --- buy flow (commodity)
lua.execute("""
FlipForever_Plan = { generated = 123, realm = "Testrealm - Horde", duration = 2,
  buy = { {id=2589, max=60, qty=25, exp=80}, {id=2770, max=50, qty=5, exp=90} },
  sell = { {id=2589, floor=60, normal=80, ceil=130} } }
COMMODITY[2589] = {
  {unitPrice=40, quantity=10, containsOwnerItem=false},
  {unitPrice=50, quantity=20, containsOwnerItem=false},
  {unitPrice=70, quantity=40, containsOwnerItem=false},
}
COMMODITY[2770] = { {unitPrice=100, quantity=5} }
calls = {}
FlipForever.Trader:Primary()      -- idle -> start buying -> search
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
T = L("FlipForever.Trader")
print("after search:", T.state, T.pending.qty, T.pending.cost, "| button:", L("FlipForever.Trader:ButtonText()"))
assert T.state == "ready_commodity" and T.pending.qty == 25 and T.pending.cost == 10 * 40 + 15 * 50
lua.execute("""
FlipForever.Trader:Primary()                 -- start purchase
Fire("COMMODITY_PRICE_UPDATED", 46, 1150)
""")
print("quote:", T.state, L("FlipForever.Trader:ButtonText()"))
assert T.state == "confirm_commodity"
lua.execute("""
FlipForever.Trader:Primary()                 -- confirm
Fire("COMMODITY_PURCHASE_SUCCEEDED")
RunTimers(1)
""")
log = db.log
print("logged:", log[1].e, log[1].q, log[1].p, log[1].exp, "| state:", T.state, "searching for", T.searchID)
assert log[1].e == "buy" and log[1].q == 25 and log[1].p == 46
# second item: too expensive -> skipped, list done
lua.execute("""
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2770)
""")
print("after copper:", T.state, L("FlipForever.status"))
assert T.state == "idle"

# --- sell flow
lua.execute("""
BAGS[0] = { [3] = {itemID=2589, stackCount=20}, [4] = {itemID=2589, stackCount=5} }
BAGCOUNT[2589] = 25
COMMODITY[2589] = {
  {unitPrice=75, quantity=10, containsOwnerItem=false},
  {unitPrice=90, quantity=20, containsOwnerItem=false},
}
calls = {}
FlipForever.Trader:StartSelling()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("sell:", T.state, L("FlipForever.Trader:ButtonText()"), L("FlipForever.status"))
assert T.state == "ready_post" and T.pending.unit == 74 and T.pending.qty == 25
lua.execute("""
FlipForever.Trader:Primary()
Fire("AUCTION_HOUSE_AUCTION_CREATED", 99)
""")
c = L("calls[#calls]")
print("post call:", c[1], c[3], c[4], c[5], "| log:", db.log[2].e, db.log[2].q, db.log[2].p, db.log[2].dep)
assert c[1] == "PostCommodity" and c[4] == 25 and c[5] == 74 and db.log[2].dep == 375

# floor respected
lua.execute("""
COMMODITY[2589] = { {unitPrice=55, quantity=10, containsOwnerItem=false} }
FlipForever.Trader:StartSelling()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("below floor:", T.state, db.log[3].e)
assert db.log[3].e == "hold"

# --- sold / expired chat + invoice
lua.execute("""
Fire("CHAT_MSG_SYSTEM", "A buyer has been found for your auction of Linen Cloth.")
Fire("CHAT_MSG_SYSTEM", "Your auction of Linen Cloth has expired.")
INBOX = { {name="Linen Cloth", bid=1850, dep=375, cut=92, count=25, daysLeft=29.9} }
Fire("MAIL_INBOX_UPDATE")
Fire("MAIL_INBOX_UPDATE")
""")
n = L("#FlipForeverDB.realms['Testrealm - Horde'].log")
kinds = [db.log[i].e for i in range(1, n + 1)]
print("log kinds:", kinds, "| sold id:", db.log[4].id)
assert kinds == ["buy", "post", "hold", "sold", "expired", "invoice"], kinds
assert db.log[4].id == 2589

# keybind + slash
lua.execute('SlashCmdList.FLIPFOREVER("key SPACE")')
print("bind:", L("LAST_BIND[3]"), L("LAST_BIND[4]"))
errors = [p for p in L("printed").values() if "error" in p.lower()]
print("addon errors printed:", errors)
assert not errors
# --- budget is a hard cap
lua.execute("""
FlipForever_Plan = { generated = 456, realm = "Testrealm - Horde", budget = 1000,
  buy = { {id=2589, max=60, qty=25, exp=80} }, sell = {} }
COMMODITY[2589] = {
  {unitPrice=40, quantity=10}, {unitPrice=50, quantity=20},
}
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("budget:", T.state, T.pending.qty, T.pending.cost)
assert T.state == "ready_commodity" and T.pending.qty == 22 and T.pending.cost == 1000
lua.execute("""
FlipForever.Trader:Primary()
Fire("COMMODITY_PRICE_UPDATED", 45, 1000)
FlipForever.Trader:Primary()
Fire("COMMODITY_PURCHASE_SUCCEEDED")
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("after budget spent:", T.state, "|", L("FlipForever.status"))
spent = L("FlipForeverDB.realms['Testrealm - Horde'].charProgress.Tester.spent")
print("spent:", spent, "of 1000")
assert T.state == "idle" and spent == 990
lua.execute("FlipForever.Trader:StartBuying() RunTimers(1) Fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2589)")
print("restart with 10c left:", T.state, "|", L("FlipForever.status"))
assert T.state == "idle"
# --- gold reserve: 20% of the gold at the start, never below 20g; purchases sized to what is left
lua.execute("""
OLD_MONEY = GetMoney
GetMoney = function() return 300000 end   -- 30g: reserve = max(6g, min(20g, half = 15g)) = 15g, 15g spendable
FlipForever_Plan = { generated = 901, realm = "Testrealm - Horde", budget = 10000000,
  buy = { {id=2589, max=6000, qty=50, exp=8000} }, sell = {} }
COMMODITY[2589] = { {unitPrice=4000, quantity=40} }
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("reserve:", T.state, T.pending and T.pending.qty, L("FlipForever.Trader.reserve"))
assert T.state == "ready_commodity" and T.pending.qty == 37 and L("FlipForever.Trader.reserve") == 150000
lua.execute("""
local T = FlipForever.Trader
-- little gold: the 20g minimum never takes more than half; 0.9g -> 0.45g kept; bigger gold: 20% wins
RSMALL = T:Reserve(9000) .. "," .. T:Reserve(2000000) .. "," .. T:Reserve(0)
-- Settings buttons step through shares and minimums and wrap around
local s = FlipForeverDB.settings
local p1, p2 = T:NextReservePct(), T:NextReservePct()
s.reservePct = 0.5
local p3 = T:NextReservePct()
local m1 = T:NextReserveMin()
s.reserveMin = 1000000
local m2 = T:NextReserveMin()
RSTEP = p1 .. "," .. p2 .. "," .. p3 .. "," .. m1 .. "," .. m2
s.reservePct, s.reserveMin = nil, nil
""")
print("reserve small/steps:", L("RSMALL"), L("RSTEP"))
assert L("RSMALL") == "4500,400000,0" and L("RSTEP") == "0.3,0.5,0,500000,0", (L("RSMALL"), L("RSTEP"))
lua.execute("""
GetMoney = function() return 150500 end
FlipForever.Trader.state = "idle"
FlipForever.Trader:EvaluateBuy(COMMODITY[2589])
""")
print("reserve reached:", T.state, "|", L("FlipForever.status"))
assert T.state == "idle" and "reserve" in L("FlipForever.status")
lua.execute("""
FlipForeverDB.settings.goldReserve = false
GetMoney = function() return 300000 end
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("reserve off:", T.state, T.pending and T.pending.qty)
assert T.state == "ready_commodity" and T.pending.qty == 40
lua.execute("""
FlipForever.Trader:Stop()
SlashCmdList.FLIPFOREVER("reserve 30 50")
RS = tostring(FlipForeverDB.settings.goldReserve) .. "," .. FlipForeverDB.settings.reservePct .. "," .. FlipForeverDB.settings.reserveMin
SlashCmdList.FLIPFOREVER("reserve 10 50s")
RS = RS .. "|" .. FlipForeverDB.settings.reserveMin
SlashCmdList.FLIPFOREVER("reserve 10 1.5")
RS = RS .. "|" .. FlipForeverDB.settings.reserveMin
FlipForever.Trader:NextReserveMin()
RS = RS .. "|" .. FlipForeverDB.settings.reserveMin
FlipForeverDB.settings.goldReserve, FlipForeverDB.settings.reservePct, FlipForeverDB.settings.reserveMin = nil, nil, nil
GetMoney = OLD_MONEY
""")
print("/ff reserve:", L("RS"))
assert L("RS") == "true,0.3,500000|5000|15000|50000", L("RS")
# --- bag space: 3 free slots, 2 kept -> one stack of 20; 2 free -> stops; switch off -> no limit; /ff bags
lua.execute("""
OLD_MONEY, OLD_FREE, OLD_INFO = GetMoney, C_Container.GetContainerNumFreeSlots, C_Item.GetItemInfo
GetMoney = function() return 100000000 end
FREE_SLOTS = 3
C_Container.GetContainerNumFreeSlots = function(bag) if bag == 0 then return FREE_SLOTS, 0 end if bag == 1 then return 9, 8 end return 0, 0 end
C_Item.GetItemInfo = function(id) return "Item", nil, 1, 1, 1, "", "", 20 end
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
BS1 = FlipForever.Trader.pending and FlipForever.Trader.pending.qty or 0
FlipForever.Trader:Stop()
FREE_SLOTS = 2
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
BS2 = FlipForever.Trader.state .. ":" .. FlipForever.status
FlipForever.Trader:Stop()
FlipForeverDB.settings.bagSpace = false
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
BS3 = FlipForever.Trader.pending and FlipForever.Trader.pending.qty or 0
FlipForever.Trader:Stop()
FlipForeverDB.settings.bagSpace = nil
SlashCmdList.FLIPFOREVER("bags 4")
BS4 = FlipForeverDB.settings.bagKeepFree
FlipForeverDB.settings.bagKeepFree = nil
GetMoney, C_Container.GetContainerNumFreeSlots, C_Item.GetItemInfo = OLD_MONEY, OLD_FREE, OLD_INFO
""")
print("bag space:", L("BS1"), "|", L("BS2"), "|", L("BS3"), "|", L("BS4"))
assert L("BS1") == 20 and "bags are nearly full" in L("BS2") and L("BS3") == 40 and L("BS4") == 4
# --- fast flips: 300 cheaper units ahead of a 10/day item (5/day for us = 60 days) -> skipped
lua.execute("""
OLD_MONEY = GetMoney
GetMoney = function() return 100000000 end
FlipForever_Plan = { generated = 902, realm = "Testrealm - Horde", budget = 10000000, hold = 2,
  buy = { {id=2589, max=500, qty=10, exp=1000, vol=10} }, sell = {} }
COMMODITY[2589] = { {unitPrice=400, quantity=10}, {unitPrice=900, quantity=300}, {unitPrice=1000, quantity=50} }
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("slow queue:", T.state, "|", L("FlipForever.status"))
assert T.state == "idle"
lua.execute("""
FlipForever_Plan.buy[1].vol = 400   -- 300 ahead at 200/day for us: 1.5 days, fine
FlipForever_Plan.generated = 903
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
""")
print("fast queue:", T.state, T.pending and T.pending.qty)
assert T.state == "ready_commodity" and T.pending.qty == 10
lua.execute("""
FlipForever.Trader:Stop()
FlipForever_Plan.buy[1].vol = 10
FlipForever_Plan.generated = 904
FlipForeverDB.settings.fastFlips = false
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
FS = FlipForever.Trader.state
FlipForever.Trader:Stop()
FlipForeverDB.settings.fastFlips = nil
GetMoney = OLD_MONEY
""")
print("fast flips off:", L("FS"))
assert L("FS") == "ready_commodity"
# --- disenchant values: green armor ilvl 28 -> Soul Dust 75% x1.5, Greater Astral 20% x1.5, Large Glimmering 5%
lua.execute("""
OLD_INFO = C_Item.GetItemInfo
DE_ITEMS = { [9001] = { 2, 28, 4 }, [9002] = { 2, 28, 2 }, [9003] = { 3, 33, 4 }, [9004] = { 1, 28, 4 }, [9005] = { 2, 28, 7 } }
C_Item.GetItemInfo = function(id) local it = DE_ITEMS[id] if it then return "Item " .. id, "link", it[1], it[2], 1, "", "", 1, "", "", 1, it[3] end if OLD_INFO then return OLD_INFO(id) end end
local db = FlipForever:DB()
db.scans[#db.scans + 1] = { t = 9999999990, d = "11083:900:1000:50:5,11082:2900:3000:20:3,11084:3900:4000:10:2,11138:7900:8000:10:2,9001:500:1500:3:2,9002:3000:3500:1:1,9003:4000:9000:1:1" }
DEV = {}
for _, id in ipairs({9001, 9002, 9003, 9004, 9005}) do DEV[#DEV + 1] = tostring(FlipForever.Disenchant:Value(id)) end
DEV = table.concat(DEV, ",")
DEL = FlipForever.Disenchant:BuyList()
DETIP = {}
for _, l in ipairs(FlipForever.Tooltip:Lines(9001)) do DETIP[#DETIP + 1] = l[1] .. " = " .. l[2] end
DETIP = table.concat(DETIP, " | ")
FlipForeverDB.settings.disenchant = false
DEOFF = FlipForever.Tooltip:Lines(9001)
DEOFF = #DEOFF
FlipForeverDB.settings.disenchant = nil
""")
# armor: 0.75*1.5*1000 + 0.2*1.5*3000 + 0.05*4000 = 1125+900+200 = 2225; weapon: 0.2*1.5*1000 + 0.75*1.5*3000 + 200 = 3875
# blue ilvl 33: one Small Glowing Shard = 8000; white and non-gear: nothing
print("disenchant values:", L("DEV"), "| buy list:", L("#DEL"), L("DEL[1] and DEL[1].id"), "| tooltip:", L("DETIP"), "| off:", L("DEOFF"))
assert L("DEV") == "2225,3875,8000,nil,nil"
# listed below value - 15%: 9003 (4000 < 6800), 9001 (500 < 1891), 9002 (3000 < 3293); biggest gain first
assert L("#DEL") == 3 and L("DEL[1].id") == 9003 and L("DEL[2].id") == 9001 and L("DEL[3].id") == 9002
assert "disenchants for = ~" in L("DETIP") and "more than the item" in L("DETIP")
lua.execute("C_Item.GetItemInfo = OLD_INFO; table.remove(FlipForever:DB().scans)")
# --- best time to post: 6 sales of item 7777, 5 of them between 19:00 and 22:59
lua.execute("""
local log = FlipForever:DB().log
BP_START = #log
for _, h in ipairs({19, 20, 20, 21, 22, 9}) do
  log[#log + 1] = { e = "invoice", id = 7777, q = 1, gross = 100, t = os.time({ year = 2026, month = 11, day = 20, hour = h, min = 10 }) }
end
local b = FlipForever:BestPostHours(7777)
BP = b and (b.text .. "," .. tostring(b.own)) or "nil"
FlipForeverDB.settings.bestPostTime = false
BP_OFF = tostring(FlipForever:BestPostHours(7777))
FlipForeverDB.settings.bestPostTime = nil
BP_TIP = {}
for _, l in ipairs(FlipForever.Tooltip:Lines(7777)) do BP_TIP[#BP_TIP + 1] = l[1] .. " = " .. l[2] end
BP_TIP = table.concat(BP_TIP, " | ")
while #log > BP_START do table.remove(log) end
""")
print("best post time:", L("BP"), "| off:", L("BP_OFF"), "| tooltip:", L("BP_TIP"))
assert L("BP") == "19:00-23:00,true" and L("BP_OFF") == "nil" and "your sales peak = 19:00-23:00" in L("BP_TIP")
# --- first-scan mode: price judged live from the listing ladder
lua.execute("""
FlipForever_Plan = { generated = 789, realm = "Testrealm - Horde", budget = 100000, cut = 0.05,
  buy = { {id=4306, gap=0.25, qty=50, max=2000}, {id=4338, gap=0.25, qty=50} }, sell = {} }
-- Silk: 8 cheap units at 300, then the wall at ~1000
COMMODITY[4306] = {
  {unitPrice=300, quantity=8}, {unitPrice=980, quantity=40}, {unitPrice=1000, quantity=200}, {unitPrice=1100, quantity=100},
}
-- Mageweave: no gap at all
COMMODITY[4338] = { {unitPrice=500, quantity=100}, {unitPrice=510, quantity=100} }
FlipForever.Trader:StartBuying()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 4306)
""")
print("gap:", T.state, T.pending and T.pending.qty, T.target.liveMax, T.target.liveExp, "|", L("FlipForever.status"))
# ref = 30% of 348 units -> 1000; live max = 1000*0.95/1.25 = 760 -> only the 8 @300
assert T.state == "ready_commodity" and T.pending.qty == 8 and T.target.liveMax == 760
lua.execute("""
FlipForever.Trader:Primary()
Fire("COMMODITY_PRICE_UPDATED", 300, 2400)
FlipForever.Trader:Primary()
Fire("COMMODITY_PURCHASE_SUCCEEDED")
RunTimers(1)
COMMODITY[4306] = { {unitPrice=980, quantity=40}, {unitPrice=1000, quantity=200} }
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 4306)
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 4338)
""")
n = L("#FlipForeverDB.realms['Testrealm - Horde'].log")
last = db.log[n]
print("gap buy logged:", last.e, last.q, last.p, "exp", last.exp, "| state:", T.state)
assert last.e == "buy" and last.q == 8 and last.p == 300 and last.exp == 1000 and T.state == "idle"

# selling the silk: no rule in plan.sell -> added from the buy; floor from cost
lua.execute("""
BAGS[1] = { [1] = {itemID=4306, stackCount=8} }
BAGCOUNT[4306] = 8
COMMODITY[4306] = { {unitPrice=975, quantity=40} }
FlipForever.Trader:StartSelling()
RunTimers(1)
""")
print("sell target:", T.target and T.target.id)
lua.execute('Fire("COMMODITY_SEARCH_RESULTS_UPDATED", T and 4306 or 4306)')
print("sell silk:", T.state, T.pending and T.pending.unit)
assert T.state == "ready_post" and T.pending.unit == 974
lua.execute("""
FlipForever.Trader:Stop()
COMMODITY[4306] = { {unitPrice=310, quantity=40} }
FlipForever.Trader:StartSelling()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 4306)
""")
n = L("#FlipForeverDB.realms['Testrealm - Horde'].log")
print("market crashed below cost:", T.state, db.log[n].e)
assert db.log[n].e == "hold"
# --- shared cooldown: a second full scan inside 15 min is refused for autopilot
lua.execute("calls = {}")
started = L("(FlipForever.Scan:StartFull(true))")
wait = L("select(2, FlipForever.Scan:StartFull(true))")
print("auto scan inside cooldown:", started, "wait", wait)
assert started is False and wait > 800
# Auctioneer's own request time counts too
lua.execute("FlipForeverDB.lastReplicate = 0; AucAdvancedData = { ForeverReplicateRequested = time() - 60 }")
print("Auctioneer scanned 1 min ago -> wait", L("select(2, FlipForever.Scan:StartFull(true))"))
assert L("select(2, FlipForever.Scan:StartFull(true))") > 800
lua.execute("AucAdvancedData = nil")

# --- piggyback: another addon's replicate scan is read too
lua.execute("""
FlipForeverDB.lastReplicate = 0
local before = #FlipForeverDB.realms['Testrealm - Horde'].scans
REPL = { {name="Iron Ore", id=2772, count=10, buyout=10*700} }
C_AuctionHouse.ReplicateItems()          -- called by 'another addon' (not flagged as ours)
PIGGY_BUSY = FlipForever.Scan.busy
Fire("REPLICATE_ITEM_LIST_UPDATE")
for i = 1, 6 do RunTickers() end
RunTimers(5)
PIGGY_ADDED = #FlipForeverDB.realms['Testrealm - Horde'].scans - before
""")
print("external scan: busy while waiting =", L("PIGGY_BUSY"), "| scans added:", L("PIGGY_ADDED"))
assert L("PIGGY_BUSY") == "external" and L("PIGGY_ADDED") == 1

# --- autopilot: searches every minute, alerts on a deal, yields to other addons, pauses for scans
lua.execute("""
FlipForever_Plans = nil
FlipForever_Plan = { generated = 999, realm = "Testrealm - Horde", budget = 100000, cut = 0.05,
  buy = { {id=4306, gap=0.25, qty=50} }, sell = {} }
COMMODITY[4306] = { {unitPrice=300, quantity=5}, {unitPrice=1000, quantity=300} }
FlipForever.Trader:Stop()
ALERTS = {}
FlipForever.needReload = nil
FlipForeverDB.settings.reloadAfterScan = false   -- this block tests autopilot without the reload pause
FlipForever.Auto:SetEnabled(true)
FlipForever.Auto.nextScan = time() + 9999
FlipForever.Auto.lastExternal = 0
RunTickers()                      -- autopilot tick -> starts a sweep
RunTimers(1)                      -- search sent
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 4306)
RunTickers()
""")
print("auto deal:", L("FlipForever.Trader.state"), "| phase:", L("FlipForever.Auto.phase"), "| alerts:", list(L("ALERTS").values()))
alerts = list(L("ALERTS").values())
assert L("FlipForever.Trader.state") == "ready_commodity" and L("FlipForever.Auto.phase") == "deal"
assert any(a.startswith("sound:") for a in alerts) and any(a.startswith("rw:FLIP FOUND") for a in alerts) and "flash" in alerts

# deal ignored -> stays waiting; skip it, sweep ends, next check scheduled ~60s out
lua.execute("""
FlipForever.Trader:Skip()
RunTickers()
""")
nxt = L("FlipForever.Auto.nextSearch - time()")
print("after sweep: state", L("FlipForever.Trader.state"), "next search in", nxt)
assert L("FlipForever.Trader.state") == "idle" and 55 <= nxt <= 60

# another addon / the user sends a query -> autopilot steps aside
lua.execute("""
FlipForever.Auto.nextSearch = 0
C_AuctionHouse.SendSearchQuery({itemID=1}, {}, true)   -- e.g. Auctionator
RunTickers()
""")
print("after external query: phase", L("FlipForever.Auto.phase"), "trader", L("FlipForever.Trader.state"))
assert L("FlipForever.Auto.phase") == "yield" and L("FlipForever.Trader.state") == "idle"

# scan due -> scan starts, searching paused until it finishes
lua.execute("""
FlipForever.Auto.lastExternal = 0
FlipForever.Auto.nextScan = 0
FlipForeverDB.lastReplicate = 0
REPL = { {name="Silk Cloth", id=4306, count=20, buyout=20*900} }
RunTickers()
SCAN_PHASE = FlipForever.Auto.phase
SCAN_BUSY = FlipForever.Scan.busy
RunTickers()
SCAN_PHASE2 = FlipForever.Auto.phase
SEARCHING_DURING = FlipForever.Trader.state
Fire("REPLICATE_ITEM_LIST_UPDATE")
for i = 1, 6 do RunTickers() end
RunTimers(5)
RunTickers()
""")
print("scan: phase", L("SCAN_PHASE"), L("SCAN_PHASE2"), "| busy", L("SCAN_BUSY"), "| trader during scan:", L("SEARCHING_DURING"),
      "| after: next scan in", L("FlipForever.Auto.nextScan - time()"), "phase", L("FlipForever.Auto.phase"))
assert L("SCAN_PHASE") == "scanning" and L("SCAN_PHASE2") == "scanning" and L("SEARCHING_DURING") == "idle"
assert L("FlipForever.Auto.nextScan - time()") >= 1795 and L("FlipForever.Scan.busy") is None
assert L("FlipForever.Auto.phase") == "searching"   # searches resume right after the scan

# key conflict with Auctionator
lua.execute('AUCTIONATOR_CONFIG = { selling_post_shortcut = "SPACE" }; printed = {}; FlipForeverDB.settings.key = nil')
lua.execute('SlashCmdList.FLIPFOREVER("key SPACE")')
print("key SPACE:", L("printed[#printed]"), "| saved:", L("FlipForeverDB.settings.key"))
assert "Auctionator" in L("printed[#printed]") and L("FlipForeverDB.settings.key") != "SPACE"
lua.execute('SlashCmdList.FLIPFOREVER("key CTRL-SPACE")')
assert L("FlipForeverDB.settings.key") == "CTRL-SPACE"
lua.execute("FlipForever.Auto:SetEnabled(false)")

# --- advisor: level 22 Skyborne Frost mage, 2 unspent points, white staff, empty bag slots, no professions
lua.execute("""
UnitName = function() return 'Tester' end
BAGS = {}
C_Container.GetContainerNumSlots = function(bag) if bag >= 3 then return 0 end return 16 end  -- 2 empty bag slots
FlipForever.Advisor:Show()
ADV = {}
for i, r in ipairs(FlipForever.Advisor.last) do ADV[i] = r.text:gsub('|T.-|t%s*', ''):gsub('|c%x%x%x%x%x%x%x%x', ''):gsub('|r', '') end
""")
adv = list(L("ADV").values())
print("ADVISOR (level 22 mage):")
for a in adv: print("   -", a)
assert any("Spend 2 talent points" in a and "Ice Shards +2" in a for a in adv), "talent advice"

# --- advisor: where talent points go, across talents, tiers and trees
lua.execute("""
local AD = FlipForever.Advisor
local oT, oN, oI, oTab = GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo
local TREES = {
  { name = "Holy", t = { {"Divine Strength", 1, 0, 5}, {"Divine Intellect", 1, 0, 5} } },
  { name = "Retribution", t = { {"Benediction", 1, 3, 5}, {"Improved Judgement", 2, 0, 2}, {"Seal of Command", 3, 0, 1} } },
}
GetNumTalentTabs = function() return #TREES end
GetNumTalents = function(tab) return #TREES[tab].t end
GetTalentInfo = function(tab, i) local t = TREES[tab].t[i] return t[1], nil, t[2], 1, t[3], t[4] end
GetTalentTabInfo = function(tab) return TREES[tab].name end
local build = { name = "Ret", keyOnly = true, talents = { {"Seal of Command", 1}, {"Improved Judgement", 2}, {"Benediction", 5} } }
local plan, left = AD:SpendPlan(build, 6, 30)
local s = {}
for _, o in ipairs(plan) do s[#s + 1] = AD:SpendText(o) end
SPEND = table.concat(s, "; ") .. " | left " .. left
-- not enough points in the tree yet for tier 3: Seal of Command waits
plan, left = AD:SpendPlan(build, 1, 30)
SPEND1 = AD:SpendText(plan[1]) .. " | left " .. left
-- an ordered build hands out points in its order and stops at the minimum level
local ordered = { name = "Ord", talents = { {"Divine Strength", 2}, {"Benediction", 5}, {"Seal of Command", 1, 40} } }
plan, left = AD:SpendPlan(ordered, 10, 30)
s = {}
for _, o in ipairs(plan) do s[#s + 1] = AD:SpendText(o) end
SPEND_ORD = table.concat(s, "; ") .. " | left " .. left
NOPLAN = AD:SpendPlan(build, 0, 30) == nil and AD:SpendPlan({ name = "x" }, 3, 30) == nil
-- the Advisor step opens the Talents window when clicked
OPENED = 0
ToggleTalentFrame = function() OPENED = OPENED + 1 end
local oldBuild = AD.Build
AD.Build = function() return build end
UNSPENT = 3
FlipForever.Advisor:Show()
for _, r in ipairs(AD.last) do if r.kind == "talent" then TSTEP = r.text TWHY = r.why if r.action then r.action() end end end
AD.Build = oldBuild
UNSPENT = 2
GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo = oT, oN, oI, oTab
""")
print("spend plan:", L("SPEND"), "|", L("SPEND1"), "|", L("SPEND_ORD"))
print("talent step:", L("TSTEP"), "| opened:", L("OPENED"))
assert L("SPEND") == "Benediction +2 (Retribution); Improved Judgement +2 (Retribution) | left 2", L("SPEND")
assert L("SPEND1") == "Benediction +1 (Retribution) | left 0", L("SPEND1")
assert L("SPEND_ORD") == "Divine Strength +2 (Holy); Benediction +2 (Retribution) | left 6", L("SPEND_ORD")
assert L("NOPLAN") is True
assert "Spend 3 talent points for Ret" in L("TSTEP") and "Benediction" in L("TSTEP") and "Improved Judgement" in L("TSTEP") and "Talents window" in L("TWHY") and L("OPENED") == 1
assert any("Hypnotic" not in a for a in adv)
assert any("Coldspire Staff" in a for a in adv), "gear advice"
assert any("Learn Tailoring + Enchanting" in a for a in adv), "profession advice"
assert any("Weak slots" in a and "Main hand (white)" in a for a in adv), "weak slot"
assert any(a.startswith("Dungeon for upgrades: ") and "(entrance: " in a for a in adv), [a for a in adv if "ungeon" in a]
assert any("empty bag slot" in a for a in adv), "bags"
assert any("Next power spike at level 24: Counterspell" in a for a in adv), "spike"

# a level-up and a new staff change the advice; Ice Lance follows once Ice Shards is done
lua.execute("""
TALENTS[4][2] = 3
GEAR[16] = {id=102, name="Coldspire Staff", q=2}; ITEMNAMES[102] = "Coldspire Staff"
UNSPENT = 1
Fire("PLAYER_LEVEL_UP", 23)
RunTimers(5)
ADV = {}
for i, r in ipairs(FlipForever.Advisor.last) do ADV[i] = r.text:gsub('|T.-|t%s*', ''):gsub('|c%x%x%x%x%x%x%x%x', ''):gsub('|r', '') end
""")
adv = list(L("ADV").values())
print("after level-up + new staff:", adv[:3])
assert any("Ice Lance +1" in a for a in adv)
assert not any("Get Coldspire Staff" in a for a in adv)
snap = L("FlipForeverDB.realms['Testrealm - Horde'].chars.Tester.advisor")
print("snapshot for app:", snap.build, "|", snap.steps[1])
assert snap.build.startswith("Frost")

# warlock: class quest due -> recommended until the spell is learned
lua.execute("""
UnitClass = function() return "Warlock", "WARLOCK" end
PLEVEL = 10
KNOWN = { "Shadow Bolt", "Summon Imp" }
FlipForever.Advisor:Refresh()
W1 = FlipForever.Advisor.last
KNOWN = { "Shadow Bolt", "Summon Imp", "Summon Voidwalker" }
FlipForever.Advisor:Refresh()
W2 = FlipForever.Advisor.last
""")
def has(name, needle): return any(needle in r.text for r in L(name).values())
print("warlock L10 voidwalker quest shown before/after learning:", has("W1", "Voidwalker class quest"), has("W2", "Voidwalker class quest"))
assert has("W1", "Voidwalker class quest") and not has("W2", "Voidwalker class quest")

# build switching cycles and is remembered per character
lua.execute("UnitClass = function() return 'Warrior', 'WARRIOR' end; FlipForever.Advisor:CycleBuild(1)")
print("warrior build after one click:", L("FlipForever.Advisor:Build(FlipForever.Advisor:Player()).name"))
assert L("FlipForever.Advisor:Build(FlipForever.Advisor:Player()).id") == "prot"

# --- combat helper: frost mage, steps cycle one per click, adapt to target between fights
lua.execute("""
UnitClass = function() return "Mage", "MAGE" end
UnitName = function(u) if u == "target" then return TARGET and TARGET.name end return "Tester" end
PLEVEL = 30
KNOWN = { "Frostbolt", "Fireball", "Fire Blast", "Ice Lance", "Frost Nova" }
FlipForever.Advisor:CharStore().build = "frost"
TARGET = { name = "Defias Bandit", ctype = "Humanoid", level = 30, power = 1 }
FlipForeverDB.settings.combatTarget = false  -- this part tests the spell sequence only
FlipForever.Combat:Toggle()       -- on
CB = FlipForeverCombatButton
SEQ1 = {}
for i = 1, 6 do SEQ1[i] = CB:GetAttribute("macrotext"); ClickButton(CB, false) end
ICON = CB.icon.texture
""")
seq1 = list(L("SEQ1").values())
print("frost mage vs humanoid, 6 clicks:", [s.replace("/cast ", "") for s in seq1])
assert seq1[:5] == ["/cast Frostbolt", "/cast Frostbolt", "/cast Ice Lance", "/cast Frostbolt", "/cast Fire Blast"] and seq1[5] == "/cast Frostbolt"
print("big icon after 6 clicks:", L("ICON"))
assert L("ICON") == "icon:Frostbolt"

# the 'up' half of a key press must not skip a step
lua.execute("BEFORE = CB:GetAttribute('step'); ClickButton(CB, true); AFTER = CB:GetAttribute('step')")
assert L("BEFORE") == L("AFTER")

# target a water elemental out of combat -> frost swapped for fire; hint mentions it
lua.execute("""
TARGET = { name = "Tide Elemental", ctype = "Elemental", level = 33, class = "elite", power = 0 }
Fire("PLAYER_TARGET_CHANGED")
SEQ2 = {}
for i = 1, 5 do SEQ2[i] = CB:GetAttribute("macrotext"); ClickButton(CB, false) end
""")
seq2 = [s.replace("/cast ", "") for s in L("SEQ2").values()]
hint = L("FlipForeverCombatBar") and None
print("vs water elemental:", seq2)
assert "Frostbolt" not in seq2 and "Ice Lance" not in seq2 and seq2[0] == "Fireball"

# in combat: target change can't rebuild (secure rule) -> waits for the fight to end
lua.execute("""
COMBAT = true
TARGET = { name = "Skeleton", ctype = "Undead", level = 30 }
Fire("PLAYER_TARGET_CHANGED")
MID = CB:GetAttribute("step1")
COMBAT = false
Fire("PLAYER_REGEN_ENABLED")
AFTERFIGHT = CB:GetAttribute("step1")
""")
print("in combat step1 stays:", L("MID"), "| after fight:", L("AFTERFIGHT"))
assert L("MID") == "/cast Fireball" and L("AFTERFIGHT") == "/cast Frostbolt"

# paladin vs undead gets Exorcism; warrior vs mechanical drops Rend
lua.execute("""
UnitClass = function() return "Paladin", "PALADIN" end
KNOWN = { "Seal of Righteousness", "Judgement", "Holy Strike", "Exorcism" }
FlipForever.Combat:Rebuild()
PAL = {} for i = 1, CB:GetAttribute("count") do PAL[i] = CB:GetAttribute("step" .. i) end
UnitClass = function() return "Warrior", "WARRIOR" end
FlipForever.Advisor:CharStore().build = "arms"
KNOWN = { "Battle Shout", "Rend", "Heroic Strike" }
TARGET = { name = "Mechano-Tank", ctype = "Mechanical", level = 30 }
FlipForever.Combat:Rebuild()
WAR = {} for i = 1, CB:GetAttribute("count") do WAR[i] = CB:GetAttribute("step" .. i) end
""")
pal = [s.split("/cast ")[-1] for s in L("PAL").values()]
war = [s.split("/cast ")[-1] for s in L("WAR").values()]
print("paladin vs undead:", pal)
print("warrior vs mechanical:", war, "| melee prefix:", "/startattack" in L("WAR")[1])
assert "Exorcism" in pal and "Rend" not in war and "/startattack" in L("WAR")[1]
print("target hint:", L("FlipForever.Combat:TargetHint(FlipForever.Combat:Target())"))
lua.execute("FlipForever.Combat:Toggle()")

# --- the FlipForever window: everything reachable with the mouse
lua.execute("""
COMPARTMENT = {}
Fire("PLAYER_LOGIN")
SlashCmdList.FLIPFOREVER("")                    -- plain /ff opens the window
HUB = FlipForeverHub
HUB_SHOWN = HUB:IsShown()
MM = FlipForeverMinimapButton ~= nil
HUB.combat.OnClick(HUB.combat)                  -- tick "Show the combat helper"
COMBAT_ON = FlipForever.Combat:Enabled()
-- Set key (combat) -> press CTRL+Q
HUB.combatKeyButton.OnClick(HUB.combatKeyButton)
CAP_SHOWN = FlipForeverKeyCapture:IsShown()
MODS.ctrl = true
FlipForeverKeyCapture.OnKeyDown(FlipForeverKeyCapture, "LCTRL")   -- modifier alone: keep waiting
FlipForeverKeyCapture.OnKeyDown(FlipForeverKeyCapture, "Q")
MODS.ctrl = false
COMBAT_KEY = FlipForeverDB.settings.combatKey
-- Set key (auction house) -> press CTRL+Q too: must be refused (already the combat key)
FlipForeverDB.settings.key = nil
HUB.ahKeyButton.OnClick(HUB.ahKeyButton)
MODS.ctrl = true
FlipForeverKeyCapture.OnKeyDown(FlipForeverKeyCapture, "Q")
MODS.ctrl = false
AH_KEY_AFTER_CLASH = FlipForeverDB.settings.key
-- Escape cancels
HUB.ahKeyButton.OnClick(HUB.ahKeyButton)
FlipForeverKeyCapture.OnKeyDown(FlipForeverKeyCapture, "ESCAPE")
AH_KEY_AFTER_ESC = FlipForeverDB.settings.key
-- autopilot + minimap checkboxes
HUB.auto.OnClick(HUB.auto)
AUTO_ON = FlipForever.Auto:Enabled()
HUB.mm:SetChecked(false); HUB.mm.OnClick(HUB.mm)
MM_HIDDEN = FlipForeverDB.settings.hideMinimap
""")
print("hub shown:", L("HUB_SHOWN"), "| minimap button:", L("MM"), "| AddOns menu:", list(L("COMPARTMENT").values()))
print("combat checkbox:", L("COMBAT_ON"), "| capture box shown:", L("CAP_SHOWN"), "| combat key:", L("COMBAT_KEY"))
print("AH key after pressing the combat key:", L("AH_KEY_AFTER_CLASH"), "| after Escape:", L("AH_KEY_AFTER_ESC"))
print("autopilot checkbox:", L("AUTO_ON"), "| minimap hidden:", L("MM_HIDDEN"))
assert L("HUB_SHOWN") and L("MM") and list(L("COMPARTMENT").values()) == ["FlipForever"]
assert L("COMBAT_ON") is True and L("CAP_SHOWN") and L("COMBAT_KEY") == "CTRL-Q"
assert L("AH_KEY_AFTER_CLASH") is None and L("AH_KEY_AFTER_ESC") is None
assert L("AUTO_ON") is True and L("MM_HIDDEN") is True
lua.execute("FlipForever.Combat:SetKey(nil); FlipForever.Combat:Toggle(); FlipForever.Auto:SetEnabled(false)")
# --- 2.1: tooltip prices, today's results, minimap summary
lua.execute("""
UnitName = function(u) return "Tester" end
GameTooltip = { lines = {} }
function GameTooltip:AddDoubleLine(a, b) table.insert(self.lines, a .. " = " .. b) end
FlipForever_Plans = nil
FlipForever_Plan = { generated = 2101, realm = "Testrealm - Horde", budget = 50000,
  buy = { {id = 2589, max = 60, qty = 10} }, sell = { {id = 2589, floor = 55, normal = 80, ceil = 120} } }
TT_HOOKS[0](GameTooltip, { id = 2589 })
TIPLINES = GameTooltip.lines
-- a tooltip for an item FlipForever knows nothing about adds nothing
GameTooltip.lines = {}
TT_HOOKS[0](GameTooltip, { id = 999999 })
TIP_UNKNOWN = #GameTooltip.lines
-- switched off in the window -> no lines
FlipForeverDB.settings.tooltips = false
GameTooltip.lines = {}
TT_HOOKS[0](GameTooltip, { id = 2589 })
TIP_OFF = #GameTooltip.lines
FlipForeverDB.settings.tooltips = nil
-- today's results: one sale and one buy today, one sale yesterday
local log = FlipForeverDB.realms['Testrealm - Horde'].log
table.insert(log, { e = "invoice", t = NOW - 60, gross = 2000, cut = 100, q = 20, char = "Tester" })
table.insert(log, { e = "invoice", t = NOW - 2 * 86400, gross = 5000, cut = 250, q = 50, char = "Tester" })
table.insert(log, { e = "buy", t = NOW - 30, q = 10, p = 50, char = "Tester" })
TODAY = FlipForever:Today()
SUMMARY = FlipForever.Hub:Summary()
""")
tips = list(L("TIPLINES").values())
print("tooltip for Linen:", tips)
assert any("typical price" in t for t in tips) and any("on your shopping list" in t for t in tips) and any("you post at" in t for t in tips)
assert L("TIP_UNKNOWN") == 0 and L("TIP_OFF") == 0
today = L("TODAY")
print("today:", dict(today.items()) if hasattr(today, "items") else today)
assert today.sold >= 1900 and today.sales >= 1 and today.spent >= 500 and today.buys >= 1
summary = list(L("SUMMARY").values())
print("minimap summary:", summary)
assert summary[0].startswith("Shopping list: 1 to check") and summary[1].startswith("Today: sold")

# --- 2.2: profession planner (self-contained: reads the game's recipe data)
lua.execute("""
C_TradeSkillUI = {
  IsTradeSkillLinked = function() return false end,
  IsTradeSkillGuild = function() return false end,
  GetBaseProfessionInfo = function() return { professionName = "Tailoring", skillLevel = 50, maxSkillLevel = 75 } end,
  GetAllRecipeIDs = function() return { 1, 2, 3, 4 } end,
  GetRecipeInfo = function(id)
    return ({
      { name = "Bolt of Linen Cloth", learned = true, relativeDifficulty = 1 },
      { name = "Linen Cloak", learned = true, relativeDifficulty = 0 },
      { name = "Heavy Linen Gloves", learned = false, relativeDifficulty = 0 },
      { name = "Brown Linen Shirt", learned = true, relativeDifficulty = 3 },
    })[id]
  end,
  GetRecipeSchematic = function(id)
    return ({
      { outputItemID = 2996, quantityMin = 1, reagentSlotSchematics = { { quantityRequired = 2, reagents = { { itemID = 2589 } } } } },
      { outputItemID = 2570, quantityMin = 1, reagentSlotSchematics = { { quantityRequired = 1, reagents = { { itemID = 2996 } } }, { quantityRequired = 1, reagents = { { itemID = 2320 } } } } },
      { outputItemID = 4307, quantityMin = 1, reagentSlotSchematics = { { quantityRequired = 2, reagents = { { itemID = 2996 } } }, { quantityRequired = 1, reagents = { { itemID = 2320 } } } } },
      { outputItemID = 2576, quantityMin = 1, reagentSlotSchematics = { { quantityRequired = 1, reagents = { { itemID = 2996 } } } } },
    })[id]
  end,
}
C_Item.GetItemInfo = function(id) if id == 2320 then return "Coarse Thread", nil, 1, 1, 1, "", "", 20, "", "", 10 end end
C_Item.GetItemCount = function(id) return BAGCOUNT[id] or 0 end
BAGCOUNT[2589] = 4
UnitClass = function() return "Mage", "MAGE" end
Fire("TRADE_SKILL_SHOW")
RunTimers(1)
PLAN = FlipForever.Professions:Plan("Tailoring")
TOP = PLAN[1]
TOPSTEP = FlipForever.Professions:TopStep("Tailoring")
SHOWN = FlipForeverProfPlanner and FlipForeverProfPlanner:IsShown()
FlipForever.Professions.current = "Tailoring"
BUYLIST = FlipForever.Professions:BuyList("Tailoring", 1)
FlipForever.Advisor:Refresh()
ADVPROF = nil
for _, r in ipairs(FlipForever.Advisor.last) do if r.text:find("Tailoring") then ADVPROF = r.text end end
""")
top = L("TOP")
print("planner top:", top.recipe.name, "| chance", top.chance, "| per point", top.perPoint, "| crafts", top.crafts, "| panel shown:", L("SHOWN"))
print("top step:", L("TOPSTEP"))
assert top.recipe.name == "Bolt of Linen Cloth" and top.chance == 0.75 and top.crafts == 7
assert L("SHOWN")
# unlearned recipes: only what the skill allows, by the trainer's word or the item level
lua.execute("""
local P, info = FlipForever.Professions, C_Item.GetItemInfo
C_Item.GetItemInfo = function(id) return "x", nil, 4, ({ [12640] = 61, [4307] = 10 })[id] end
local function can(name, out, skill) local ok, tr = P:CanLearn({ name = name, out = out }, skill) return tostring(ok) .. "/" .. tostring(tr) end
CAN = { can("Lionheart Helm", 12640, 122), can("Lionheart Helm", 12640, 300), can("Heavy Linen Gloves", 4307, 40), can("Fishing Hut", nil, 25) }
GetNumTrainerServices = function() return 1 end
GetTrainerServiceInfo = function() return "Fishing Hut", "", "unavailable" end
GetTrainerServiceSkillReq = function() return "Fishing", 100, false end
P:ReadTrainer()
CAN[5], CAN[6] = can("Fishing Hut", nil, 25), can("Fishing Hut", nil, 100)
GetNumTrainerServices, GetTrainerServiceInfo, GetTrainerServiceSkillReq, C_Item.GetItemInfo = nil, nil, nil, info
P:Store()[""] = { skill = 0, max = 0, recipes = {} }
NAMELESS = P:Store()[""]
""")
print("can learn:", list(L("CAN").values()))
assert list(L("CAN").values()) == ["false/false", "true/false", "true/false", "false/nil", "false/true", "true/true"]
assert L("NAMELESS") is None
names = [r.recipe.name for r in L("PLAN").values()]
print("ranked:", names)
assert "Brown Linen Shirt" not in names  # grey: no skill-ups
cloak = [r for r in L("PLAN").values() if r.recipe.name == "Linen Cloak"][0]
print("Linen Cloak priced through its crafted Bolt:", not cloak.unknown, "| per point", cloak.perPoint)
assert not cloak.unknown and cloak.perPoint == 100 + 40   # bolt = 2 linen (100c) + thread (4 x 10c)
bl = list(L("BUYLIST").values())
print("buy list:", [(b.id, b.qty, b.max) for b in bl])
assert len(bl) == 1 and bl[0].id == 2589 and bl[0].qty == 10 and bl[0].max == 62
print("advisor:", L("ADVPROF"))
assert L("ADVPROF") and "craft 7x Bolt of Linen Cloth" in L("ADVPROF")

# buy the mats at the AH: same one-key buyer, custom list, never above max
lua.execute("""
COMMODITY[2589] = { {unitPrice = 55, quantity = 6}, {unitPrice = 60, quantity = 10}, {unitPrice = 90, quantity = 50} }
FlipForever.Professions.pendingMats = BUYLIST
FlipForever.Professions:BuyPending()
RunTimers(1)
Fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
MATSTATE = FlipForever.Trader.state
MATQTY = FlipForever.Trader.pending and FlipForever.Trader.pending.qty
FlipForever.Trader:Primary()
Fire("COMMODITY_PRICE_UPDATED", 58, 580)
FlipForever.Trader:Primary()
Fire("COMMODITY_PURCHASE_SUCCEEDED")
RunTimers(1)
MATDONE = FlipForever.Trader.state
MATSTATUS = FlipForever.status
""")
print("mats buy:", L("MATSTATE"), L("MATQTY"), "->", L("MATDONE"), "|", L("MATSTATUS"))
assert L("MATSTATE") == "ready_commodity" and L("MATQTY") == 10 and L("MATDONE") == "idle" and "profession mats" in L("MATSTATUS")

# --- 2.3: crafted mats list their own materials; gather hint; mailbox summary
lua.execute("""
-- top craft that needs bolts: make Bolt of Linen grey so Linen Cloak (needs a bolt) is top
local orig = C_TradeSkillUI.GetRecipeInfo
C_TradeSkillUI.GetRecipeInfo = function(id)
  local r = orig(id)
  if id == 1 then r = { name = r.name, learned = true, relativeDifficulty = 3 } end
  return r
end
FlipForever.Professions:Capture()
CPLAN = FlipForever.Professions:Plan("Tailoring")
CMISS = FlipForever.Professions:Missing(CPLAN[1])
CBUY = FlipForever.Professions:BuyList("Tailoring", 1)
C_TradeSkillUI.GetRecipeInfo = orig
-- mailbox: two new sale invoices -> one summary line
printed = {}
INBOX = { {name="Linen Cloth", bid=3000, dep=0, cut=150, count=30, daysLeft=29.99},
          {name="Wool Cloth", bid=2000, dep=0, cut=100, count=10, daysLeft=29.98} }
Fire("MAIL_SHOW")
Fire("MAIL_INBOX_UPDATE")
Fire("MAIL_INBOX_UPDATE")
RunTimers(2)
MAILMSG = printed[#printed]
""")
top = L("CPLAN")[1]
miss = [(m.id, m.need, m.missing, m.source, m.via) for m in L("CMISS").values()]
print("top craft:", top.recipe.name, "| materials:", miss)
assert top.recipe.name == "Linen Cloak"
assert any(m[0] == 2996 and m[3] == "crafted" for m in miss) and any(m[0] == 2589 and m[4] == "Bolt of Linen Cloth" for m in miss)
buy = [(b.id, b.qty) for b in L("CBUY").values()]
print("buy list now includes the bolt's linen:", buy)
assert (2589, 10) in buy or any(b[0] == 2589 for b in buy)
print("mail:", L("MAILMSG"))
assert "2 auctions sold" in L("MAILMSG")

# --- reload button: reloads only when it's safe
lua.execute("""
RELOADS = 0
ReloadUI = function() RELOADS = RELOADS + 1 end
FlipForever.Trader:Stop()
COMBAT = true;  FlipForever:ReloadForSync()   -- in combat: refused
COMBAT = false; FlipForever.Scan.busy = "replicate"; FlipForever:ReloadForSync()  -- scan running: refused
FlipForever.Scan.busy = nil; FlipForever:ReloadForSync()    -- safe: reloads
""")
print("reload button: reloads only when safe ->", L("RELOADS"))
assert L("RELOADS") == 1

# --- Beta 3: scan finished -> alert, flashing Reload, autopilot paused until reload
lua.execute("""
FlipForeverDB.settings.reloadAfterScan = nil
FlipForever.needReload = nil
FlipForever.Trader:Stop()
FlipForever.Auto:SetEnabled(true)
FlipForever.Auto.lastExternal = 0
FlipForever.Auto.scanBlocked = false
FlipForever.Auto.nextScan = 0
FlipForeverDB.lastReplicate = 0
AucAdvancedData = nil
REPL = { {name="Silk Cloth", id=4306, count=20, buyout=20*900} }
ALERTS = {}
RunTickers()                                  -- autopilot starts the scan
Fire("REPLICATE_ITEM_LIST_UPDATE")
for i = 1, 6 do RunTickers() end
RunTimers(5)
RunTickers()                                  -- after the scan
PAUSED_PHASE = FlipForever.Auto.phase
PAUSED_TRADER = FlipForever.Trader.state
RELOAD_TEXT = FlipForever.UI.reloadButton and FlipForever.UI.reloadButton.text
SCAN_ALERT = false
for _, a in ipairs(ALERTS) do if a:find("Scan saved") then SCAN_ALERT = true end end
FlipForever.Auto:SetEnabled(false)
FlipForever.needReload = nil
""")
print("after scan: phase", L("PAUSED_PHASE"), "| trader", L("PAUSED_TRADER"), "| alert:", L("SCAN_ALERT"), "| reload button:", L("RELOAD_TEXT"))
assert L("PAUSED_PHASE") == "needreload" and L("PAUSED_TRADER") == "idle" and L("SCAN_ALERT") is True
assert "RELOAD" in (L("RELOAD_TEXT") or "")

# --- Beta 3: one-key targeting + tank mode
lua.execute("""
COMBAT = false
UnitName = function(u) if u == "targettarget" then return "Healbot" end if u == "target" then return TARGET and TARGET.name end return "Tester" end
UnitClass = function() return "Warrior", "WARRIOR" end
FlipForever.Advisor:CharStore().build = "prot"
KNOWN = { "Battle Shout", "Thunder Clap", "Sunder Armor", "Heroic Strike", "Taunt" }
TARGET = { name = "Kobold", ctype = "Humanoid", level = 22 }
FlipForeverDB.settings.combatTank = nil
FlipForeverDB.settings.combatTarget = nil
if not FlipForever.Combat:Enabled() then FlipForever.Combat:Toggle() end
FlipForever.Combat:Rebuild()
CB = FlipForeverCombatButton
TANK1 = CB:GetAttribute("step1")
TANK2 = CB:GetAttribute("step2")
IS_TANK = FlipForever.Combat:IsTank()
-- damage build: no /assist, still auto-target
UnitClass = function() return "Mage", "MAGE" end
FlipForever.Advisor:CharStore().build = "frost"
KNOWN = { "Frostbolt", "Fire Blast" }
FlipForever.Combat:Rebuild()
DPS1 = CB:GetAttribute("step1")
-- auto-target off: plain casts
FlipForever.Combat:SetAutoTarget(false)
OFF1 = CB:GetAttribute("step1")
FlipForever.Combat:SetAutoTarget(true)
-- the enemy is hitting an ally -> warning line
UnitExists = function(u) return u == "player" or u == "target" or u == "targettarget" end
UnitIsFriend = function(a, b) return b == "targettarget" end
UnitIsUnit = function(a, b) return false end
FlipForever.Combat:UpdateIcons()
HINT = FlipForeverCombatBar and true
""")
print("tank step1:", repr(L("TANK1")), "| step2:", L("TANK2"), "| tank detected:", L("IS_TANK"))
assert L("TANK1").startswith("/assist [help,nodead]\n/targetenemy [noharm][dead]\n/startattack\n") and L("TANK2").endswith("/cast Taunt")
assert L("IS_TANK") is True
print("dps step1:", repr(L("DPS1")), "| auto-target off:", repr(L("OFF1")))
assert L("DPS1") == "/targetenemy [noharm][dead]\n/cast Frostbolt" and L("OFF1") == "/cast Frostbolt"
print("ally warning:", L("FlipForever.Combat:AllyUnderAttack()"))
assert L("FlipForever.Combat:AllyUnderAttack()") == "Healbot"
lua.execute("FlipForever.Combat:Toggle()")

# --- Beta 4: the in-game planner gives the same list as the app (same demo data, same learning)
import json as _json  # noqa: E402
import sqlite3 as _sqlite3  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
from flipforever import demo as _demo, engine as _engine, luaio as _luaio, store as _store  # noqa: E402

_con = _sqlite3.connect(":memory:")
_con.row_factory = _sqlite3.Row
_con.executescript(_store.SCHEMA)
_realm = _demo.create_demo(_con)
NOW = _con.execute("SELECT MAX(t) FROM scans").fetchone()[0] + 600
_set = _store.Settings()
_set.budget_gold = 50.0
_model = _engine.market_model(_con, _realm, NOW)
_all = _engine.build_ledger(_con, _realm)
_mine = _engine.build_ledger(_con, _realm, "Demochar")
_learned = _engine.learn(_con, _realm, _set, _all, _model, commit_tuning=False)
_names = {iid: f"item {iid}" for iid in _model}
_deals = _engine.recommend(_set, _model, _learned, _all, _names, now=NOW, holder=_mine)
_py, _ = _engine.build_plan(_set, _deals, _model, _learned, _mine, _names, _realm)
# Deals page filters
_regular = [d for d in _deals if not d.starter]
_fast = _engine.filter_deals(_deals, fast_only=True)
_pos = sorted(d.profit_unit for d in _regular if d.profit_unit > 0)
_minp = _pos[len(_pos) // 2] if _pos else 1
_rich = _engine.filter_deals(_deals, min_profit=_minp)
print("deal filters:", len(_deals), "all |", len(_fast), "fast |", len(_rich), f"profit >= {_minp}")
assert all(d.fast or d.starter for d in _fast) and len(_fast) == sum(1 for d in _deals if d.fast or d.starter)
assert all(d.profit_unit >= _minp or d.starter for d in _rich) and len(_rich) < len(_deals) or not _regular
assert _engine.filter_deals(_deals, text=_deals[0].name.upper()) and not _engine.filter_deals(_deals, text="zzzz-nothing")
# the context goes through plans.json like in the app (number keys become strings)
_ctx = _json.loads(_json.dumps(_engine.planner_context(_set, _learned, _all, _mine)))
_scans = []
for (_t,) in _con.execute("SELECT DISTINCT t FROM scans WHERE realm=? ORDER BY t", (_realm,)):
    rows = _con.execute("SELECT id, min, p25, qty, n FROM prices WHERE realm=? AND t=?", (_realm, _t)).fetchall()
    _scans.append({"t": _t, "src": "full", "n": len(rows), "d": ";".join(":".join(str(v) for v in r) for r in rows)})
_held = [s for s in _py["sell"] if s.get("held")]
lua.execute("PY_CTX = " + _luaio.to_lua(_ctx) + "\nPY_SCANS = " + _luaio.to_lua(_scans) + "\nPY_HELD = " + _luaio.to_lua(_held))
lua.execute(f"""
LUA_PLAN = FlipForever.Planner:Compute(PY_SCANS, PY_CTX, {NOW}, function(id) return "item " .. id end, PY_HELD, {{}})
""")
_lp = L("LUA_PLAN")
_lbuy = [dict(_lp.buy[i]) for i in range(1, len(_lp.buy) + 1)]
print("planner: app", [(b["id"], b["max"], b["qty"]) for b in _py["buy"]])
print("planner: game", [(b["id"], b["max"], b["qty"]) for b in _lbuy])
assert len(_py["buy"]) > 0, "demo data should give something to buy"
assert [b["id"] for b in _py["buy"]] == [b["id"] for b in _lbuy], "in-game planner picked different items"
for a, b in zip(_py["buy"], _lbuy):
    assert abs(a["max"] - b["max"]) <= max(1, a["max"] * 0.01), (a, b)
    assert a["qty"] == b["qty"], (a, b)
assert _lp.budget == _py["budget"] and len(_lp.sell) == len(_py["sell"])
print("in-game planner matches the app:", len(_lbuy), "buys,", len(_lp.sell), "sells")
# market flood warning: the first bought item suddenly listed at 5x its usual amount is left off both lists
_fid = _py["buy"][0]["id"]
_ft = NOW - 300
_fl = []
for _s in _scans:
    _fl.append(dict(_s))
_lastrow = _con.execute("SELECT min, p25, qty, n FROM prices WHERE realm=? AND id=? ORDER BY t DESC LIMIT 1", (_realm, _fid)).fetchone()
_usual = _model[_fid].usual_qty or _model[_fid].cur_qty
_fq = int(max(_usual * 5, _usual + 40))
_con.execute("INSERT INTO prices (realm, id, t, min, p25, qty, n, full) VALUES (?,?,?,?,?,?,?,1)",
             (_realm, _fid, _ft, _lastrow[0], _lastrow[1], _fq, _lastrow[3]))
_fl.append({"t": _ft, "src": "full", "n": 1, "d": f"{_fid}:{_lastrow[0]}:{_lastrow[1]}:{_fq}:{_lastrow[3]}"})
_fmodel = _engine.market_model(_con, _realm, NOW)
assert _fmodel[_fid].flooded, (_fmodel[_fid].cur_qty, _fmodel[_fid].usual_qty)
_fdeals = _engine.recommend(_set, _fmodel, _learned, _all, _names, now=NOW, holder=_mine)
_fpy, _ = _engine.build_plan(_set, _fdeals, _fmodel, _learned, _mine, _names, _realm)
_fd = next(d for d in _fdeals if d.id == _fid)
assert _fd.flood and not _fd.is_deal and "flooded" in _fd.reason and _fid not in [b["id"] for b in _fpy["buy"]]
lua.execute("PY_FSCANS = " + _luaio.to_lua(_fl))
lua.execute(f"""
FLUA = FlipForever.Planner:Compute(PY_FSCANS, PY_CTX, {NOW}, function(id) return "item " .. id end, PY_HELD, {{}})
FNOTE = FlipForever.Planner:FloodNote(FLUA)
FlipForeverDB.settings.floodWarning = false
FOFF = FlipForever.Planner:Compute(PY_FSCANS, PY_CTX, {NOW}, function(id) return "item " .. id end, PY_HELD, {{}})
FlipForeverDB.settings.floodWarning = nil
""")
_flb = [L(f"FLUA.buy[{i}].id") for i in range(1, len(L("FLUA").buy) + 1)]
print("flood warning:", _fd.reason, "|", L("FNOTE"))
assert _fid not in _flb and [b["id"] for b in _fpy["buy"]] == _flb, (_flb, _fpy["buy"])
assert "Market flooded" in L("FNOTE") and _fid in [L(f"FOFF.buy[{i}].id") for i in range(1, len(L("FOFF").buy) + 1)]
_con.execute("DELETE FROM prices WHERE realm=? AND id=? AND t=?", (_realm, _fid, _ft))
# CSV export (app setting csv_export): trades, inventory and the weekly report
import csv as _csv, tempfile as _tempfile  # noqa: E402,E401
with _tempfile.TemporaryDirectory() as _tmp:
    _paths = _engine.export_csv(_tmp, _all, _model, _learned, now=NOW)
    _csvs = {p.name: list(_csv.reader(open(p, encoding="utf-8-sig"))) for p in _paths}
print("csv export:", {k: len(v) - 1 for k, v in _csvs.items()})
assert sorted(_csvs) == ["inventory.csv", "trades.csv", "weekly_report.csv"]
assert len(_csvs["trades.csv"]) - 1 == len(_all.trades) and _csvs["trades.csv"][0][0] == "date"
assert len(_csvs["inventory.csv"]) - 1 == sum(1 for led in _all.items.values() if led.held > 0)
assert _csvs["weekly_report.csv"][1][0] == "total"
# scans are parsed once: a second rebuild parses nothing, a new scan only itself
lua.execute(f"""
local P = FlipForever.Planner
local c0 = P.parseCount
P:MarketModel(PY_SCANS, {NOW})
PARSE_AGAIN = P.parseCount - c0
PY_SCANS[#PY_SCANS + 1] = {{ t = {NOW} - 60, src = "full", n = 1, d = "2589:40:45:100:10" }}
c0 = P.parseCount
P:MarketModel(PY_SCANS, {NOW})
PARSE_NEW = P.parseCount - c0
table.remove(PY_SCANS)
""")
print("re-parsed scans on rebuild:", L("PARSE_AGAIN"), "| after one new scan:", L("PARSE_NEW"))
assert L("PARSE_AGAIN") == 0 and L("PARSE_NEW") == 1

# --- Beta 4: after a scan the list is rebuilt in game; no reload, autopilot keeps going
lua.execute(f"""
FlipForever_Plan = nil
FlipForever_Plans = {{ ["Tester @ Testrealm - Horde"] = {{ generated = 1, budget = 1, buy = {{}}, sell = {{}}, ctx = PY_CTX }} }}
FlipForeverDB.settings.livePlanning = nil
FlipForeverDB.settings.reloadAfterScan = nil
local db = FlipForever:DB()
for _, s in ipairs(PY_SCANS) do db.scans[#db.scans + 1] = s end
OLD_NOW = NOW; NOW = {NOW}
ALERTS = {{}}
FlipForever.needReload = nil
FlipForever:ScanFinished(5)
LIVE_ALERT = false
for _, a in ipairs(ALERTS) do if a:find("Shopping list updated") then LIVE_ALERT = true end end
LIVE = FlipForever:Plan()
""")
print("after scan (live):", L("LIVE.live"), "| buys", L("#LIVE.buy"), "| needReload", L("FlipForever.needReload"), "| alert", L("LIVE_ALERT"))
assert L("LIVE.live") is True and L("FlipForever.needReload") is None and L("LIVE_ALERT") is True
assert L("#LIVE.buy") >= len(_py["buy"])  # the test DB also holds scans from earlier test steps
# 2.3.0: tooltips show how fast an item sells
_tid = _py["buy"][0]["id"]
lua.execute(f"""
FlipForeverDB.settings.tooltips = nil
TIP = {{}}
for _, l in ipairs(FlipForever.Tooltip:Lines({_tid})) do TIP[#TIP + 1] = l[1] .. " = " .. l[2] end
TIP = table.concat(TIP, " | ")
""")
print("tooltip:", L("TIP"))
assert "sells on the AH = ~" in L("TIP") and "/day" in L("TIP")
assert abs(L(f"FlipForever.Planner:SellsPerDay({_tid})") - _model[_tid].vol_day) < 1e-6
# a newer list from the app wins again
lua.execute("FlipForever_Plans['Tester @ Testrealm - Horde'].generated = LIVE.generated + 1")
assert L("FlipForever:Plan().live") is None
lua.execute("FlipForever.livePlan = nil; FlipForeverDB.settings.livePlanning = false; NOW = OLD_NOW")

# --- 2.4.0: Advisor names your best farming zone (measured gold/hour)
lua.execute("""
local ns = FlipForever.gatherNS
GZ = ns ~= nil and not ns.skipGather
local oldDB = ns and ns.db
if GZ then
  ns.db = ns.db or { nodes = {}, zoneStats = {} }
  OLD_CMAP = C_Map
  C_Map = { GetMapInfo = function(id) return { name = id == 1411 and "Durotar" or "Elsewhere" } end }
  PROFS = { 1 }
  PROFS_INFO = { { "Mining", 120 } }
  ns.db.zoneStats = { [1411] = { active = 1200, value = 300000, nodes = 25 }, [1412] = { active = 300, value = 900000, nodes = 4 } }
  FlipForever.Advisor:Refresh()
  GATHERSTEP = nil
  ALLWHY = true
  for _, r in ipairs(FlipForever.Advisor:Compute()) do
    if r.text:find("farming") then GATHERSTEP = r.text GATHERWHY = r.why end
    if not r.why or r.why == "" then ALLWHY = false end
  end
  ns.db.zoneStats = {}
  ns.db = oldDB
  C_Map = OLD_CMAP
  PROFS = {}
end
""")
if L("GZ"):
    print("advisor gather step:", L("GATHERSTEP"))
    print("why:", L("GATHERWHY"), "| every step explained:", L("ALLWHY"))
    assert L("ALLWHY") is True and "your own gathering" in L("GATHERWHY")
    assert L("GATHERSTEP") and "Best farming zone so far" in L("GATHERSTEP") and "Durotar" in L("GATHERSTEP") and "about 90g" in L("GATHERSTEP")
else:
    print("advisor gather step: gathering module not active in this mock - skipped")

# --- 2.4.0: smarter undercut - a tiny dumped lot isn't the market
lua.execute("""
local T = FlipForever.Trader
A1, I1 = T:UndercutAnchor({ {unitPrice=40, quantity=1}, {unitPrice=100, quantity=50}, {unitPrice=105, quantity=80} })
A2, I2 = T:UndercutAnchor({ {unitPrice=90, quantity=40}, {unitPrice=100, quantity=50} })        -- normal market
A3, I3 = T:UndercutAnchor({ {unitPrice=40, quantity=30}, {unitPrice=100, quantity=50} })        -- big cheap lot = real
A4, I4 = T:UndercutAnchor({ {unitPrice=50, quantity=1, containsOwnerItem=true}, {unitPrice=100, quantity=5} }) -- own lot
A5 = T:UndercutAnchor({ {unitPrice=30, quantity=1} })                                            -- only one listing
""")
print("undercut anchors:", (L("A1"), L("I1")), (L("A2"), L("I2")), (L("A3"), L("I3")), (L("A4"), L("I4")), L("A5"))
assert (L("A1"), L("I1")) == (100, 40) and (L("A2"), L("I2")) == (90, None) and (L("A3"), L("I3")) == (40, None)
assert (L("A4"), L("I4")) == (100, None) and L("A5") == 30

# --- combat helper learns from fights, per class / build / level band
lua.execute("""
local L = FlipForever.CombatLearn
FlipForeverDB.combatLearn = nil
FlipForeverDB.settings.combatLearn, FlipForeverDB.settings.combatTips = nil, nil
L.Key = function() return "MAGE:test:11-39" end
local base = { "Frostbolt", "Fire Blast", "Frost Nova", "Arcane Explosion" }
-- every version gets its fights first, the guide's order included
local seen = {}
local function fightWith(variantSteps, dur, kill, died, hpLost)
  L:Apply(base)
  local name = L.current.variant
  seen[name] = (seen[name] or 0) + 1
  L:StartFight(100)
  L.fight.hp0, L.fight.hpMin = 1, 1 - (hpLost or 0)
  L:OnCast("Frostbolt", 101)
  L:OnCast("Fire Blast", 102)
  return L:EndFight(100 + dur, kill, died), name
end
L.lastTip = time()           -- no notes during the warm-up
for i = 1, 40 do
  -- "swap1" (Fire Blast first) kills fastest in this test
  local name = L.current and L.current.variant
  L:Apply(base)
  name = L.current.variant
  local dur = (name == "swap1") and 6 or 10
  L:StartFight(100)
  L:OnCast("Frostbolt", 101, true)      -- cast by the helper
  L:EndFight(100 + dur, true, false)
end
local vs = L:Store().bases[table.concat(base, ">")].variants
-- a fight you did by hand teaches the helper nothing
L:Apply(base)
local manualVariant = L.current.variant
local before = vs[manualVariant] and vs[manualVariant].n or 0
L:StartFight(100)
L:OnCast("Frostbolt", 101, false) L:OnCast("Fire Blast", 102, false) L:OnCast("Frostbolt", 103, true)
local mrec = L:EndFight(110, true, false)
LEARN_MANUAL = tostring(mrec.helper) .. ":" .. ((vs[manualVariant] and vs[manualVariant].n or 0) - before)
-- a press of the helper's button marks the next cast as the helper's
L:OnHelperPress(50)
LEARN_PRESS = tostring(L:IsHelperCast(50.3)) .. "," .. tostring(L:IsHelperCast(51))
LEARN_COUNTS = (vs.base and vs.base.n or 0) .. "/" .. (vs.swap1 and vs.swap1.n or 0) .. "/" .. (vs.swap2 and vs.swap2.n or 0) .. "/" .. (vs.swap3 and vs.swap3.n or 0)
-- settled: the best version is used (no random pick)
local oldRandom = math.random
math.random = function() return 0.99 end
local picked = L:Apply(base)
math.random = oldRandom
LEARN_PICK = L.current.variant .. ":" .. table.concat(picked, ",")
-- a spell that keeps failing for lack of mana is tried later in the order
local st = L:Store().spells
st["Frost Nova"] = { cast = 4, fail = 8, power = 8 }
local variants = L:Variants(base, L:Store())
LEARN_LATER = variants["later:Frost Nova"] and table.concat(variants["later:Frost Nova"], ",") or "none"
-- the order from written guides is one more version (known spells only, no big cooldowns left out by the helper)
local oldKnown = FlipForever.Advisor.KnownSpells
FlipForever.Advisor.KnownSpells = function() return { ["Fireball"] = true, ["Fire Blast"] = true, ["Scorch"] = true, ["Combustion"] = true } end
local fv = L:Variants({ "Fireball", "Fireball", "Fire Blast" }, L:Store(), "MAGE:fire:40-60")
LEARN_GUIDE = fv.guide and table.concat(fv.guide, ",") or "none"
FlipForeverDB.settings.combatTutorial = false
fv = L:Variants({ "Fireball", "Fireball", "Fire Blast" }, L:Store(), "MAGE:fire:40-60")
LEARN_GUIDE = LEARN_GUIDE .. "|" .. tostring(fv.guide == nil)
FlipForeverDB.settings.combatTutorial = nil
FlipForever.Advisor.KnownSpells = oldKnown
-- what to do better after a fight
L:StartFight(200)
L:OnCast("Frostbolt", 201)
local rec, tip = L:EndFight(215, true, false)        -- nothing cast for 14 s: counted as 5 s of waiting (the end of a fight is capped)
TIP_IDLE = tip
L:StartFight(300)
local rec2, tip2 = L:EndFight(310, false, true)
TIP_DIED = tip2
L:StartFight(400)
L:OnCast("Frostbolt", 400.5)
L.lastFailed = nil
L:OnFail("Fireball", "range") L:OnFail("Fireball", "range") L:OnFail("Fireball", "range")
L:OnCast("Frostbolt", 402) L:OnCast("Frostbolt", 404)
local rec3, tip3 = L:EndFight(405, true, false)
TIP_RANGE = tip3
L:StartFight(500)
local short = L:EndFight(501.5, true, false)
SHORT_SKIPPED = short == nil
printed = {}
L:Report()
LEARN_REPORT = table.concat(printed, " || ")
-- learning switched off: the guide's order stays
FlipForeverDB.settings.combatLearn = false
LEARN_OFF = table.concat(L:Apply(base), ",")
FlipForeverDB.settings.combatLearn = nil
FlipForeverDB.combatLearn = nil
L.Key = nil
""")
print("combat learning:", L("LEARN_COUNTS"), "| pick", L("LEARN_PICK"), "| later", L("LEARN_LATER"))
print("  tips:", L("TIP_IDLE"), "|", L("TIP_DIED"), "|", L("TIP_RANGE"))
print("  report:", L("LEARN_REPORT")[:300])
_counts = [int(x) for x in L("LEARN_COUNTS").split("/")]
assert all(c >= 6 for c in _counts), L("LEARN_COUNTS")
assert L("LEARN_PICK") == "swap1:Fire Blast,Frostbolt,Frost Nova,Arcane Explosion", L("LEARN_PICK")
assert L("LEARN_GUIDE") == "Scorch,Fireball,Fire Blast,Fireball,Fireball|true", L("LEARN_GUIDE")
assert L("LEARN_LATER") == "Frostbolt,Fire Blast,Arcane Explosion,Frost Nova"
assert "waited 5 of 15 seconds" in L("TIP_IDLE") and "you died" in L("TIP_DIED") and "Fireball failed 3 times out of range" in L("TIP_RANGE")
assert L("SHORT_SKIPPED") is True and "recent fights: 44, kills: 43, deaths: 1" in L("LEARN_REPORT") and "40 of 44" in L("LEARN_REPORT") and "Orders being compared" in L("LEARN_REPORT")
assert L("LEARN_OFF") == "Frostbolt,Fire Blast,Frost Nova,Arcane Explosion"
assert L("LEARN_MANUAL") == "false:0" and L("LEARN_PRESS") == "true,false", (L("LEARN_MANUAL"), L("LEARN_PRESS"))

# --- combat guide: emergency key, interrupts, big cooldowns only for elites (WoW: Forever class guides)
lua.execute("""
local GD = FlipForever.CombatGuide
local AD = FlipForever.Advisor
local oldPlayer, oldKnown = AD.Player, AD.KnownSpells
AD.Player = function() return { class = "WARRIOR", level = 40 } end
local KNOWN = { ["Shield Wall"] = true, ["Retaliation"] = true, ["Pummel"] = true, ["Hamstring"] = true,
                ["Recklessness"] = true, ["Mortal Strike"] = true, ["Heroic Strike"] = true }
AD.KnownSpells = function() return KNOWN end
FlipForeverDB.settings.combatGuide = nil
local steps = { "Recklessness", "Mortal Strike", "Heroic Strike" }
GUIDE_NORMAL = table.concat(GD:FilterSteps(steps, { class = "normal", level = 40 }), ",")
GUIDE_ELITE = table.concat(GD:FilterSteps(steps, { class = "elite", level = 40 }), ",")
GUIDE_HIGHER = table.concat(GD:FilterSteps(steps, { class = "normal", level = 44 }), ",")
-- the emergency macro: defensives in the guide's order, then the best healthstone and potion carried
local oldCount = C_Item and C_Item.GetItemCount
C_Item = C_Item or {}
local BAG = { [9421] = 1, [858] = 3, [13446] = 0 }
C_Item.GetItemCount = function(id) return BAG[id] or 0 end
GUIDE_MACRO, GUIDE_FIRST = GD:EmergencyMacro()
-- advice during a fight
local oldLock, oldHealth, oldMax, oldCast = InCombatLockdown, UnitHealth, UnitHealthMax, UnitCastingInfo
InCombatLockdown = function() return true end
GD.emergencyFirst, GD.emergencyLabel, GD.emergencyKey = "Shield Wall", "Shield Wall", "SHIFT-+"
local HP = { player = 30, target = 100 }
UnitHealth = function(u) return HP[u] or 100 end
UnitHealthMax = function() return 100 end
HINT_LOW = GD:Hint()
HP.player = 90
UnitCastingInfo = function(u) if u == "target" then return "Heal", nil, nil, nil, nil, nil, nil, false end end
local oldExists, oldAttack = UnitExists, UnitCanAttack
UnitExists = function() return true end
UnitCanAttack = function() return true end
HINT_KICK = GD:Hint()
UnitCastingInfo = function() return nil end
UnitChannelInfo = UnitChannelInfo or function() return nil end
HINT_NONE = GD:Hint()
FlipForeverDB.settings.combatGuide = false
HINT_OFF = GD:Hint()
GUIDE_OFF = table.concat(GD:FilterSteps(steps, { class = "normal", level = 40 }), ",")
FlipForeverDB.settings.combatGuide = nil
InCombatLockdown, UnitHealth, UnitHealthMax, UnitCastingInfo = oldLock, oldHealth, oldMax, oldCast
UnitExists, UnitCanAttack = oldExists, oldAttack
C_Item.GetItemCount = oldCount
AD.Player, AD.KnownSpells = oldPlayer, oldKnown
GD.emergencyFirst, GD.emergencyLabel, GD.emergencyKey = nil, nil, nil
""")
print("combat guide:", L("GUIDE_NORMAL"), "|", L("GUIDE_ELITE"), "|", L("GUIDE_HIGHER"), "| macro", repr(L("GUIDE_MACRO")))
print("  hints:", L("HINT_LOW"), "|", L("HINT_KICK"), "|", L("HINT_NONE"), "|", L("HINT_OFF"))
assert L("GUIDE_NORMAL") == "Mortal Strike,Heroic Strike" and L("GUIDE_ELITE") == "Recklessness,Mortal Strike,Heroic Strike"
assert L("GUIDE_HIGHER") == "Recklessness,Mortal Strike,Heroic Strike" and L("GUIDE_OFF") == "Recklessness,Mortal Strike,Heroic Strike"
assert L("GUIDE_MACRO") == "/cast Shield Wall\n/cast Retaliation\n/use item:9421\n/use item:858" and L("GUIDE_FIRST") == "Shield Wall"
assert "Low health" in L("HINT_LOW") and "SHIFT-+" in L("HINT_LOW") and "Interrupt Heal: Pummel" in L("HINT_KICK")
assert L("HINT_NONE") is None and L("HINT_OFF") is None

# --- shared combat learning: what all players learned gives the helper a head start
lua.execute("""
local L = FlipForever.CombatLearn
FlipForeverDB.combatLearn = nil
L.Key = function() return "MAGE:test:11-39" end
local base = { "Frostbolt", "Fire Blast", "Frost Nova" }
local sig = table.concat(base, ">")
-- everyone found "swap1" faster; nothing learned locally yet
FlipForever.COMBAT_SHARED = { ["MAGE:test:11-39"] = { [sig] = {
  base = { n = 200, kills = 200, time = 2000, deaths = 0, hp = 40 },
  swap1 = { n = 200, kills = 200, time = 1400, deaths = 0, hp = 40 },
  swap2 = { n = 200, kills = 200, time = 2200, deaths = 0, hp = 40 } } } }
local oldRandom = math.random
math.random = function() return 0.99 end
SHARED_PICK = table.concat(L:Apply(base), ",") .. ":" .. L.current.variant
math.random = oldRandom
FlipForever.COMBAT_SHARED = {}
NO_SHARED = L.current and L:Apply(base) and L.current.variant
FlipForeverDB.combatLearn = nil
L.Key = nil
-- the warning about collecting data is shown once
FlipForeverDB.settings.combatShareWarned = nil
printed = {}
WARN1 = L:WarnOnce()
WARN2 = L:WarnOnce()
WARN_TEXT = printed[1]
""")
print("shared learning:", L("SHARED_PICK"), "| without:", L("NO_SHARED"), "| warning once:", L("WARN1"), L("WARN2"))
assert L("SHARED_PICK") == "Fire Blast,Frostbolt,Frost Nova:swap1" and L("NO_SHARED") == "base"
assert L("WARN1") is True and L("WARN2") is False and "anonymous combat data" in L("WARN_TEXT") and "Settings, Features" in L("WARN_TEXT")

# the app side: anonymous summary, one message per entry, both switches respected, nothing sent twice
from flipforever import share as _share  # noqa: E402
_learn = {"MAGE:frost:11-39": {"spells": {"Frostbolt": {"cast": 3}}, "fights": [{"dur": 9}],
                                "bases": {"Frostbolt>Fire Blast": {"variants": {"base": {"n": 6, "kills": 6, "time": 54.25, "hp": 1.2},
                                                                              "swap1": {"n": 0}}}}},
          "bad key": {"bases": {}}}
_sum = _share.summarize(_learn)
_msgs = _share.messages(_sum, "abc123")
print("share summary:", _sum, "|", _msgs)
assert _sum == {"MAGE:frost:11-39": {"Frostbolt>Fire Blast": {"base": {"n": 6, "kills": 6, "time": 54.2, "deaths": 0, "hp": 1.2}}}}
assert len(_msgs) == 1 and '"i":"abc123"' in _msgs[0] and "Tester" not in _msgs[0] and _msgs[0].startswith("```json")


class _ShareSettings(_store.Settings):
    def save(self):
        pass


_ss = _ShareSettings()
_posted = []
_n1 = _share.send(_ss, _learn, True, poster=lambda m: _posted.append(m) or True, now=1000000)
_n2 = _share.send(_ss, _learn, True, poster=lambda m: _posted.append(m) or True, now=1000000 + 30 * 3600)   # unchanged
_ss.share_digest = ""
_n3 = _share.send(_ss, _learn, False, poster=lambda m: _posted.append(m) or True, now=1000000 + 60 * 3600)  # off in game
_ss.share_combat = False
_n4 = _share.send(_ss, _learn, True, poster=lambda m: _posted.append(m) or True, now=1000000 + 90 * 3600)   # off in the app
print("share sends:", _n1, _n2, _n3, _n4)
assert (_n1, _n2, _n3, _n4) == (1, 0, 0, 0) and len(_posted) == 1

# the release build merges the summaries: newest per install, then summed; junk is ignored
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import merge_combat_learning as _mcl  # noqa: E402
_dump = ("FlipForever combat data BOT\n" + _msgs[0] + "\n" + _msgs[0].replace('"n":6', '"n":7').replace('"kills":6', '"kills":7')
         + "\n" + _msgs[0].replace("abc123", "zzz999") + '\n{"f":1,"i":"x","k":"<script>","s":"a","v":{"base":{"n":1}}}'
         + '\n{"f":1,"i":"y","k":"MAGE:frost:11-39","s":"Frostbolt","v":{"base":{"n":5,"kills":9}}}')
_parsed = _mcl.parse(_dump)
_total = _mcl.merge(_parsed, {})
print("merged:", len(_parsed), _total)
assert len(_parsed) == 3 and _total["MAGE:frost:11-39"]["Frostbolt>Fire Blast"]["base"]["n"] == 13
assert 'FF.COMBAT_SHARED = {' in _mcl.to_lua(_total) and '["base"] = { n = 13' in _mcl.to_lua(_total)

# --- undercut fix: cancel and repost only where it pays after the deposit
lua.execute("""
local T = FlipForever.Trader
local u = { mine = 1000, qty = 10, timeLeft = 20 * 3600 }
local function d(...) local a, w, p = T:UndercutDecision(...) return tostring(a) .. ":" .. w .. ":" .. tostring(p) end
UD = table.concat({
  d(u, 900, 50, 10, 500, 0.05, 100, 0),            -- 50 cheaper, ~8 sell before yours ends: act
  d(u, 1000, 50, 10, 500, 0.05, 100, 0),           -- not undercut
  d(u, nil, 0, 10, 500, 0.05, 100, 0),             -- no competition left
  d({ mine = 1000, qty = 10, timeLeft = 1800 }, 900, 50, 10, 500, 0.05, 100, 0),   -- ends in 30 min
  d(u, 900, 50, 10, 950, 0.05, 100, 0),            -- below the floor
  d(u, 900, 5, 10, 500, 0.05, 100, 0),             -- the 5 cheaper ones sell first
  d(u, 900, 50, 10, 500, 0.05, 3000, 0),           -- deposit eats the repost
  d(u, 900, 50, nil, 500, 0.05, 100, 3000),        -- cancel fee too high
}, " ")
-- the full flow: live search, one press to cancel, the item comes back for reposting
local AHT = C_AuctionHouse
local cancelled
local saved = {}
local patch = {
  CancelAuction = function(id) cancelled = id end,
  CalculateCommodityDeposit = function() return 50 end,
  GetCancelCost = function() return 0 end,
  CanCancelAuction = function() return true end,
}
for k, v in pairs(patch) do saved[k] = AHT[k] AHT[k] = v end
FlipForeverDB.settings.undercutFix = nil
FlipForever.Auctions.undercut = { { id = 2589, name = "Linen Cloth", mine = 1000, qty = 20, timeLeft = 40000, auctionID = 77 },
                                  { id = 2592, name = "Wool Cloth", mine = 500, qty = 2, timeLeft = 40000, auctionID = 78 } }
T.state, T.mode = "idle", nil
local realSearch = T.Search
T.Search = function(self, id) self.searchID = id self.state = "searching" end
T:Primary()
UF_SEARCH1 = T.searchID
T.isCommodity = true
T:OnResults({ { unitPrice = 900, quantity = 200 }, { unitPrice = 1000, quantity = 20, containsOwnerItem = true } })
UF_STATE1, UF_BTN = T.state, T:ButtonText()
T:Primary()
UF_CANCELLED, UF_STATE2 = cancelled, T.state
Fire("AUCTION_CANCELED", 77)
UF_SEARCH2 = T.searchID
T:OnResults({ { unitPrice = 499, quantity = 1 }, { unitPrice = 500, quantity = 2, containsOwnerItem = true } })  -- 1 cheaper: sells first
UF_STATE3 = T.state
UF_REPOST = T:Reposts()[2589] and T:Reposts()[2589].price
local hasRepost = false
for _, s in ipairs(T:BuildSellList()) do if s.id == 2589 and s.repost then hasRepost = true end end
UF_INLIST = hasRepost
T:Reposts()[2589] = nil
T.Search = realSearch
for k in pairs(patch) do AHT[k] = saved[k] end
""")
print("undercut decisions:", L("UD"))
assert L("UD") == "true:repost:899 false:cheapest:nil false:cheapest:nil false:ends:nil false:floor:899 false:sells:899 false:deposit:899 false:deposit:899", L("UD")
print("undercut flow:", L("UF_SEARCH1"), L("UF_STATE1"), L("UF_BTN"), "| cancelled", L("UF_CANCELLED"), L("UF_STATE2"),
      "| next", L("UF_SEARCH2"), L("UF_STATE3"), "| repost at", L("UF_REPOST"), L("UF_INLIST"))
assert L("UF_SEARCH1") == 2589 and L("UF_STATE1") == "ready_cancel" and L("UF_BTN") == "CANCEL 20 x Linen Cloth"
assert L("UF_CANCELLED") == 77 and L("UF_STATE2") == "cancelling" and L("UF_SEARCH2") == 2592
assert L("UF_STATE3") == "idle" and L("UF_REPOST") == 899 and L("UF_INLIST") is True

# --- 2.4.0: tabbed FlipForever window, shopping-list view with Skip
lua.execute("""
FlipForever_Plan = nil
FlipForever_Plans = { ["Tester @ Testrealm - Horde"] = { generated = 77, budget = 100000,
  buy = { {id=4306, name="Silk Cloth", max=999999, qty=5}, {id=2589, name="Linen Cloth", max=1, qty=3}, {id=2592, name="Wool Cloth", gap=0.25, max=500, qty=2} },
  sell = {} } }
FlipForever.Hub:Show()
TAB1 = FlipForever.Hub.tab
FlipForever.Hub:Show("list")
TAB2 = FlipForever.Hub.tab
ROWS = FlipForever.Hub:ListRows()
FlipForever.Hub:SetSkipped(2589, true)
ROWS2 = FlipForever.Hub:ListRows()
REM_SKIPPED = FlipForever.Trader:Remaining({id=2589, qty=3})
REM_OK = FlipForever.Trader:Remaining({id=4306, qty=5})
FlipForever.Hub:SetSkipped(2589, false)
REM_BACK = FlipForever.Trader:Remaining({id=2589, qty=3})
FlipForever.Hub:SelectTab("settings")
""")
_rows = [dict(L("ROWS")[i]) for i in range(1, 4)]
print("hub tabs:", L("TAB1"), "->", L("TAB2"), "| rows:", [(r["name"], r["status"], r.get("now")) for r in _rows])
assert L("TAB1") == "overview" and L("TAB2") == "list"
_byname = {r["name"]: r for r in _rows}
assert _rows[0]["name"] == "Silk Cloth" and _rows[0]["status"] == "deal" and _byname["Wool Cloth"]["live"] is True
assert _byname["Silk Cloth"]["profit"] is not None
assert _byname["Linen Cloth"]["status"] == "watching"
assert L("ROWS2")[3].status == "skipped" and L("ROWS2")[3].name == "Linen Cloth" and L("REM_SKIPPED") == 0 and L("REM_OK") == 5 and L("REM_BACK") == 3
print("skip: skipped item not bought, back after unticking")

# --- 2.5.0: crafting profit finder (uses the Tailoring recipes captured above)
lua.execute("""
local FF = FlipForever
local oldPrice, oldSpeed = FF.PriceOf, FF.Planner.SellsPerDay
local PRICES = { [2589] = 40, [2570] = 400, [4307] = 900 }
FF.PriceOf = function(_, id) return PRICES[id] end
FF.Planner.SellsPerDay = function(_, id) return ({ [2570] = 6, [4307] = 1 })[id] end
BAGCOUNT[2996] = 0
PROFIT = FF.Professions:ProfitList()
PBUY = FF.Professions:ProfitBuyList(nil, 1)
FF.Professions:SetMode("profit")
FF.Professions:Show()
FF.Professions:QueueProfitMats()
PENDING = FF.Professions.pendingMats or (FF.Trader.custom and FF.Trader.list)
FF.Professions.pendingMats = nil
FF.Trader:Stop()
FF.Professions:SetMode("skill")
FF.PriceOf, FF.Planner.SellsPerDay = oldPrice, oldSpeed
""")
_p = [dict(L("PROFIT")[i]) for i in range(1, len(L("PROFIT")) + 1)]
print("profitable crafts:", [(e["recipe"].name, e["profit"], e["crafts"]) for e in _p])
assert [e["recipe"].name for e in _p] == ["Linen Cloak"]          # gloves not learned, shirt has no price
assert _p[0]["cost"] == 120 and _p[0]["profit"] == 254 and _p[0]["crafts"] == 6
_b = [dict(L("PBUY")[i]) for i in range(1, len(L("PBUY")) + 1)]
print("mats to buy:", _b)
assert _b == [{"id": 2589, "qty": 8, "max": 50}] and L("PENDING") is not None

# --- 2.5.0: gear finder - affordable AH upgrades for the class and level
lua.execute("""
local FF = FlipForever
local oldModel, oldInfo, oldInstant = FF.Planner.Model, C_Item.GetItemInfo, C_Item.GetItemInfoInstant
FF.Planner.Model = function() return {
  [100] = { cur_min = 5000 },    -- mail chest, level 28: an upgrade
  [101] = { cur_min = 900000 },  -- the same, but too expensive
  [102] = { cur_min = 3000 },    -- cloth chest: wrong armor type for a warrior
  [103] = { cur_min = 2000 },    -- two-handed sword, level 25
  [104] = { cur_min = 2000 },    -- plate legs: warriors wear plate only from 40
  [105] = { cur_min = 1000 },    -- level 45 helm: too high
} end
local ITEMS = {
  [100] = { "Scaled Chestguard", 2, 28, "INVTYPE_CHEST", 4, 3, { ITEM_MOD_STRENGTH_SHORT = 10, ITEM_MOD_STAMINA_SHORT = 8, RESISTANCE0_NAME = 200 } },
  [101] = { "Pricey Chestguard", 3, 28, "INVTYPE_CHEST", 4, 3, { ITEM_MOD_STRENGTH_SHORT = 30 } },
  [102] = { "Silk Robe", 2, 28, "INVTYPE_ROBE", 4, 1, { ITEM_MOD_INTELLECT_SHORT = 12 } },
  [103] = { "Heavy Claymore", 2, 25, "INVTYPE_2HWEAPON", 2, 8, { ITEM_MOD_DAMAGE_PER_SECOND_SHORT = 20, ITEM_MOD_STRENGTH_SHORT = 5 } },
  [104] = { "Plate Legguards", 2, 28, "INVTYPE_LEGS", 4, 4, { ITEM_MOD_STRENGTH_SHORT = 15 } },
  [105] = { "Mail Helm", 2, 45, "INVTYPE_HEAD", 4, 3, { ITEM_MOD_STRENGTH_SHORT = 15 } },
}
local EQUIPPED = { [5] = { ITEM_MOD_STRENGTH_SHORT = 3 }, [16] = { ITEM_MOD_DAMAGE_PER_SECOND_SHORT = 10 } }
C_Item.GetItemInfoInstant = function(id) local it = ITEMS[id] if it then return id, "", "", it[4], 0, it[5], it[6] end end
C_Item.GetItemInfo = function(id) local it = ITEMS[id] if it then return it[1], "link:" .. id, it[2], 30, it[3] end end
GetItemStats = function(link)
  local id = tonumber(link:match("link:(%d+)")) if id then return ITEMS[id][7] end
  local slot = tonumber(link:match("eq:(%d+)")) return slot and EQUIPPED[slot]
end
GetInventoryItemLink = function(_, slot) return EQUIPPED[slot] and ("eq:" .. slot) or nil end
UnitClass = function() return "Warrior", "WARRIOR" end
UnitLevel = function() return 30 end
GetMoney = function() return 100000 end
FF.Advisor:CharStore().build = nil
FF.Gear:Search()
RunTimers(5)
GEAR = FF.Gear.results
GEARSTEP = FF.Gear:TopStep()
GEARDIFF = FF.Gear:StatDiffText(FF.Gear.results[2]) .. " || " .. FF.Gear:StatDiffText(FF.Gear.results[1])
FF.Advisor:Refresh()
local adv = FF.Advisor:CharStore().advisor
GEARSAVED = adv and adv.gear and adv.gear[1] and adv.gear[1].name
FF.Hub:Show("gear")
FF.Planner.Model, C_Item.GetItemInfo, C_Item.GetItemInfoInstant = oldModel, oldInfo, oldInstant
""")
_g = [dict(L("GEAR")[i]) for i in range(1, len(L("GEAR")) + 1)]
print("gear upgrades:", [(r["name"], round(r["gain"], 1), r["price"]) for r in _g], "| step:", L("GEARSTEP"))
assert [r["name"] for r in _g] == ["Heavy Claymore", "Scaled Chestguard"]
assert abs(_g[0]["gain"] - 35) < 0.01 and abs(_g[1]["gain"] - 15.8) < 0.01
assert "Heavy Claymore" in L("GEARSTEP") and L("GEARSAVED") == "Heavy Claymore"
print("gear stat gains:", L("GEARDIFF"))
assert "+7 Strength" in L("GEARDIFF") and "+8 Stamina" in L("GEARDIFF") and "+200 Armor" in L("GEARDIFF")
assert "+10.0 DPS" in L("GEARDIFF") and "+5 Strength" in L("GEARDIFF")

# --- 2.5.0: languages - every client language, chosen in the FlipForever window
lua.execute("""
local FF = FlipForever
GetLocale = function() return "frFR" end
FlipForeverDB.settings.language = nil
T_GAME = FF:T("Overview")                 -- follows the game client
FlipForeverDB.settings.language = "deDE"
T_DE = FF:T("Overview")
T_DE2 = FF:T("Show profitable crafts") .. "|" .. FF:T("Do this next:")
T_MISSING = FF:T("Some text not translated yet")
FlipForeverDB.settings.language = ""
FF.Hub:Show("settings")
FF.Hub:NextLanguage()
T_NEXT = FlipForeverDB.settings.language
N_LANGS = #FF.LANGUAGES
FlipForeverDB.settings.language = "enUS"
T_EN = FF:T("Overview")
FlipForeverDB.settings.language = nil
GetLocale = function() return "enUS" end
FF.needReload = nil
""")
print("languages:", L("N_LANGS"), "| game (frFR):", L("T_GAME"), "| de:", L("T_DE"), "| next after game language:", L("T_NEXT"))
assert L("N_LANGS") == 11 and L("T_GAME") == "Aperçu" and L("T_DE") == "Übersicht" and L("T_EN") == "Overview"
assert L("T_MISSING") == "Some text not translated yet" and L("T_NEXT") == "enUS"
assert L("T_DE2") == "Gewinnbringende Herstellungen|Als Nächstes:"

# --- 2.5.0: vendor flips, auto-sell at a merchant, vendor floor when posting
lua.execute("""
local FF = FlipForever
local oldInfo = C_Item.GetItemInfo
local VENDOR = { [900] = 100, [901] = 100, [902] = 1000 }
C_Item.GetItemInfo = function(id)
  if VENDOR[id] then return "Vendor item " .. id, "link", 1, 1, 1, "", "", 20, "", "", VENDOR[id] end
  return oldInfo(id)
end
local now = time()
FLIPS = FF.Planner:VendorFlips({
  [900] = { cur_min = 60, cur_qty = 12, cur_t = now },        -- 40c below vendor: flip
  [901] = { cur_min = 95, cur_qty = 50, cur_t = now },        -- only 5% below: not worth it
  [902] = { cur_min = 500, cur_qty = 3, cur_t = now - 9 * 3600 }, -- stale scan: skip
}, now, 15)
-- merchant: the flip in the bags gets sold, other items don't
local BAGS = { [0] = { [1] = { itemID = 900, stackCount = 12 }, [2] = { itemID = 4306, stackCount = 5 } } }
SOLDSLOTS = {}
C_Container = C_Container or {}
C_Container.GetContainerNumSlots = function(bag) return BAGS[bag] and 2 or 0 end
C_Container.GetContainerItemInfo = function(bag, slot) return BAGS[bag] and BAGS[bag][slot] end
C_Container.UseContainerItem = function(bag, slot) SOLDSLOTS[#SOLDSLOTS + 1] = BAGS[bag][slot].itemID end
local oldCount = C_Item.GetItemCount
C_Item.GetItemCount = function(id) return id == 900 and 12 or 0 end
FF:DB().vendorFlips = { [900] = true, [777] = true }
Fire("MERCHANT_SHOW")
FORGOT777 = FF:DB().vendorFlips[777] == nil
C_Item.GetItemCount = oldCount
-- posting loot the AH values at under 1.5x its vendor price: held, told to vendor it
FlipForever_Plans = { ["Tester @ Testrealm - Horde"] = { generated = 5, budget = 1, buy = {}, sell = { { id = 902, floor = 1, normal = 1300, ceil = 3000 } } } }
FF.Trader:Stop()
FF.Trader.target = { id = 902, floor = 1, normal = 1300, ceil = 3000 }
FF.Trader.mode = "sell"
local realNext = FF.Trader.NextSellTarget
FF.Trader.NextSellTarget = function(self) VENDOR_HOLD = true end
VENDOR_HOLD = false
FF.Trader:EvaluateSell({ { unitPrice = 1200, quantity = 5 } })
FF.Trader.NextSellTarget = realNext
FF.Trader:Stop()
C_Item.GetItemInfo = oldInfo
""")
_f = [dict(L("FLIPS")[i]) for i in range(1, len(L("FLIPS")) + 1)]
print("vendor flips:", [(e["id"], e["max"], e["qty"]) for e in _f], "| sold at merchant:", list(L("SOLDSLOTS").values()),
      "| held for vendor:", L("VENDOR_HOLD"))
assert [(e["id"], e["max"], e["qty"]) for e in _f] == [(900, 90, 12)]
assert list(L("SOLDSLOTS").values()) == [900] and L("FORGOT777") is True and L("VENDOR_HOLD") is True

# --- 2.5.0: exact skill-up chances learned from colour changes
lua.execute("""
local P = FlipForever.Professions
local oldBase, oldInfo = C_TradeSkillUI.GetBaseProfessionInfo, C_TradeSkillUI.GetRecipeInfo
SKILL, DIFF2 = 59, 0
C_TradeSkillUI.GetBaseProfessionInfo = function() return { professionName = "Tailoring", skillLevel = SKILL, maxSkillLevel = 150 } end
C_TradeSkillUI.GetRecipeInfo = function(id)
  local r = oldInfo(id)
  if id == 2 then r = { name = r.name, learned = true, relativeDifficulty = DIFF2 } end
  return r
end
FlipForeverDB.recipeThresholds = {}
local function read(skill, diff) SKILL, DIFF2 = skill, diff P:Capture() end
read(59, 0) read(60, 1)        -- turned yellow at 60
read(69, 1) read(70, 2)        -- turned green at 70
read(72, 2)
CH, EXACT = P:Chance({ id = 2, diff = 2 }, 72)
CH_UNKNOWN = P:Chance({ id = 3, diff = 1 }, 72)  -- never seen changing: colour average
read(80, 3)                   -- jump of 8 skill points: not trusted as exact
TH = FlipForeverDB.recipeThresholds[2]
C_TradeSkillUI.GetBaseProfessionInfo, C_TradeSkillUI.GetRecipeInfo = oldBase, oldInfo
""")
print("exact chance at 72:", L("CH"), L("EXACT"), "| unknown recipe:", L("CH_UNKNOWN"), "| thresholds:", dict(L("TH")))
assert abs(L("CH") - 0.4) < 1e-9 and L("EXACT") is True and L("CH_UNKNOWN") == 0.75
assert L("TH").yellow == 60 and L("TH").green == 70 and L("TH").grey is None and L("TH").greyMax == 80

# --- 2.5.0: combat helper level bands 1-10 / 11-39 / 40-60
lua.execute("""
local C, AD = FlipForever.Combat, FlipForever.Advisor
local oldLevel = UnitLevel
TARGET = nil
local function steps(class, build, level, spells)
  UnitClass = function() return class, class:upper() end
  UnitLevel = function() return level end
  AD:CharStore().build = build
  KNOWN = spells
  local s = C:BuildSteps()
  return table.concat(s, ",") .. " [" .. C.band .. "]"
end
HUNTER5 = steps("Hunter", nil, 5, { "Raptor Strike" })
PALA3 = steps("Paladin", nil, 3, { "Seal of Righteousness" })
ARMS20 = steps("Warrior", "arms", 20, { "Battle Shout", "Rend", "Heroic Strike", "Mortal Strike", "Whirlwind" })
ARMS50 = steps("Warrior", "arms", 50, { "Battle Shout", "Rend", "Heroic Strike", "Mortal Strike", "Whirlwind" })
FERAL50_NOCAT = steps("Druid", "feral", 50, { "Moonfire", "Wrath", "Starfire" })
UnitLevel = oldLevel
AD:CharStore().build = nil
""")
for k in ("HUNTER5", "PALA3", "ARMS20", "ARMS50", "FERAL50_NOCAT"):
    print(k, "->", L(k))
assert L("HUNTER5") == "Raptor Strike,Raptor Strike [1-10]"
assert L("PALA3") == "Seal of Righteousness,Seal of Righteousness [1-10]"
assert "Whirlwind" not in L("ARMS20") and L("ARMS20").endswith("[11-39]")
assert "Whirlwind" in L("ARMS50") and L("ARMS50").endswith("[40-60]")
assert L("FERAL50_NOCAT").startswith("Moonfire,Wrath,Starfire") and L("FERAL50_NOCAT").endswith("[40-60]")

# --- 2.5.0: more builds per class from the guides, each with its own rotation
lua.execute("""
local G, C, AD = FlipForever.Guide, FlipForever.Combat, FlipForever.Advisor
COUNTS, BAD = {}, {}
for class, cd in pairs(G.CLASSES) do
  COUNTS[class] = #cd.builds
  local ids = {}
  for _, b in ipairs(cd.builds) do
    if ids[b.id] then BAD[#BAD + 1] = class .. ":dup:" .. b.id end
    ids[b.id] = true
    if not G.SOURCES[b.source] then BAD[#BAD + 1] = class .. ":source:" .. b.id end
    if b.role and not ({ leveling = 1, dps = 1, tank = 1, healer = 1, pvp = 1 })[b.role] then BAD[#BAD + 1] = class .. ":role:" .. b.id end
  end
end
local oldLevel = UnitLevel
local function pick(class, build, level, spells)
  UnitClass = function() return class, class:upper() end
  UnitLevel = function() return level end
  AD:CharStore().build = build
  KNOWN = spells
  return table.concat(C:BuildSteps(), ",")
end
DESTRO = pick("Warlock", "destro_wct", 50, { "Immolate", "Corruption", "Conflagrate", "Incinerate", "Shadowburn", "Shadow Bolt" })
FURY = pick("Warrior", "fury_rb", 30, { "Battle Shout", "Bloodthirst", "Heroic Strike", "Sunder Armor" })
FlipForeverDB.settings.combatTank = nil
pick("Druid", "bear_rb", 50, {})
BEAR_TANK = C:IsTank()
UnitLevel = oldLevel
AD:CharStore().build = nil
""")
counts = dict(L("COUNTS"))
print("builds per class:", counts, "| problems:", list(L("BAD").values()))
print("destro:", L("DESTRO"), "| fury:", L("FURY"), "| bear is tank:", L("BEAR_TANK"))
assert all(7 <= n <= 10 for n in counts.values()) and len(counts) == 9 and not list(L("BAD").values())
assert "Conflagrate" in L("DESTRO") and "Incinerate" in L("DESTRO") and L("FURY").startswith("Battle Shout,Bloodthirst")
assert L("BEAR_TANK") is True

# --- waypoint arrow (feature branch): direction, distance, targets
lua.execute("""
local A = FlipForever.Arrow
local oldMap = C_Map
C_Map = { GetBestMapForUnit = function() return 77 end,
  GetPlayerMapPosition = function() return { GetXY = function() return 0.5, 0.5 end } end,
  GetMapWorldSize = function() return 1000, 1000 end }
local ns = FlipForever.gatherNS
local oldPP, oldMS = ns and ns.PlayerPos, ns and ns.MapSize
if ns then ns.PlayerPos, ns.MapSize = nil, nil end
local t = { mapID = 77, x = 0.6, y = 0.5 }                 -- 100 yards east
ROT_N, DIST = A:Compute(t, 77, 0.5, 0.5, 0)               -- facing north: point right (-90 degrees)
ROT_E = A:Compute(t, 77, 0.5, 0.5, 3 * math.pi / 2)       -- facing east: straight ahead
OTHER = A:Compute(t, 78, 0.5, 0.5, 0)                     -- target on another map: nothing
SlashCmdList.FLIPFOREVERWAY("60 50")
MANUAL = A:Target()
SHOWN = FlipForeverArrow and FlipForeverArrow:IsShown()
SlashCmdList.FLIPFOREVERWAY("")
CLEARED = A.manual == nil
-- map pin whose position is a plain table (no GetXY), as on some clients
C_Map.HasUserWaypoint = function() return true end
C_Map.GetUserWaypoint = function() return { uiMapID = 77, position = { x = 0.25, y = 0.75 } } end
PIN = A:Target()
C_Map.GetUserWaypoint = function() return { uiMapID = 77, position = {} } end
PIN_BAD = A:Target()
C_Map.GetPlayerMapPosition = function() return { x = 0.4, y = 0.6 } end
POS_PLAIN = table.concat({ select(2, pcall(function() return FlipForever.Arrow.PosXY(C_Map.GetPlayerMapPosition()) end)) }, ",")
if ns then ns.PlayerPos, ns.MapSize = oldPP, oldMS end
C_Map = oldMap
""")
import math as _m
print("arrow: rot north", round(L("ROT_N"), 3), "dist", L("DIST"), "| rot east", round(L("ROT_E") % (2 * _m.pi), 3), "| manual", dict(L("MANUAL")), "| shown", L("SHOWN"))
assert abs(L("ROT_N") + _m.pi / 2) < 1e-9 and abs(L("DIST") - 100) < 1e-9
assert abs(L("ROT_E") % (2 * _m.pi)) < 1e-9 and L("OTHER") is None
assert abs(L("MANUAL").x - 0.6) < 1e-9 and L("MANUAL").mapID == 77 and L("SHOWN") and L("CLEARED") is True
print("arrow plain pin:", L("PIN") and (L("PIN").x, L("PIN").y), "| bad pin:", L("PIN_BAD"), "| plain pos:", L("POS_PLAIN"))
assert abs(L("PIN").x - 0.25) < 1e-9 and abs(L("PIN").y - 0.75) < 1e-9 and L("PIN_BAD") is None
assert L("POS_PLAIN") == "0.4,0.6"

# --- translations keep every placeholder (%d, %s) and colour code in the same order
import re as _re  # noqa: E402
from flipforever import i18n as _i18n  # noqa: E402
_bad = []
for _lang, _table in _i18n.TRANSLATIONS.items():
    for _en, _tr in _table.items():
        for _pat in (r"%[ds]", r"\|c[0-9a-f]{8}|\|r"):
            if _re.findall(_pat, _en) != _re.findall(_pat, _tr):
                _bad.append((_lang, _en))
print("translations checked:", sum(len(t) for t in _i18n.TRANSLATIONS.values()), "| placeholder problems:", _bad[:5])
assert not _bad
lua.execute("""
FlipForeverDB.settings.language = "deDE"
DE_STEP = FlipForever:T("At level %d: %s"):format(20, "Mount")
FlipForeverDB.settings.language = nil
""")
assert L("DE_STEP") == "Auf Stufe 20: Mount"
# chat messages translate, and the plural "s" disappears in other languages
lua.execute("""
FlipForeverDB.settings.language = "frFR"
FR_MAIL = FlipForever:T("|cffffd200Mail:|r %d auction%s sold since your last visit, |cff33ff99+%s|r after the AH cut."):format(2, FlipForever:Plural(2), "1g")
FlipForeverDB.settings.language = "enUS"
EN_PLURAL = FlipForever:Plural(2) .. FlipForever:Plural(1)
FlipForeverDB.settings.language = nil
""")
print("french mail line:", L("FR_MAIL"))
assert "2 enchère(s) vendue(s)" in L("FR_MAIL") and L("EN_PLURAL") == "s"
# the How to use page: every section has all 10 translations and still matches its English text
from flipforever import i18n_help as _help  # noqa: E402
from flipforever.gui import HELP as _HELP  # noqa: E402
# the app scales pixel sizes on a 200% screen, but not character widths, Tcl sizes or real pixels like wraplength
from flipforever import gui as _gui  # noqa: E402
assert [_gui.read_percent(x) for x in ("20%", "20", "0.20", "0,5%", "55 %")] == [0.2, 0.2, 0.2, 0.005, 0.55]
_gui.SCALE = 2.0
_opts = _gui._scaled_options(object.__new__(_gui.ttk.Entry), {"width": 7, "padx": (4, 0), "pady": 3, "wraplength": 90})
_gui.SCALE = 1.0
assert _opts == ("-width", 7, "-padx", "8 0", "-pady", 6, "-wraplength", 90), _opts
assert len(_help.SECTIONS) == len(_HELP) and all(len(r) == 10 for _, r in _help.SECTIONS)
_stale = [s for (s, _), (_, en) in zip(_help.SECTIONS, _HELP) if not en.startswith(s)]
assert not _stale, _stale
assert _help.translate(1, _HELP[1][1], "deDE").startswith("FlipForever findet") and _help.translate(1, "changed", "deDE") == "changed"
# the desktop app: fixed texts of every widget follow the chosen language
import tkinter as _tk  # noqa: E402
from tkinter import ttk as _ttk  # noqa: E402
from flipforever import gui as _gui  # noqa: E402
try:
    _root = _tk.Tk()
    _root.withdraw()
except _tk.TclError:
    _root = None
if _root is not None:
    _i18n.set_language("deDE")
    _lbl = _ttk.Label(_root, text="   search:")
    _btn = _ttk.Button(_root, text="Save settings")
    _free = _ttk.Label(_root, text="Item Name 123")
    _tv = _ttk.Treeview(_root, columns=("a", "b"))
    _tv.heading("a", text="Profit")
    _tv.heading("b", text="Qty")
    _n = _gui.translate_widgets(_root)
    print("app widgets translated:", _n, "|", _lbl.cget("text"), "|", _btn.cget("text"), "|", _tv.heading("a", "text"))
    assert _lbl.cget("text") == "   Suche:" and _btn.cget("text") == "Einstellungen speichern"
    assert _tv.heading("a", "text") == "Gewinn" and _tv.heading("b", "text") == "Menge" and _free.cget("text") == "Item Name 123"
    _i18n.set_language("enUS")
    _root.destroy()

# the app follows the character you play: the one the game saved last, once per new character
_cc = _sqlite3.connect(":memory:")
_cc.row_factory = _sqlite3.Row
_cc.executescript(_store.SCHEMA)
_store.set_param(_cc, "Realm A - Horde", "chars", {"Alt": {"t": 100}, "Main": {"t": 300}})
_store.set_param(_cc, "Realm B - Alliance", "chars", {"Other": {"t": 200}, "Broken": {"t": "x"}})
_cc.execute("INSERT INTO scans VALUES (?,?,?,?)", ("Realm A - Horde", 1, "full", 0))
_cc.execute("INSERT INTO scans VALUES (?,?,?,?)", ("Realm B - Alliance", 1, "full", 0))
print("last played:", _engine.last_played(_cc))
assert _engine.last_played(_cc) == ("Realm A - Horde", "Main", 300)


class _FakeApp:
    def __init__(self, con):
        self.con, self.settings = con, _store.Settings()
        self.settings.save = lambda: None


_fa = _FakeApp(_cc)
_fa.settings.realm, _fa.settings.character = "Realm B - Alliance", "Other"
_sw1 = _gui.App._follow_played_character(_fa)
_fa.settings.character = "Alt"                       # the player picks another one by hand
_sw2 = _gui.App._follow_played_character(_fa)        # same character saved again: the pick stays
_store.set_param(_cc, "Realm B - Alliance", "chars", {"Other": {"t": 400}})
_sw3 = _gui.App._follow_played_character(_fa)        # now another character was played
_fa.settings.auto_character = False
_store.set_param(_cc, "Realm A - Horde", "chars", {"Main": {"t": 500}})
_sw4 = _gui.App._follow_played_character(_fa)        # switched off
print("follow played character:", _sw1, _sw2, _sw3, _sw4, "|", _fa.settings.realm, _fa.settings.character)
assert (_sw1, _sw2, _sw3, _sw4) == ("Main", None, "Other", None)
assert (_fa.settings.realm, _fa.settings.character) == ("Realm B - Alliance", "Other")

# --- test harness: delayed timers wait for their time instead of being dropped (issue P9)
lua.execute("""
FIRED = 0
C_Timer.After(10, function() FIRED = FIRED + 1 end)
RunTimers(5)
EARLY = FIRED
RunTimers(10)
LATE = FIRED
""")
assert L("EARLY") == 0 and L("LATE") == 1, (L("EARLY"), L("LATE"))
print("mock timers: a 10 s timer waits through a 5 s run and fires in the next one")

# --- quest locations (feature branch): start NPCs, learned positions, arrow target
lua.execute("""
local QS, AD = FlipForever.QuestStarts, FlipForever.Advisor
HUNTER_NE = QS:Find("HUNTER", "Taming the Beast - get your first pet", "Alliance", "Night Elf")
DRUID_H = QS:Find("DRUID", "Cure Poison quest (Lessons Anew)", "Horde", "Tauren")
NONE = QS:Find("MAGE", "anything", "Horde", "Orc")
VW_UD = QS:Find("WARLOCK", "Voidwalker class quest", "Horde", "Undead").npc
DS_TAUREN = QS:Find("WARRIOR", "Defensive Stance class quest", "Horde", "Tauren").npc
SORAN = QS:Find("WARLOCK", "Staff or Orb of Soran'ruk quest", "Alliance", "Human").npc
local m, x, y = QS:Locate(HUNTER_NE)
SEED = m and (m .. ":" .. x .. ":" .. y)
-- talk to Turak Runetotem: his position is remembered
local oldMap, oldUN = C_Map, UnitName
C_Map = { GetBestMapForUnit = function() return 1456 end,
  GetPlayerMapPosition = function() return { GetXY = function() return 0.7, 0.3 end } end, GetMapWorldSize = function() return 1000, 1000 end }
local ns = FlipForever.gatherNS
local oldPP = ns and ns.PlayerPos
if ns then ns.PlayerPos = nil end
UnitName = function(u) if u == "npc" then return "Turak Runetotem" end return "Tester" end
Fire("QUEST_DETAIL")
local lm, lx, ly = QS:Locate(DRUID_H)
LEARNED = lm and (lm .. ":" .. lx .. ":" .. ly)
-- the Advisor step for a tauren druid at 14 gets the start NPC and an arrow target
UnitName = oldUN
UnitClass = function() return "Druid", "DRUID" end
UnitRace = function() return "Tauren" end
UnitFactionGroup = function() return "Horde" end
UnitLevel = function() return 14 end
KNOWN = { "Bear Form" }
STEP, TARGET = nil, nil
for _, r in ipairs(AD:Compute()) do
  if r.text:find("Lessons Anew") then STEP = r.text TARGET = r.target and r.target.label WHY = r.why end
end
-- the quest is in the log and its hand-in spot is learned: the step points there instead (switch off: the NPC)
local QH = FlipForever.QuestHelper
local oldLog = QH.Log
QH.Log = function() return { { questID = 7001, title = "Lessons Anew", complete = true, objectives = {} } } end
QH:Entry(7001, "Lessons Anew").turnin = { n = "Mull Thunderhorn", m = 1456, x = 0.6, y = 0.4 }
local function stepTarget()
  for _, r in ipairs(AD:Compute()) do if r.text:find("Lessons Anew") then return r.target and r.target.label end end
end
LEARNED_STEP = stepTarget()
FlipForeverDB.settings.advisorQuestSpots = false
LEARNED_OFF = stepTarget()
FlipForeverDB.settings.advisorQuestSpots = nil
-- quest log button: pins the selected quest's next spot and points the arrow; again removes it
local oldSet = FlipForever.Arrow.SetTarget
local aimed
FlipForever.Arrow.SetTarget = function(_, m, x, y, l) aimed = l end
local ps = QH:PinStore() for k in pairs(ps) do ps[k] = nil end
local on = QH:PinQuest(7001)
local n1 = #QH:PinStore()
local off = QH:PinQuest(7001)
QLOG_PIN = tostring(on) .. ":" .. n1 .. ":" .. tostring(off) .. ":" .. #QH:PinStore() .. ":" .. tostring(QH:PinQuest(9999)) .. ":" .. tostring(aimed)
FlipForever.Arrow.SetTarget = oldSet
QH.Log = oldLog
FlipForeverDB.quests[7001] = nil
if ns then ns.PlayerPos = oldPP end
C_Map = oldMap
""")
print("quest starts:", dict(L("HUNTER_NE")), "| seed", L("SEED"), "| learned", L("LEARNED"))
print("advisor step:", L("STEP"), "| arrow target:", L("TARGET"))
assert L("HUNTER_NE").npc == "Dazalar" and L("DRUID_H").npc == "Turak Runetotem" and L("NONE") is None
assert L("VW_UD") == "Ageron Kargal" and L("DS_TAUREN").startswith("Sorek") and L("SORAN") == "Doan Karhan"
_s = [float(v) for v in L("SEED").split(":")]
assert _s[0] == 1438 and abs(_s[1] - 0.567) < 1e-9 and abs(_s[2] - 0.595) < 1e-9 and L("LEARNED") == "1456:0.7:0.3"
assert "Turak Runetotem" in L("STEP") and L("TARGET") == "Turak Runetotem" and "Click to point" in L("WHY")
print("advisor learned spot:", L("LEARNED_STEP"), "| off:", L("LEARNED_OFF"), "| quest log pin:", L("QLOG_PIN"))
assert L("LEARNED_STEP") == "Hand in: Mull Thunderhorn" and L("LEARNED_OFF") == "Turak Runetotem"
assert L("QLOG_PIN") == "true:1:false:0:false:Lessons Anew - Hand in: Mull Thunderhorn"
# --- gear finder: upgrades already in your bags come first, with an Equip button
lua.execute("""
local FF = FlipForever
local oldModel, oldInfo, oldInstant, oldCont = FF.Planner.Model, C_Item.GetItemInfo, C_Item.GetItemInfoInstant, C_Container
FF.Planner.Model = function() return { [103] = { cur_min = 2000 } } end
local ITEMS = {
  [100] = { "Scaled Chestguard", 2, 28, "INVTYPE_CHEST", 4, 3, { ITEM_MOD_STRENGTH_SHORT = 10 } },
  [103] = { "Heavy Claymore", 2, 25, "INVTYPE_2HWEAPON", 2, 8, { ITEM_MOD_DAMAGE_PER_SECOND_SHORT = 20 } },
}
C_Item.GetItemInfoInstant = function(id) local it = ITEMS[id] if it then return id, "", "", it[4], 0, it[5], it[6] end end
C_Item.GetItemInfo = function(id) local it = ITEMS[id] if it then return it[1], "link:" .. id, it[2], 30, it[3] end end
GetItemStats = function(link) local id = tonumber(link:match("link:(%d+)")) return id and ITEMS[id][7] or nil end
GetInventoryItemLink = function() return nil end
C_Container = { GetContainerNumSlots = function(bag) return bag == 0 and 1 or 0 end,
  GetContainerItemInfo = function(bag, slot) return { itemID = 100, stackCount = 1 } end }
UnitClass = function() return "Warrior", "WARRIOR" end
UnitLevel = function() return 30 end
GetMoney = function() return 100000 end
EQUIPPED_LINK = nil
EquipItemByName = function(link) EQUIPPED_LINK = link end
FF.Gear:Search()
RunTimers(5)
BAGFIRST = FF.Gear.results[1]
FF.Gear:Buy(BAGFIRST)
BAGSTEP = FF.Gear:TopStep()
-- item tooltips say when a piece beats what you wear; a worse or unusable one gets no line
local function upLine(id) local l = FF.Tooltip:Upgrade(id) return l and (l[1] .. " = " .. l[2]) or "none" end
TT_UP = upLine(103)
ITEMS[104] = { "Rusty Bracers", 1, 20, "INVTYPE_WRIST", 4, 3, {} }
TT_NONE = upLine(104) .. "|" .. upLine(999)
FF.Planner.Model, C_Item.GetItemInfo, C_Item.GetItemInfoInstant, C_Container = oldModel, oldInfo, oldInstant, oldCont
""")
print("bag upgrade:", L("BAGFIRST").name, "| bag:", L("BAGFIRST").bag, "| equipped:", L("EQUIPPED_LINK"), "| step:", L("BAGSTEP"))
assert L("BAGFIRST").name == "Scaled Chestguard" and L("BAGFIRST").bag is True and L("EQUIPPED_LINK") == "link:100"
assert L("BAGSTEP").startswith("Equip Scaled Chestguard from your bags")
print("tooltip upgrade line:", L("TT_UP"), "| no line:", L("TT_NONE"))
assert "upgrade for you" in L("TT_UP") and "Main hand" in L("TT_UP") and L("TT_NONE") == "none|none"

# --- app: profit per character
import hashlib as _hashlib  # noqa: E402
for _ev in [(1000, "buy", 2589, "Linen Cloth", 10, 30, None, None, None, 40), (1100, "post", 2589, "Linen Cloth", 10, 45, 5, None, None, None),
            (2000, "invoice", 2589, "Linen Cloth", 10, None, 5, 450, 22, None)]:
    _t, _e, _iid, _nm, _q, _p, _dep, _gross, _cut, _exp = _ev
    _con.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (_hashlib.sha1(repr(_ev).encode()).hexdigest(), _realm, _t, _e, _iid, _nm, _q, _p, _dep, _gross, _cut, _exp, "Altchar"))
_pc = {r["char"]: r for r in _engine.profit_by_char(_con, _realm)}
print("profit per character:", {k: v["realized"] for k, v in _pc.items()})
assert _pc["Altchar"]["realized"] == 128 and _pc["Altchar"]["sold"] == 1 and "Demochar" in _pc

# --- auction length by sell speed (deposit grows with the duration)
lua.execute("""
local T, P = FlipForever.Trader, FlipForever.Planner
local oldSpeed, oldCalc = P.SellsPerDay, C_AuctionHouse.CalculateCommodityDeposit
P.SellsPerDay = function(_, id) return ({ [1] = 100, [2] = 20, [3] = 0.5, [5] = 0.5 })[id] end
DUR = T:DurationFor(1, 2) .. T:DurationFor(2, 2) .. T:DurationFor(3, 2) .. T:DurationFor(4, 2)
-- close to the merchant price, the 24 hour deposit is not worth it
local oldPrice, oldVendor = FlipForever.PriceOf, FlipForever.VendorPrice
FlipForever.PriceOf = function() return 107 end
FlipForever.VendorPrice = function() return 50 end
DUR_CHEAP = T:DurationFor(5, 2)
FlipForever.VendorPrice = function() return 5 end
DUR_DEAR = T:DurationFor(5, 2)
FlipForever.PriceOf, FlipForever.VendorPrice = oldPrice, oldVendor
USED = nil
C_AuctionHouse.CalculateCommodityDeposit = function(id, d, q) USED = d return 10 end
FlipForeverDB.settings.autoDuration = nil
T:Deposit({ id = 1, commodity = true, qty = 5 })
AUTO = USED
FlipForeverDB.settings.autoDuration = false
T:Deposit({ id = 1, commodity = true, qty = 5 })
OFF = USED
FlipForeverDB.settings.autoDuration = nil
P.SellsPerDay, C_AuctionHouse.CalculateCommodityDeposit = oldSpeed, oldCalc
""")
print("durations (100/day, 20/day, 0.5/day, unknown):", L("DUR"), "| deposit asked for duration", L("AUTO"), "| switched off:", L("OFF"))
lua.execute("""
-- a repost without the game's own figure: the last posting's deposit, scaled to the new length
local T, FF = FlipForever.Trader, FlipForever
local calc, vp = C_AuctionHouse.CalculateCommodityDeposit, FF.VendorPrice
C_AuctionHouse.CalculateCommodityDeposit = nil
FlipForeverDB.settings.autoDuration = false        -- the plan's length (2)
local log = FF:DB().log
log[#log + 1] = { e = "post", id = 987655, q = 4, dep = 10, dur = 1 }
REPOST = T:RepostDeposit({ id = 987655, qty = 4 })
table.remove(log)
FF.VendorPrice = function() return 50 end
REPOST = REPOST .. ":" .. T:RepostDeposit({ id = 987655, qty = 4 })
FlipForeverDB.settings.autoDuration = nil
C_AuctionHouse.CalculateCommodityDeposit, FF.VendorPrice = calc, vp
""")
assert L("REPOST") == "40:40", L("REPOST")          # Sweet Nectar x4 in game: 10c for 2 hours, 40c for 8
assert L("DUR_CHEAP") == 2 and L("DUR_DEAR") == 3
assert L("DUR") == "1232" and L("AUTO") == 1 and L("OFF") == 2

# --- combat helper smart mode: cooldowns go first when ready, the rest only moves on after a cast
lua.execute("""
local C, AD = FlipForever.Combat, FlipForever.Advisor
local oldLevel = UnitLevel
FlipForeverDB.settings.combatSmart = nil
FlipForeverDB.settings.combatTarget = false
FlipForeverDB.settings.combatTank = false
UnitClass = function() return "Warrior", "WARRIOR" end
UnitLevel = function() return 50 end
AD:CharStore().build = "arms"
KNOWN = { "Battle Shout", "Rend", "Heroic Strike", "Mortal Strike", "Whirlwind", "Sweeping Strikes" }
TARGET = nil
if not C:Enabled() then C:Toggle() end
C:Rebuild()
CB = FlipForeverCombatButton
SMART_MACRO = CB:GetAttribute("macrotext")
SMART_COUNT = CB:GetAttribute("count")
-- Mortal Strike on cooldown (5 s left), Whirlwind ready: the icon shows Whirlwind
CDS = { ["Mortal Strike"] = 5 }
GetSpellCooldown = function(s) local left = CDS[s] if left then return GetTime() - 1, left + 1 end return 0, 0 end
NEXT1 = C:SmartNext()
CDS["Whirlwind"] = 8; CDS["Sweeping Strikes"] = 20
QueryCastSequence = function(seq) return "Rend" end
NEXT2 = C:SmartNext()
-- every press moves on to the next skill, even when the last one couldn't be cast
ClickButton(CB, false)
SMART_AFTER1 = CB:GetAttribute("macrotext")
NEXT3 = C:SmartNext()
ClickButton(CB, false)
SMART_AFTER2 = CB:GetAttribute("macrotext")
CDS["Recklessness"] = 90; CDS["Bloodrage"] = 1.2
CDTEXT = table.concat({ C.CooldownText("Whirlwind"), C.CooldownText("Recklessness"), C.CooldownText("Bloodrage"), C.CooldownText("Rend"), C.CooldownText(nil) }, ",")
C:UpdateIcons()
C:Toggle()
FlipForeverDB.settings.combatTarget = nil
FlipForeverDB.settings.combatTank = nil
FlipForeverDB.settings.combatSmart = false
UnitLevel = oldLevel
AD:CharStore().build = nil
""")
print("smart macro:", repr(L("SMART_MACRO")))
print("next with MS on cooldown:", L("NEXT1"), "| with all cooldowns busy:", L("NEXT2"))
_m = L("SMART_MACRO")
assert "/cast Mortal Strike\n" in _m and "/cast Whirlwind\n" in _m and "/cast Sweeping Strikes\n" in _m
assert _m.split("\n")[-1] == "/cast Battle Shout" and len(_m) <= 255 and L("SMART_COUNT") >= 3
print("after presses:", repr(L("SMART_AFTER1").split("\n")[-1]), repr(L("SMART_AFTER2").split("\n")[-1]))
assert L("SMART_AFTER1").split("\n")[-1] == "/cast Rend" and L("SMART_AFTER2").split("\n")[-1] == "/cast Heroic Strike"
assert "/cast Mortal Strike\n" in L("SMART_AFTER1")   # cooldowns stay in front of every press
assert L("NEXT1") == "Whirlwind" and L("NEXT2") == "Battle Shout" and L("NEXT3") == "Rend"
print("cooldown texts:", L("CDTEXT"))
assert L("CDTEXT") == "8,2m,,,"

# --- combat helper smart mode, paladin: seal and Judgement in a cast sequence, cooldowns and filler after it
lua.execute("""
local C, AD = FlipForever.Combat, FlipForever.Advisor
local oldLevel = UnitLevel
FlipForeverDB.settings.combatSmart = nil
FlipForeverDB.settings.combatTarget = false
FlipForeverDB.settings.combatTank = false
UnitClass = function() return "Paladin", "PALADIN" end
UnitLevel = function() return 20 end
AD:CharStore().build = nil
KNOWN = { "Seal of Righteousness", "Judgement", "Consecration", "Holy Strike" }
TARGET = nil
CDS = {}
QueryCastSequence = function(seq) return "Judgement" end
if not C:Enabled() then C:Toggle() end
C:Rebuild()
CB = FlipForeverCombatButton
PALA_MACRO = CB:GetAttribute("macrotext")
PALA_COUNT = CB:GetAttribute("count")
PALA_NEXT1 = C:SmartNext()
CDS["Judgement"] = 6
PALA_NEXT2 = C:SmartNext()
CDS["Consecration"] = 5
PALA_NEXT3 = C:SmartNext()
ClickButton(CB, false)
PALA_AFTER = CB:GetAttribute("macrotext")
C:UpdateIcons()
C:Toggle()
FlipForeverDB.settings.combatTarget = nil
FlipForeverDB.settings.combatTank = nil
FlipForeverDB.settings.combatSmart = false
UnitLevel = oldLevel
""")
print("paladin macro:", repr(L("PALA_MACRO")), "| next:", L("PALA_NEXT1"), L("PALA_NEXT2"), L("PALA_NEXT3"))
_p = L("PALA_MACRO").split("\n")
assert _p[0] == "/startattack" and _p[1] == "/castsequence reset=target/combat Seal of Righteousness, Judgement"
assert "/cast Consecration" in _p and _p[-1] == "/cast Holy Strike" and _p.index("/cast Consecration") < _p.index("/cast Holy Strike")
assert L("PALA_COUNT") == 0 and L("PALA_AFTER") == L("PALA_MACRO")   # one macro for every press
assert L("PALA_NEXT1") == "Judgement" and L("PALA_NEXT2") == "Consecration" and L("PALA_NEXT3") == "Holy Strike"

# --- paladin: the big icon follows the seal/Judgement sequence after each cast; missing buffs go first out of combat
lua.execute("""
local C, AD = FlipForever.Combat, FlipForever.Advisor
local oldLevel, oldName, oldQuery = UnitLevel, C_Spell.GetSpellName, QueryCastSequence
FlipForeverDB.settings.combatSmart = nil
FlipForeverDB.settings.combatTarget = false
FlipForeverDB.settings.combatTank = false
UnitClass = function() return "Paladin", "PALADIN" end
UnitLevel = function() return 20 end
AD:CharStore().build = nil
KNOWN = { "Seal of Righteousness", "Judgement", "Consecration", "Holy Strike", "Blessing of Might", "Devotion Aura" }
TARGET = nil
CDS = {}
PBUFFS = {}
UnitBuff = function(unit, i) return PBUFFS[i] end
-- the game's answer: position first, then item, then spell
QueryCastSequence = function(seq) return 1, nil, "Seal of Righteousness" end
local IDS = { [1] = "Seal of Righteousness", [2] = "Judgement", [3] = "Consecration" }
C_Spell.GetSpellName = function(id) return IDS[id] end
if not C:Enabled() then C:Toggle() end
FlipForeverCombatButton.label = { SetText = function(s, t) s.text = t end }   -- keeps the label text
C:Rebuild()
CB = FlipForeverCombatButton
BUFF_MACRO =CB:GetAttribute("macrotext")
BUFF_LABEL = CB.label.text
PBUFFS = { "Greater Blessing of Might" }
Fire("UNIT_AURA", "player")
BUFF_MACRO2 = CB:GetAttribute("macrotext")
PBUFFS = { "Greater Blessing of Might", "Devotion Aura" }
Fire("UNIT_AURA", "player")
BUFF_MACRO3 = CB:GetAttribute("macrotext")
-- auras hidden by the game (around fights): no error, the last answer stays
local oldUB, oldSecret = UnitBuff, issecretvalue
UnitBuff = function() error("Auras cannot be accessed when secret") end
HIDDEN_OK, HIDDEN_MISS = pcall(function() return #C:MissingBuffs() end)
UnitBuff = oldUB
issecretvalue = function(v) return v == "Devotion Aura" end
HIDDEN_NIL = C.PlayerBuffNames() == nil
issecretvalue = function(v) return v == "SECRET" end
CHAT_OK = pcall(Fire, "CHAT_MSG_SYSTEM", "SECRET")
issecretvalue = oldSecret
SEQ0 = C:SmartNext()
Fire("UNIT_SPELLCAST_SUCCEEDED", "player", "g1", 1)
SEQ1 = C:SmartNext()
SEQ1_LABEL = CB.label.text
Fire("UNIT_SPELLCAST_SUCCEEDED", "player", "g2", 3)   -- Consecration: not in the sequence
SEQ2 = C:SmartNext()
Fire("UNIT_SPELLCAST_SUCCEEDED", "party1", "g3", 2)   -- someone else
SEQ3 = C:SmartNext()
Fire("UNIT_SPELLCAST_SUCCEEDED", "player", "g4", 2)
SEQ4 = C:SmartNext()
Fire("UNIT_SPELLCAST_SUCCEEDED", "player", "g5", 1)
local oldLock = InCombatLockdown
InCombatLockdown = function() return true end
Fire("PLAYER_TARGET_CHANGED")
SEQ5 = C:SmartNext()
InCombatLockdown = oldLock
FlipForeverDB.settings.combatBuffs = false
PBUFFS = {}
C:Rebuild()
BUFF_OFF = CB:GetAttribute("macrotext")
FlipForeverDB.settings.combatBuffs = nil
C:Toggle()
UnitBuff, PBUFFS = nil, nil
C_Spell.GetSpellName, QueryCastSequence, UnitLevel = oldName, oldQuery, oldLevel
FlipForeverDB.settings.combatTarget = nil
FlipForeverDB.settings.combatTank = nil
FlipForeverDB.settings.combatSmart = false
""")
print("buffs first:", repr(L("BUFF_MACRO").split("\n")[:3]), "|", L("BUFF_LABEL"))
assert L("BUFF_MACRO").startswith("/cast [nocombat] Blessing of Might\n/cast [nocombat] Devotion Aura\n/startattack\n/castsequence")
assert L("BUFF_LABEL") == "Blessing of Might (before the fight)"
assert L("BUFF_MACRO2").startswith("/cast [nocombat] Devotion Aura\n/startattack")   # Greater Blessing counts
assert L("BUFF_MACRO3").startswith("/startattack") and len(L("BUFF_MACRO")) <= 255
print("hidden auras:", L("HIDDEN_OK"), L("HIDDEN_MISS"), L("HIDDEN_NIL"), "| hidden chat text:", L("CHAT_OK"))
assert L("HIDDEN_OK") is True and L("HIDDEN_MISS") == 0 and L("HIDDEN_NIL") is True and L("CHAT_OK") is True
print("sequence icon:", L("SEQ0"), L("SEQ1"), L("SEQ2"), L("SEQ3"), L("SEQ4"), "| new target in combat:", L("SEQ5"))
assert L("SEQ0") == "Seal of Righteousness" and L("SEQ1") == "Judgement" and L("SEQ1_LABEL") == "Judgement"
assert L("SEQ2") == "Judgement" and L("SEQ3") == "Judgement" and L("SEQ4") == "Seal of Righteousness"
assert L("SEQ5") == "Seal of Righteousness"
assert L("BUFF_OFF").startswith("/startattack")   # switched off in Settings: no buff lines

# --- a blocked action is kept in the error list with the function name
lua.execute("""
FlipForeverDB.errors = {}
local oldLock = InCombatLockdown
InCombatLockdown = function() return true end
Fire("ADDON_ACTION_BLOCKED", "SomeOtherAddon", "CastSpellByName()")
Fire("ADDON_ACTION_BLOCKED", "FlipForever", "StopMovingOrSizing()")
InCombatLockdown = oldLock
BLOCKED_N = #FlipForeverDB.errors
BLOCKED_MSG = FlipForeverDB.errors[1] and FlipForeverDB.errors[1].msg or ""
""")
print("blocked actions kept:", L("BLOCKED_N"), L("BLOCKED_MSG"))
assert L("BLOCKED_N") == 1 and L("BLOCKED_MSG") == "blocked: StopMovingOrSizing() (in combat)"

# --- combat helper key: + by default (main keyboard and numpad), your own key replaces it, Clear removes it
lua.execute("""
local C = FlipForever.Combat
BOUND = {}
local oldSet = SetOverrideBindingClick
EBOUND = {}
SetOverrideBindingClick = function(owner, prio, key, button)
  if button == "FlipForeverEmergencyButton" then EBOUND[#EBOUND + 1] = key else BOUND[#BOUND + 1] = key end
end
FlipForeverDB.settings.combatKey = nil
if not C:Enabled() then C:Toggle() end
BOUND = {}
C:Apply()
KEYS_DEFAULT = table.concat(BOUND, ",")
EKEYS = {}
for _, k in ipairs(FlipForever.CombatGuide:Keys()) do EKEYS[#EKEYS + 1] = k end
EKEYS = table.concat(EKEYS, ",")
BOUND = {}
C:SetKey("F")
KEYS_OWN = table.concat(BOUND, ",")
BOUND = {}
C:SetKey(nil)
KEYS_CLEARED = table.concat(BOUND, ",")
STORED = tostring(FlipForeverDB.settings.combatKey)
FlipForeverDB.settings.combatKey = nil
C:Toggle()
SetOverrideBindingClick = oldSet
""")
print("combat keys: default", L("KEYS_DEFAULT"), "| own", L("KEYS_OWN"), "| cleared", repr(L("KEYS_CLEARED")), "| stored", L("STORED"))
assert L("EKEYS") == "SHIFT-+,SHIFT-NUMPADPLUS", L("EKEYS")   # emergency key: Shift + the combat key
assert L("KEYS_DEFAULT") == "+,NUMPADPLUS" and L("KEYS_OWN") == "F" and L("KEYS_CLEARED") == "" and L("STORED") == "false"

# --- per-character plans
lua.execute("""
FlipForever_Plan = nil
FlipForever_Plans = {
  ["Tester @ Testrealm - Horde"] = { generated = 1, budget = 5000, buy = { {id=1, max=10, qty=1} }, sell = {} },
  ["Alt @ Testrealm - Horde"] = { generated = 2, budget = 99, buy = {}, sell = {} },
}
""")
print("plan for Tester:", L("FlipForever:Plan().budget"), "| char record:", L("FlipForever:UpdateChar() or FlipForeverDB.realms['Testrealm - Horde'].chars.Tester.money"))
assert L("FlipForever:Plan().budget") == 5000
lua.execute("UnitName = function() return 'Other' end")
print("plan for char without list:", L("FlipForever:Plan()"))
assert L("FlipForever:Plan()") is None
lua.execute("FlipForever.Trader:StartBuying()")
print("status:", L("FlipForever.status"))
assert "No shopping list for Other" in L("FlipForever.status")

# --- mailbox: collect auction gold (sale invoices only)
lua.execute("""
DropTimers()
printed = {}
TAKEN = {}
INBOX = {
  {name="Linen Cloth", bid=3000, cut=150, dep=0, count=30, daysLeft=29},
  {name="Won item", kind="buyer", bid=500, money=0, items=1, daysLeft=29},
  {name="Letter", kind="none", money=1000, daysLeft=29},
  {name="Wool Cloth", bid=2000, cut=100, dep=0, count=10, daysLeft=29},
  {name="Expired", kind="seller", bid=0, money=0, items=1, daysLeft=29},
}
Fire("MAIL_SHOW")
MAILBTN_BEFORE = FlipForeverMailButton.text
MAILN, MAILG = FlipForever:SaleMail()
FlipForeverMailButton.OnClick()
RunTimers(10)
MAILBTN_AFTER = FlipForeverMailButton.text
MAILLEFT = #INBOX
COLLECTMSG = printed[#printed]
""")
print("mail button:", L("MAILBTN_BEFORE"), "->", L("MAILBTN_AFTER"), "| taken:", list(L("TAKEN").values()), "|", L("COLLECTMSG"))
assert L("MAILN") == 2 and L("MAILG") == 4750
assert list(L("TAKEN").values()) == ["Wool Cloth", "Linen Cloth"]
assert L("MAILLEFT") == 3 and "2 sale mails" in L("COLLECTMSG") and "No auction gold" in L("MAILBTN_AFTER")

# --- Overview: this week's profit (today and the 6 days before)
lua.execute("""
UnitName = function() return 'Weekly' end
local log = FlipForever:DB().log
table.insert(log, { e = "invoice", char = "Weekly", t = NOW - 3 * 86400, gross = 10000, cut = 500 })
table.insert(log, { e = "buy", char = "Weekly", t = NOW - 2 * 86400, q = 2, p = 1500 })
table.insert(log, { e = "invoice", char = "Weekly", t = NOW - 9 * 86400, gross = 99999, cut = 0 })
WEEKLINE = FlipForever:WeekLine()
WEEK_TODAY = FlipForever:Today().sales
UnitName = function() return 'Nobody' end
WEEKNONE = FlipForever:WeekLine()
UnitName = function() return 'Tester' end
""")
print("week:", L("WEEKLINE"), "|", L("WEEKNONE"))
assert "+65s" in L("WEEKLINE") and "sold 95s" in L("WEEKLINE") and L("WEEK_TODAY") == 0 and "no trades" in L("WEEKNONE")

# --- spell names on a non-English client (looked up by spell ID)
lua.execute("""
local S, C, AD = FlipForever.Spells, FlipForever.Combat, FlipForever.Advisor
local DE = { [116] = "Frostblitz", [133] = "Feuerball", [2136] = "Feuerschlag", [122] = "Frostnova" }
local oldKnown, oldName, oldLocale = KNOWN, C_Spell.GetSpellName, GetLocale
EN_LOCAL = S:Local("Frostbolt")
GetLocale = function() return "deDE" end
C_Spell.GetSpellName = function(id) return DE[id] end
S:Reset()
KNOWN = { "Frostblitz", "Feuerball", "Feuerschlag" }
DE_LOCAL = S:Local("Frostbolt") .. "|" .. S:Local("Holy Strike") .. "|" .. S:English("Feuerschlag") .. "|" .. S:English("Unbekannt")
local known = AD:KnownSpells()
DE_KNOWN = (known["Frostbolt"] and known["Frostblitz"] and known["Fire Blast"]) and true or false
local oldTarget = TARGET
TARGET = nil
local steps = C:BuildSteps()
TARGET = oldTarget
local out = {}
for i, s in ipairs(steps) do out[i] = S:Local(s) end
DE_STEPS = table.concat(out, ",")
DE_CD = C:HasCooldown("Feuerschlag")
KNOWN, C_Spell.GetSpellName, GetLocale = oldKnown, oldName, oldLocale
S:Reset()
""")
print("spells: en", L("EN_LOCAL"), "| de", L("DE_LOCAL"), "| steps", L("DE_STEPS"))
assert L("EN_LOCAL") == "Frostbolt" and L("DE_LOCAL") == "Frostblitz|Holy Strike|Fire Blast|Unbekannt"
_de = L("DE_STEPS")
assert L("DE_KNOWN") is True and L("DE_CD") is True and _de
assert ("Feuerball" in _de or "Frostblitz" in _de) and not any(e in _de for e in ("Fireball", "Frostbolt", "Fire Blast"))

# --- random-stat gear: the scan keeps each version, the gear finder scores each on its own stats
lua.execute("""
local FF = FlipForever
local oldModel, oldInfo, oldInstant, oldStats = FF.Planner.Model, C_Item.GetItemInfo, C_Item.GetItemInfoInstant, GetItemStats
local oldClass, oldLevel, oldMoney, oldCont = UnitClass, UnitLevel, GetMoney, C_Container
-- the scan: three listings of one bracer in two versions, plus cloth (not gear)
REPL = {
  { name = "Bracers", count = 1, buyout = 900, id = 105, link = "item:105:0:0:0:0:0:1200:0" },
  { name = "Bracers", count = 1, buyout = 700, id = 105, link = "item:105:0:0:0:0:0:1200:0" },
  { name = "Bracers", count = 1, buyout = 500, id = 105, link = "item:105:0:0:0:0:0:1700:0" },
  { name = "Linen Cloth", count = 20, buyout = 2000, id = 2589, link = "item:2589:0:0:0:0:0:0:0" },
}
C_AuctionHouse.GetNumReplicateItems = function() return #REPL end
C_AuctionHouse.GetReplicateItemLink = function(i) return REPL[i + 1].link end
C_Item.GetItemInfoInstant = function(id) if id == 105 then return id, "", "", "INVTYPE_WRIST", 0, 4, 3 end return id, "", "", "", 0, 7, 0 end
FF.Scan:ProcessReplicate({ own = false })
RunTimers(1)
local v = FF.Scan.variants[105]
VAR_1200, VAR_1700, VAR_CLOTH = v and v[1200] and v[1200].price, v and v[1700] and v[1700].price, FF.Scan.variants[2589] and 1 or 0
-- the gear finder: "of the Bear" (1200, strength) beats "of the Owl" (1700, intellect) for a warrior
FF.Planner.Model = function() return { [105] = { cur_min = 500 } } end
C_Item.GetItemInfo = function(l)
  if l == "item:105:0:0:0:0:0:1200:0" then return "Bracers of the Bear", l, 2, 20, 18 end
  if l == "item:105:0:0:0:0:0:1700:0" then return "Bracers of the Owl", l, 2, 20, 18 end
  if l == 105 then return "Bracers", "item:105:0:0:0:0:0:0:0", 2, 20, 18 end
end
GetItemStats = function(l)
  if l:find(":1200:") then return { ITEM_MOD_STRENGTH_SHORT = 6, ITEM_MOD_STAMINA_SHORT = 6 } end
  if l:find(":1700:") then return { ITEM_MOD_INTELLECT_SHORT = 6, ITEM_MOD_SPIRIT_SHORT = 6 } end
  return {}
end
UnitClass = function() return "Warrior", "WARRIOR" end
UnitLevel = function() return 25 end
GetMoney = function() return 100000 end
C_Container = nil
FF.Gear:Search()
RunTimers(5)
local top = FF.Gear.results[1]
GEAR_VAR = top and (top.name .. "|" .. tostring(top.suffix) .. "|" .. top.price) or "none"
-- buying asks the auction house for that version only
calls = {}
FF.Trader:StartBuying({ { id = 105, qty = 1, max = 1000, suffix = 1200 } }, "gear upgrade")
RunTimers(1)
BUY_SUFFIX = FF.Trader.searchSuffix
FF.Trader:Stop()
FF.Scan.variants = nil
REPL = {}
FF.Planner.Model, C_Item.GetItemInfo, C_Item.GetItemInfoInstant, GetItemStats = oldModel, oldInfo, oldInstant, oldStats
UnitClass, UnitLevel, GetMoney, C_Container = oldClass, oldLevel, oldMoney, oldCont
""")
print("gear versions: bear", L("VAR_1200"), "owl", L("VAR_1700"), "| top:", L("GEAR_VAR"), "| buy suffix:", L("BUY_SUFFIX"))
assert L("VAR_1200") == 700 and L("VAR_1700") == 500 and L("VAR_CLOTH") == 0
assert L("GEAR_VAR") == "Bracers of the Bear|1200|700" and L("BUY_SUFFIX") == 1200
_ls = (L("FlipForever:LinkSuffix('item:105:0:0:0:0:0:-23:0')"), L("FlipForever:LinkSuffix(nil)"))
print("link suffixes:", _ls)
assert _ls == (-23, 0)

# --- errors are kept for bug reports; the app copies them without user names or paths
lua.execute("""
FlipForeverDB.errors = nil
FlipForever:On("FF_TEST_BOOM", function() error("boom at C:\\\\Users\\\\Somebody\\\\x.lua") end)
Fire("FF_TEST_BOOM")
for i = 1, 25 do FlipForever:RecordError("loop", "e" .. i) end
ERR_N = #FlipForeverDB.errors
ERR_LAST = FlipForeverDB.errors[ERR_N].msg
printed = {}
SlashCmdList.FLIPFOREVER("errors")
ERR_CMD = table.concat(printed, "\\n")
""")
assert L("ERR_N") == 20 and L("ERR_LAST") == "e25"
assert "Last 5 errors" in L("ERR_CMD") and "loop: e25" in L("ERR_CMD") and "e20" not in L("ERR_CMD")
import tempfile as _tf  # noqa: E402
from pathlib import Path  # noqa: E402
from flipforever import store as _store2  # noqa: E402
with _tf.TemporaryDirectory() as _d:
    _wow = Path(_d) / "_forever_"
    _sv = _wow / "WTF" / "Account" / "ACC" / "SavedVariables"
    _sv.mkdir(parents=True)
    (_sv / "FlipForever.lua").write_text(
        'FlipForeverDB = {\n["errors"] = {\n{ ["t"] = 1700000000, ["v"] = "2.5.0-beta.25", ["where"] = "AUCTION_HOUSE_SHOW", '
        '["msg"] = "Interface\\\\AddOns\\\\FlipForever\\\\Trader.lua:12: boom in C:\\\\Users\\\\Somebody\\\\file" },\n},\n}\n',
        encoding="utf-8")
    _toc = _wow / "Interface" / "AddOns" / "FlipForever"
    _toc.mkdir(parents=True)
    (_toc / "FlipForever.toc").write_text("## Title: FlipForever\n## Version: 2.5.0-beta.25\n", encoding="utf-8")
    _s = _store2.Settings()
    _s.wow_path, _s.account = str(_wow), "ACC"
    _rep = _engine.bug_report_text(_s, "2.5.0-beta.25", now=1700000100)
print("bug report:\n" + _rep)
assert "Addon version: 2.5.0-beta.25" in _rep and "AUCTION_HOUSE_SHOW" in _rep and "Trader.lua:12" in _rep
assert "Somebody" not in _rep and "ACC" not in _rep and _d not in _rep

# --- the Advisor is one click away: title-bar button, clickable next step, key binding names
lua.execute("""
local FF = FlipForever
FF.Hub:Toggle()
local f = _G.FlipForeverHub
local shown = 0
local oldShow, oldToggle = FF.Advisor.Show, FF.Advisor.Toggle
FF.Advisor.Show = function() shown = shown + 1 end
FF.Advisor.Toggle = function() shown = shown + 1 end
f.advisorBtn.OnClick()
f.pages.overview.adviceClick.OnClick()
ADV_OPENED = shown
FF.Advisor.Show, FF.Advisor.Toggle = oldShow, oldToggle
BIND_NAME = BINDING_NAME_FLIPFOREVER_ADVISOR
""")
assert L("ADV_OPENED") == 2 and "Advisor" in L("BIND_NAME")
assert (ADDON / "Bindings.xml").read_text(encoding="utf-8").count("FlipForever.Advisor:Toggle()") == 1

# --- Gear tab: hovering an item shows it with all stats, next to what you wear
lua.execute("""
local FF = FlipForever
TIPS = {}
local function tip(name)
  local t = {}
  for _, m in ipairs({ "SetOwner", "SetHyperlink", "AddLine", "Show", "Hide", "ClearAllPoints", "SetPoint" }) do
    t[m] = function(self, a) table.insert(TIPS, name .. ":" .. m .. ":" .. tostring(a)) end
  end
  return t
end
GameTooltip = tip("GT")
GameTooltip_ShowCompareItem = function(t) table.insert(TIPS, "compare") end
FF.Hub:SelectTab("gear")
local pg = FlipForeverHub.pages.gear
pg.rows[1].data = { link = "item:105:0:0:0:0:0:1200:0", pct = 0.25, slot = 9 }
pg.rows[1].hover.OnEnter(pg.rows[1].hover)
GEAR_TIPS = table.concat(TIPS, " | ")
""")
print("gear hover:", L("GEAR_TIPS"))
assert "GT:SetHyperlink:item:105" in L("GEAR_TIPS") and "compare" in L("GEAR_TIPS") and "25%" in L("GEAR_TIPS")

# --- the autopilot is turned off for players: it can't be switched on
lua.execute("""
local A = FlipForever.Auto
A.AVAILABLE = AUTO_SHIPPED
FlipForeverDB.settings.auto = false
printed = {}
A:SetEnabled(true)
AUTO_ON = A:Enabled()
AUTO_MSG = printed[1] or ""
A.AVAILABLE = true
""")
assert L("AUTO_SHIPPED") is False and L("AUTO_ON") is False and "turned off for now" in L("AUTO_MSG")

# --- druids: each press casts the skill for the form you're in (bear, cat or caster)
lua.execute("""
local FF, C, AD = FlipForever, FlipForever.Combat, FlipForever.Advisor
local oldClass, oldLevel, oldKnown = UnitClass, UnitLevel, KNOWN
UnitClass = function() return "Druid", "DRUID" end
UnitLevel = function() return 24 end
KNOWN = { "Bear Form", "Cat Form", "Wrath", "Moonfire", "Maul", "Demoralizing Roar", "Swipe", "Claw", "Rake", "Rip", "Ferocious Bite" }
FORMS = { "Bear Form", "Aquatic Form", "Cat Form" }
CURFORM = 0
GetNumShapeshiftForms = function() return #FORMS end
GetShapeshiftFormInfo = function(i) return "icon", FORMS[i], false, true end
GetShapeshiftForm = function() return CURFORM end
AD:CharStore().build = nil
if not C:Enabled() then C:Toggle() end
C:Rebuild()
local B = FlipForeverCombatButton
DRUID_M1 = B:GetAttribute("macrotext")
CURFORM = 1
C:UpdateIcons()
DRUID_BEAR_STEP = C.formSteps[1] and C.formSteps[1][1]
C:Toggle()
C.formSteps = nil
UnitClass, UnitLevel, KNOWN = oldClass, oldLevel, oldKnown
""")
print("druid press 1:", repr(L("DRUID_M1")), "| bear step:", L("DRUID_BEAR_STEP"))
_dm = L("DRUID_M1")
assert "[form:1] " in _dm and "[form:3] " in _dm and "/startattack [form:1/3]" in _dm and len(_dm) <= 255
assert _dm.split("; ")[-1] in ("Moonfire", "Wrath") and L("DRUID_BEAR_STEP") in ("Demoralizing Roar", "Maul", "Swipe")

# --- the character record keeps the Advisor's data; an empty realm name doesn't split the data
lua.execute("""
local FF = FlipForever
local rec = FF:DB().chars[UnitName("player")]
rec.build, rec.advisor = "arms", { steps = { "x" } }
FF:UpdateChar()
REC_KEPT = (FF:DB().chars[UnitName("player")].build == "arms" and FF:DB().chars[UnitName("player")].advisor ~= nil) and true or false
local oldRealm = GetRealmName
GetRealmName = function() return "" end
KEY_EMPTY = FF:RealmKey()
-- data that an older version saved under " - Horde" moves to the real realm
FlipForeverDB.realms[" - Horde"] = { scans = { { t = 5, d = "" } }, chars = { Alt = { level = 3, t = 9 } } }
GetRealmName = oldRealm
local before = #FF:DB().scans
FF:MergeEmptyRealm()
MERGED = (FlipForeverDB.realms[" - Horde"] == nil and #FF:DB().scans == before + 1 and FF:DB().chars.Alt.level == 3) and true or false
""")
print("record kept:", L("REC_KEPT"), "| empty realm key:", L("KEY_EMPTY"), "| merged:", L("MERGED"))
assert L("REC_KEPT") is True and L("KEY_EMPTY") == "Testrealm - Horde" and L("MERGED") is True
# --- characters on two realms: a new character on another realm never borrows the last realm while the name is empty
lua.execute("""
local FF = FlipForever
local oldRealm, oldName = GetRealmName, UnitName
local realmName, me = "PvP RP Realm", "Newbie"
GetRealmName = function() return realmName end
UnitName = function(u) if u == "player" then return me end return oldName(u) end
local k1 = FF:RealmKey()                 -- Newbie seen on the PvP realm
me, realmName = "Oldie", "Testrealm"
FF:RealmKey()                            -- Oldie plays last, on the first realm
realmName = ""
local k2 = FF:RealmKey()                 -- Oldie, no name: his own realm
me = "Newbie"
local k3 = FF:RealmKey()                 -- Newbie, no name: the PvP realm, not the last one used
me = "Fresh"
local k4 = FF:RealmKey()                 -- never seen: held under " - Horde" until the name is known
TWO_REALMS = table.concat({ k1, k2, k3, "[" .. k4 .. "]" }, "|")
FlipForeverDB.charRealms["Newbie - Horde"], FlipForeverDB.charRealms["Oldie - Horde"] = nil, nil
FlipForeverDB.realms["PvP RP Realm - Horde"] = nil
GetRealmName, UnitName = oldRealm, oldName
FF:RealmKey()
""")
print("two realms:", L("TWO_REALMS"))
assert L("TWO_REALMS") == "PvP RP Realm - Horde|Testrealm - Horde|PvP RP Realm - Horde|[ - Horde]", L("TWO_REALMS")
# --- WoW: Forever keeps the first realm's long name after a realm switch; the short name decides
lua.execute("""
local FF = FlipForever
local oldRealm = GetRealmName
GetRealmName = function() return "CAMWOW EU4 Realm 1 PvE" end
RegionalUniqueNamesEnabled = function() return true end
Enum.GameRule = { PvPRuleset = 1, RPRuleset = 2, HardcoreRuleset = 3 }
local active = { [1] = true, [2] = true }
C_GameRules = { IsGameRuleActive = function(r) return active[r] or false end }
NORM1 = FF:RealmKey()
active = {}
NORM2 = FF:RealmKey()
active = { [1] = true }
RegionalUniqueNamesEnabled = function() return false end
NORM3 = FF:RealmKey()
RegionalUniqueNamesEnabled, C_GameRules, Enum.GameRule = nil, nil, nil
GetRealmName = oldRealm
FlipForeverDB.realms["RPPvP - Horde"], FlipForeverDB.realms["CAMWOW EU4 Realm 1 PvE - Horde"] = nil, nil
FF:RealmKey()
""")
print("short realm name:", L("NORM1"), "|", L("NORM2"), "|", L("NORM3"))
assert L("NORM1") == "RPPvP - Horde" and L("NORM2") == "CAMWOW EU4 Realm 1 PvE - Horde" and L("NORM3") == "CAMWOW EU4 Realm 1 PvE - Horde"

# --- your auctions: which listings the newest scan undercuts
lua.execute("""
local FF = FlipForever
local oldModel = FF.Planner.Model
FF.Planner.Model = function() return { [501] = { cur_min = 900 }, [502] = { cur_min = 2000 }, [503] = { cur_min = 50 } } end
OWNED = {
  { itemKey = { itemID = 501 }, buyoutAmount = 1000, quantity = 5, status = 0 },   -- undercut by 1s, x5
  { itemKey = { itemID = 502 }, buyoutAmount = 2000, quantity = 1, status = 0 },   -- still cheapest
  { itemKey = { itemID = 503 }, buyoutAmount = 80, quantity = 20, status = 0 },    -- undercut by 30c, x20
  { itemKey = { itemID = 504 }, buyoutAmount = 500, quantity = 1, status = 1 },    -- sold, ignored
}
OWNED_QUERIED = 0
C_AuctionHouse.QueryOwnedAuctions = function() OWNED_QUERIED = OWNED_QUERIED + 1 end
C_AuctionHouse.GetNumOwnedAuctions = function() return #OWNED end
C_AuctionHouse.GetOwnedAuctionInfo = function(i) return OWNED[i] end
printed = {}
FlipForeverDB.settings.matsList = false   -- only the undercut lines are counted here
Fire("AUCTION_HOUSE_SHOW")
FlipForeverDB.settings.matsList = nil
Fire("OWNED_AUCTIONS_UPDATED")
Fire("OWNED_AUCTIONS_UPDATED")   -- a second update in the same visit stays quiet
OWN_MSGS = #printed
OWN_MSG = printed[1]
OWN_LINE = FF.Auctions:Line()
OWN_FIRST = FF.Auctions.undercut[1].id
local saved = FF.Advisor:CharStore().auctions
OWN_SAVED = saved and (saved.up .. "/" .. saved.n .. "/" .. saved.undercut[1].mine) or "none"
FF.Planner.Model = oldModel
""")
print("own auctions:", L("OWN_MSG"), "|", L("OWN_LINE"))
assert L("OWNED_QUERIED") >= 1 and L("OWN_MSGS") == 2 and "2 of your 3 auctions are undercut" in L("OWN_MSG")
assert "cancel and repost only where that pays" in L("printed[2]")   # the undercut fix is offered
assert L("OWN_FIRST") == 503 and "3 up" in L("OWN_LINE") and "2 undercut" in L("OWN_LINE")
print("saved for the app:", L("OWN_SAVED"))
assert L("OWN_SAVED") == "3/2/80"

# --- Overview: age of the newest scan
lua.execute("""
local scans = FlipForever:DB().scans
scans[#scans + 1] = { t = NOW - 25 * 60, d = "" }
AGE_FRESH = FlipForever:ScanAgeLine()
scans[#scans].t = NOW - 7 * 3600
AGE_OLD = FlipForever:ScanAgeLine()
scans[#scans] = nil
""")
print("scan age:", L("AGE_FRESH"), "|", L("AGE_OLD"))
assert L("AGE_FRESH") == "Last scan: 25 min ago" and "7 h ago" in L("AGE_OLD") and "scan again" in L("AGE_OLD")

# --- gear finder: alert only for upgrades that are new since the last search
lua.execute("""
local G = FlipForever.Gear
G.known = nil
ALERTS = {}
printed = {}
local a = { id = 501, name = "Sturdy Belt", slot = 6, price = 900 }
local b = { id = 502, name = "Keen Dagger", slot = 16, price = 4000 }
local bag = { id = 503, name = "Old Boots", slot = 8, bag = true, price = 0 }
GA1 = #G:Announce({ a }, true)              -- first search learns, no alert
GA_PRINT1 = #printed
GA2 = #G:Announce({ a, b, bag }, true)      -- the dagger is new
GA_MSG = printed[#printed]
GA_SOUND = #ALERTS
GA3 = #G:Announce({ a, b }, true)           -- nothing new
FlipForeverDB.settings.gearAlert = false
G.known["502:0"] = nil
printed = {}
GA4 = #G:Announce({ b }, true)
GA_PRINT4 = #printed
FlipForeverDB.settings.gearAlert = nil
""")
print("gear alert:", L("GA_MSG"))
assert L("GA1") == 0 and L("GA_PRINT1") == 0 and L("GA2") == 1 and "Keen Dagger" in L("GA_MSG") and L("GA_SOUND") == 1
assert L("GA3") == 0 and L("GA4") == 1 and L("GA_PRINT4") == 0

# --- talent overlay: the chosen build on the game's Talents window
lua.execute("""
local TO = FlipForever.TalentOverlay
SAVED_TALENTS = TALENTS
SAVED_CLASS = UnitClass
function UnitClass() return "Mage", "MAGE" end
TALENTS = { {"Improved Frostbolt", 5, 5}, {"Precision", 3, 3}, {"Frostbite", 1, 3}, {"Ice Shards", 0, 3}, {"Ice Lance", 0, 1} }
FlipForever.Advisor:CharStore().build = nil
PLEVEL = 22
-- the load-on-demand Talents window with five talent buttons
TF = CreateFrame("Frame", "TalentFrame")
for i = 1, 5 do CreateFrame("Button", "TalentFrameTalent" .. i, TF) end
TF.selectedTab = 1
Fire("ADDON_LOADED", "Blizzard_TalentUI")
TF.shown = true
TO:Refresh()
local plan = TO:PanelText().plan
TO_STATES = {}
for _, s in ipairs(plan.steps) do TO_STATES[#TO_STATES + 1] = s.name .. "=" .. s.state end
TO_STATES = table.concat(TO_STATES, ",")
TO_MARK3 = TO:Mark(TalentFrameTalent3) and TO:Mark(TalentFrameTalent3).state
TO_MARK1 = TO:Mark(TalentFrameTalent1) and TO:Mark(TalentFrameTalent1).state
TO_PANEL = FlipForeverTalentPanel and FlipForeverTalentPanel:IsShown()
TO_HOOKED = #(TF.hooks.OnShow or {})
-- a point spent: the next talent moves on
TALENTS[3][2] = 3
Fire("CHARACTER_POINTS_CHANGED")
TO_MARK3B = TO:Mark(TalentFrameTalent3).state
TO_MARK4B = TO:Mark(TalentFrameTalent4).state
-- switched off in Settings: marks and panel go away
FlipForeverDB.settings.talentOverlay = false
TO:Refresh()
TO_OFF_MARK = TO:Mark(TalentFrameTalent4):IsShown()
TO_OFF_PANEL = FlipForeverTalentPanel:IsShown()
FlipForeverDB.settings.talentOverlay = nil
-- window closed: panel hides
TF.shown = false
TO:Refresh()
TO_CLOSED = FlipForeverTalentPanel:IsShown()
TALENTS = SAVED_TALENTS
""")
print("talent overlay:", L("TO_STATES"))
assert L("TO_STATES").startswith("Improved Frostbolt=done,Precision=done,Frostbite=next,Ice Shards=todo,Ice Lance=todo"), L("TO_STATES")
assert L("TO_MARK3") == "next" and L("TO_MARK1") == "done" and L("TO_PANEL") and L("TO_HOOKED") == 1
assert L("TO_MARK3B") == "done" and L("TO_MARK4B") == "next"
assert L("TO_OFF_MARK") is False and L("TO_OFF_PANEL") is False and L("TO_CLOSED") is False
lua.execute("""
PLEVEL = 12
TO_LVL = {}
for _, s in ipairs(FlipForever.TalentOverlay:Plan(FlipForever.Advisor:Build(FlipForever.Advisor:Player()), 12).steps) do
  if s.name == "Ice Lance" then TO_LVL = s.state end
end
TO_LINE = FlipForever.TalentOverlay:StepLine({ order = 5, name = "Ice Lance", state = "level", minLevel = 20 })
PLEVEL = 22
UnitClass = SAVED_CLASS
""")
assert L("TO_LVL") == "level" and "from level 20" in L("TO_LINE")

# --- talent overlay beta 2: tree names, role, how to play, points to spend, /ff talents
lua.execute("""
local TO, AD = FlipForever.TalentOverlay, FlipForever.Advisor
UnitClass = function() return "Mage", "MAGE" end
SAVED_TABINFO = GetTalentTabInfo
GetTalentTabInfo = function(tab) return "Frost" end
UNSPENT = 2
local txt = TO:PanelText()
TO2_LINE = txt.lines[2]
TO2_POINTS = txt.points
TO2_ROLE = txt.role
TO2_ROT = txt.rotation
TO2_BUILD = AD:Build(AD:Player())
TO2_HASROT = TO2_BUILD and TO2_BUILD.rotation ~= nil
TO2_ROLEKEY = TO2_BUILD and TO2_BUILD.role
-- /ff talents: loads the Talents window and toggles it
TOGGLED = 0
LoadAddOn = function(name) LOADED = name end
ToggleTalentFrame = function() TOGGLED = TOGGLED + 1 end
PLEVEL = 22
TO2_OPEN = TO:Open()
TO2_TOGGLED = TOGGLED
PLEVEL = 5
local savedLevel = UnitLevel
UnitLevel = function() return PLEVEL end
printed = {}
TO2_OPENLOW = TO:Open()
UnitLevel = savedLevel
TO2_LOW = TOGGLED
TO2_LOWMSG = printed[#printed] or ""
PLEVEL = 22
SlashCmdList.FLIPFOREVER("talents")
TO2_SLASH = TOGGLED
ToggleTalentFrame, LoadAddOn = nil, nil
GetTalentTabInfo = SAVED_TABINFO
UnitClass = SAVED_CLASS
""")
lua.execute("""
-- WoW: Forever: no ToggleTalentFrame and an own window name; the Talents key binding opens it
local TO = FlipForever.TalentOverlay
UnitClass = function() return "Mage", "MAGE" end
local savedTF = _G.TalentFrame
_G.TalentFrame = nil
FOREVER_FRAME = CreateFrame("Frame", "ForeverTalentsFrame", UIParent)
BOUND = nil
RunBinding = function(b) BOUND = b FOREVER_FRAME.shown = true end
TO3_OPEN = TO:Open()
TO3_BOUND = BOUND
TO3_FOUND = TO.foundName
TO3_PANEL = FlipForeverTalentPanel and FlipForeverTalentPanel:IsShown()
RunBinding = nil
printed = {}
FOREVER_FRAME.shown = false
TO.foundName = nil
_G.ForeverTalentsFrame = nil
TO3_FAIL = TO:Open()
TO3_MSG = printed[#printed] or ""
_G.TalentFrame = savedTF
UnitClass = SAVED_CLASS
""")
print("forever talents:", L("TO3_OPEN"), L("TO3_BOUND"), L("TO3_FOUND"), L("TO3_PANEL"), "|", L("TO3_FAIL"), repr(L("TO3_MSG")))
assert L("TO3_OPEN") is True and L("TO3_BOUND") == "TOGGLETALENTS" and L("TO3_FOUND") == "ForeverTalentsFrame" and L("TO3_PANEL")
assert L("TO3_FAIL") is False and "press your Talents key" in L("TO3_MSG")
print("talent panel line:", repr(L("TO2_LINE")), "| points:", repr(L("TO2_POINTS")), "| role:", L("TO2_ROLE"))
print("talents command:", L("TO2_OPEN"), L("TO2_TOGGLED"), L("TO2_OPENLOW"), L("TO2_LOW"), repr(L("TO2_LOWMSG")), L("TO2_SLASH"))
assert L("TO2_LINE").endswith(" |cff888888Frost|r")
assert "2 to spend" in L("TO2_POINTS")
if L("TO2_ROLEKEY"):
    assert L("TO2_ROLE").startswith("Role: ")
if L("TO2_HASROT"):
    assert "How to play:" in L("TO2_ROT")

# --- talent overlay beta 5: warn about points in a tree the build leaves empty
lua.execute("""
local TO = FlipForever.TalentOverlay
DRIFT1 = TO:DriftLine({ points = "0/26/0" }, { spent = { 3, 10, 0 }, treeNames = { "Arms", "Fury", "Protection" } }) or ""
DRIFT2 = TO:DriftLine({ points = "0/26/0" }, { spent = { 0, 10, 0 } }) or ""
DRIFT3 = TO:DriftLine({}, { spent = { 3, 0, 0 } }) or ""
""")
print("talent drift:", L("DRIFT1"))
assert "3 points in Arms" in L("DRIFT1") and L("DRIFT2") == "" and L("DRIFT3") == ""

# --- talent overlay beta 6: where your points should stand per level band
lua.execute("""
local TO = FlipForever.TalentOverlay
-- order: 5 in tree 2, 5 in tree 2, 3 in tree 1, 5 in tree 2, then 33 more in tree 3 (51 points)
local plan = { spent = { 0, 4, 0 }, steps = {
  { tab = 2, target = 5 }, { tab = 2, target = 5 }, { tab = 1, target = 3 }, { tab = 2, target = 5 },
  { tab = 3, target = 30 }, { tab = 3, target = 3 }, { name = "Missing", state = "missing" } } }
local bands = TO:Bands({ talents = {} }, plan)
BANDS = {}
for _, b in ipairs(bands) do BANDS[#BANDS + 1] = b.level .. "=" .. table.concat(b.split, "/") end
BANDS = table.concat(BANDS, " ")
BAND1, BAND2, BEHIND = TO:BandLines({ talents = {} }, plan, 25)
BAND_KEYONLY = TO:Bands({ keyOnly = true }, plan) == nil
-- a short build: complete by level 30, no later bands
local short = TO:Bands({}, { spent = { 0, 0, 0 }, steps = { { tab = 1, target = 15 } } })
SHORT_N, SHORT_LAST = #short, short[#short].level .. "=" .. table.concat(short[#short].split, "/")
-- the panel: points spent elsewhere show a note, unspent points don't
local oldUCP = UnitCharacterPoints
UnitCharacterPoints = function() return 2 end
_, _, BEHIND_OK = TO:BandLines({}, { spent = { 0, 9, 0 }, steps = { { tab = 2, target = 20 } } }, 20)
UnitCharacterPoints = oldUCP
""")
print("level bands:", L("BANDS"), "|", L("BAND1"), "|", L("BAND2"), "| behind at 25:", L("BEHIND"))
assert L("BANDS") == "20=1/10/0 30=3/15/3 40=3/15/13 50=3/15/23 60=3/15/33"
assert L("BAND1") == "By level 20: 1/10/0  |cffffd20030: 3/15/3|r  40: 3/15/13" and L("BAND2") == "50: 3/15/23  60: 3/15/33"
assert L("BEHIND") == 12   # level 25: 16 points due (3 in tree 1, 13 in tree 2), 4 spent
assert L("BAND_KEYONLY") and L("SHORT_N") == 2 and L("SHORT_LAST") == "30=15/0/0"
assert L("BEHIND_OK") == 2

# --- talent picker by level: the talent for every level of the chosen build
lua.execute("""
local TO = FlipForever.TalentOverlay
local savedInfo, savedTALENTS = GetTalentInfo, TALENTS
TIERS = { 1, 1, 2, 3, 5 }
GetTalentInfo = function(tab, i) local t = TALENTS[i] return t[1], nil, TIERS[i], 1, t[2], t[3] end
TALENTS = { {"Improved Frostbolt", 2, 5}, {"Precision", 0, 3}, {"Frostbite", 0, 3}, {"Ice Shards", 0, 3}, {"Ice Lance", 0, 1} }
-- full order: 5 Improved Frostbolt, then Frostbite (tier 2), Ice Shards (tier 3, needs 10 points)
local build = { talents = { {"Improved Frostbolt", 5}, {"Frostbite", 3}, {"Ice Shards", 3} } }
local plan = TO:Plan(build, 14)
local lv = TO:LevelPlan(build, plan, 14)
local o = {}
for _, e in ipairs(lv) do o[#o + 1] = e.level .. ":" .. e.name .. e.rank .. (e.filler and "f" or "") .. ":" .. e.state end
LV = table.concat(o, ",")
LV_N = #lv
LV_RANGES = table.concat(TO:LevelRanges(lv), "|")
-- the panel's By level view
FlipForeverDB.settings.talentView = "levels"
local savedBuild = FlipForever.Advisor.Build
FlipForever.Advisor.Build = function() return build end
local txt = TO:PanelText()
LV_VIEW, LV_FIRST, LV_LINE1 = txt.view, txt.lines[1], txt.lines[2]
FlipForeverDB.settings.talentLevels = false
LV_OFF = TO:PanelText().view
FlipForeverDB.settings.talentLevels, FlipForeverDB.settings.talentView = nil, nil
FlipForever.Advisor.Build = savedBuild
GetTalentInfo, TALENTS = savedInfo, savedTALENTS
""")
print("talents by level:", L("LV"))
print("talent ranges:", L("LV_RANGES"))
assert L("LV").startswith("10:Improved Frostbolt1:done,11:Improved Frostbolt2:done,12:Improved Frostbolt3:next,13:Improved Frostbolt4:todo,14:Improved Frostbolt5:todo,15:Frostbite1:todo"), L("LV")
# Ice Shards (tier 3) needs 10 points in the tree: after 5 + 3 the 9th and 10th points are fillers (Precision)
assert "18:Precision1f:todo,19:Precision2f:todo,20:Ice Shards1:todo" in L("LV"), L("LV")
assert L("LV_N") == 13 and L("LV_RANGES").startswith("L10-14  Improved Frostbolt 5/5")
assert L("LV_VIEW") == "levels" and "By level" in L("LV_FIRST") and "L10" in L("LV_LINE1") and L("LV_OFF") == "order"

# --- WoW: Forever: the three trees come from the trait system (no classic talent functions)
lua.execute("""
local TO = FlipForever.TalentOverlay
local sv = { GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo, C_Traits, C_ClassTalents, GetSpellInfo }
GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo = nil, nil, nil, nil
-- three trees side by side, 7 rows each; every row has one 5-rank talent, Holy Shield sits in row 7
local NODES, nodeIDs = {}, {}
local function add(id, x, y, name, rank, max)
  NODES[id] = { ID = id, posX = x, posY = y, ranksPurchased = rank, maxRanks = max, entryIDs = { id }, isVisible = true, name = name }
  nodeIDs[#nodeIDs + 1] = id
end
for tree = 1, 3 do
  for row = 1, 7 do
    local id = tree * 100 + row
    local name = (tree == 2 and row == 7) and "Holy Shield" or (tree == 2 and row == 1) and "Redoubt" or ("T" .. tree .. "R" .. row)
    add(id, tree * 4000 + (row % 2) * 600, 1500 + row * 600, name, (tree == 2 and row == 1) and 2 or 0, (name == "Holy Shield") and 1 or 5)
  end
end
NODES[9999] = { ID = 9999, posX = 6000, posY = 900, subTreeID = 5, entryIDs = { 9999 }, name = "Hero" }
nodeIDs[#nodeIDs + 1] = 9999
C_ClassTalents = { GetActiveConfigID = function() return 77 end }
C_Traits = {
  GetConfigInfo = function() return { treeIDs = { 790 } } end,
  GetTreeNodes = function() return nodeIDs end,
  GetNodeInfo = function(_, id) return NODES[id] end,
  GetEntryInfo = function(_, id) return { definitionID = id } end,
  GetDefinitionInfo = function(id) return { spellID = 20000 + id } end,
  GetTreeCurrencyInfo = function() return { { quantity = 3 } } end,
}
GetSpellInfo = function(id) local n = NODES[id - 20000] return n and n.name end
local where, spent = TO:Trees()
local hs, rd = where["Holy Shield"], where["Redoubt"]
TT_HS = hs.tab .. ":" .. hs.tier .. ":" .. hs.max .. ":" .. hs.spellID
TT_RD = rd.tab .. ":" .. rd.tier .. ":" .. rd.rank .. ":" .. spent[2]
TT_HERO = where["Hero"] == nil
local build = { keyOnly = true, talents = { {"Holy Shield", 1}, {"Redoubt", 5} } }
local plan = TO:Plan(build, 11)
local lv = TO:LevelPlan(build, plan, 11)
TT_HSLEVEL = 0
for _, e in ipairs(lv) do if e.name == "Holy Shield" then TT_HSLEVEL = e.level end end
TT_STEP = plan.steps[1].name .. ":" .. plan.steps[1].state
local ranks, unspent = FlipForever.Advisor:Talents()
TT_RANKS = ranks and ranks["Redoubt"].rank .. ":" .. tostring(unspent)
local sp = FlipForever.Advisor:SpendPlan(build, 3, 11)
TT_SPEND = sp and sp[1] and sp[1].name or "none"
GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo, C_Traits, C_ClassTalents, GetSpellInfo = (table.unpack or unpack)(sv)
""")
print("trait trees:", L("TT_HS"), L("TT_RD"), "Holy Shield at", L("TT_HSLEVEL"), L("TT_STEP"), L("TT_RANKS"), L("TT_SPEND"))
assert L("TT_HS") == "2:7:1:20207" and L("TT_RD") == "2:1:2:2" and L("TT_HERO")
# Holy Shield (row 7) needs 30 points in its tree: not before level 40
assert L("TT_HSLEVEL") >= 40, L("TT_HSLEVEL")
assert L("TT_STEP") == "Redoubt:next" and L("TT_RANKS") == "2:3" and L("TT_SPEND") == "Redoubt", (L("TT_STEP"), L("TT_SPEND"))

# --- every Paladin build's level order on WoW: Forever's real trees (read in game 23 Nov 2026):
# each point goes into a tier that is already open (5 points per tier in that tree)
lua.execute("""
local TO = FlipForever.TalentOverlay
local FOREVER_PALADIN = { {1,1,"Spiritual Focus",5}, {1,1,"Divine Strength",5}, {1,2,"Healing Light",3}, {1,2,"Reverence",2}, {1,2,"Improved Seals",5}, {1,2,"Purifying Power",2}, {1,3,"Divine Favor",1}, {1,3,"Illumination",5}, {1,3,"Holy Conduit",2}, {1,4,"Divine Precision",2}, {1,4,"Infusion of Light",2}, {1,4,"Oath of Light",1}, {1,5,"Consecrated Ground",2}, {1,5,"Holy Shock",1}, {1,5,"Boundless Light",2}, {1,6,"Holy Power",5}, {1,7,"Light's Vigil",1}, {2,1,"Divine Intellect",5}, {2,1,"Redoubt",5}, {2,2,"Precision",3}, {2,2,"Guardian's Favor",2}, {2,2,"Sacred Duty",2}, {2,3,"Templar's Bulwark",1}, {2,3,"Improved Hammer of Justice",3}, {2,3,"Shield Specialization",2}, {2,3,"Toughness",5}, {2,4,"Swift Judgement",1}, {2,4,"Improved Righteous Fury",3}, {2,4,"Anticipation",5}, {2,5,"Stoicism",2}, {2,5,"Holy Shield",1}, {2,5,"Reckoning",5}, {2,6,"Iron Creed",3}, {2,7,"Shieldsworn",1}, {3,1,"Deflection",5}, {3,1,"Benediction",5}, {3,2,"Improved Judgement",2}, {3,2,"Conviction",3}, {3,2,"Sanctified Judgement",3}, {3,3,"Vindication",3}, {3,3,"Unyielding Faith",2}, {3,3,"Seal of Command",1}, {3,3,"Pursuit of Justice",2}, {3,4,"Eye for an Eye",2}, {3,4,"Sacred Arbiter",1}, {3,4,"Two-Handed Weapon Specialization",3}, {3,5,"Turn Evil",2}, {3,5,"Repentance",1}, {3,5,"Vengeance",3}, {3,6,"Champion of the Light",5}, {3,7,"Unsealed Wrath",1} }
local savedTrees = TO.Trees
TO.Trees = function()
  local where, spent, idx = {}, { 0, 0, 0 }, {}
  for _, t in ipairs(FOREVER_PALADIN) do
    idx[t[1]] = (idx[t[1]] or 0) + 1
    where[t[3]] = { tab = t[1], tier = t[2], index = idx[t[1]], rank = 0, max = t[4] }
  end
  return where, spent, {}
end
local where = TO:Trees()
local bad, missing, orders = {}, {}, {}
for _, b in ipairs(FlipForever.Guide.CLASSES.PALADIN.builds) do
  for _, t in ipairs(b.talents or {}) do if not where[t[1]] then missing[#missing + 1] = b.id .. ":" .. t[1] end end
  local lv = TO:LevelPlan(b, TO:Plan(b, 60), 60) or {}
  local inTree, o = { 0, 0, 0 }, {}
  for _, e in ipairs(lv) do
    local w = where[e.name]
    if not w or inTree[w.tab] < (w.tier - 1) * 5 then bad[#bad + 1] = b.id .. ":" .. e.level .. ":" .. e.name end
    if w then inTree[w.tab] = inTree[w.tab] + 1 end
    o[#o + 1] = e.level .. " " .. e.name .. (e.filler and "*" or "")
  end
  orders[#orders + 1] = b.id .. ": " .. table.concat(o, ", ")
end
-- the guide's order stays: Method Retribution takes one filler point at 34, then Champion of the Light
local ret
for _, b in ipairs(FlipForever.Guide.CLASSES.PALADIN.builds) do if b.id == "ret" then ret = b end end
local lv = TO:LevelPlan(ret, TO:Plan(ret, 60), 60) or {}
local at = {}
for _, e in ipairs(lv) do at[e.level] = e.name .. (e.filler and "*" or "") end
PAL_RET = (at[33] or "") .. "|" .. (at[34] or "") .. "|" .. (at[35] or "") .. "|" .. (at[40] or "") .. "|" .. (at[41] or "")
TO.Trees = savedTrees
PAL_BAD, PAL_MISSING, PAL_ORDERS = table.concat(bad, ", "), table.concat(missing, ", "), table.concat(orders, "\\n")
""")
print("Forever Paladin level orders:\n" + L("PAL_ORDERS"))
print("not in Forever's trees:", L("PAL_MISSING"))
assert L("PAL_BAD") == "", L("PAL_BAD")
assert L("PAL_MISSING") == "", L("PAL_MISSING")
assert L("PAL_RET") == "Unyielding Faith|Deflection*|Champion of the Light|Unsealed Wrath|Divine Strength", L("PAL_RET")

# --- GUI cleanup: one window size for every FlipForever window (Settings, Window size)
lua.execute("""
local FF = FlipForever
FlipForeverDB.settings.windowScale = nil
WS_DEFAULT = FF:WindowScale()
FF.Hub:Show("settings")
local seen = {}
for i = 1, 4 do FF.Hub:NextScale() seen[#seen + 1] = FF:WindowScale() end
WS_CYCLE = table.concat(seen, ",")
WS_N = #FF.windows
FlipForeverDB.settings.windowScale = nil
""")
print("window size:", L("WS_DEFAULT"), L("WS_CYCLE"), L("WS_N"))
# --- Gathering: Ore Farmer switched off for this character (but on for another) doesn't turn Gathering off
lua.execute("""
local ns = FlipForever.gatherNS
local sv = { C_AddOns, GetAddOnInfo, GetAddOnEnableState }
C_AddOns = { GetAddOnEnableState = function() return 1 end,
  GetAddOnInfo = function(n) return n, n, "", false, "DISABLED" end }
GO_OFF = ns.OreFarmerOn()
C_AddOns.GetAddOnInfo = function(n) return n, n, "", true, nil end
GO_ON = ns.OreFarmerOn()
C_AddOns.GetAddOnInfo = function(n) return nil, nil, nil, false, "MISSING" end
GO_MISSING = ns.OreFarmerOn()
C_AddOns, GetAddOnInfo, GetAddOnEnableState = sv[1], sv[2], sv[3]
local saved = ns.skipGather
ns.skipGather = true
GO_MSG = FlipForever:GatherOffReason()
ns.skipGather = saved
GO_READY = tostring(FlipForever:GatherOffReason())
""")
print("gathering guard:", L("GO_OFF"), L("GO_ON"), L("GO_MISSING"), L("GO_READY"))
assert L("GO_OFF") is False and L("GO_ON") is True and L("GO_MISSING") is False and "Ore Farmer" in L("GO_MSG")
assert L("WS_DEFAULT") == 0.9 and L("WS_CYCLE") == "1.0,1.1,0.8,0.9" and L("WS_N") >= 1, L("WS_CYCLE")
# --- talent overlay beta 3: key-talent builds ordered by tier, next point reachable; click a line to open its tree
lua.execute("""
local TO = FlipForever.TalentOverlay
local savedInfo = GetTalentInfo
TIERS = { 1, 1, 2, 3, 5 }   -- Improved Frostbolt, Precision, Frostbite, Ice Shards, Ice Lance
GetTalentInfo = function(tab, i) local t = TALENTS[i] return t[1], nil, TIERS[i], 1, t[2], t[3] end
TALENTS = { {"Improved Frostbolt", 5, 5}, {"Precision", 0, 3}, {"Frostbite", 0, 3}, {"Ice Shards", 0, 3}, {"Ice Lance", 0, 1} }
local key = { keyOnly = true, talents = { {"Ice Lance"}, {"Ice Shards"}, {"Precision"}, {"Frostbite"} } }
local plan = TO:Plan(key, 60)
local o = {}
for _, s in ipairs(plan.steps) do o[#o + 1] = s.name .. "=" .. s.state end
TO3_ORDER = table.concat(o, ",")
-- only key talents above tier 1 and 5 points spent: Frostbite (tier 2) is next, the rest wait
key = { keyOnly = true, talents = { {"Ice Lance"}, {"Ice Shards"}, {"Frostbite"} } }
plan = TO:Plan(key, 60)
o = {}
for _, s in ipairs(plan.steps) do o[#o + 1] = s.name .. "=" .. s.state end
TO3_ORDER2 = table.concat(o, ",")
-- no point spent yet: the first key talent is next, with the points its tier needs
TALENTS[1][2] = 0
key = { keyOnly = true, talents = { {"Ice Shards"}, {"Ice Lance"} } }
plan = TO:Plan(key, 60)
TO3_NEED = plan.steps[1].name .. ":" .. plan.steps[1].state .. ":" .. tostring(plan.steps[1].needPoints)
TALENTS[1][2] = 5
GetTalentInfo = savedInfo
-- clicking a line opens that tree's tab
TF.shown = true
TF.selectedTab = 1
CLICKED = nil
TalentFrameTab2 = CreateFrame("Button")
TalentFrameTab2.Click = function() CLICKED = 2 TF.selectedTab = 2 end
TO3_SAME = TO:ShowTree(1)
TO3_CLICK = TO:ShowTree(2) and CLICKED
TF.selectedTab = 1
TF.shown = false
""")
print("key-talent order:", L("TO3_ORDER"), "|", L("TO3_ORDER2"), "| need:", L("TO3_NEED"))
assert L("TO3_ORDER") == "Precision=next,Frostbite=todo,Ice Shards=todo,Ice Lance=todo"
assert L("TO3_ORDER2") == "Frostbite=next,Ice Shards=todo,Ice Lance=todo"
assert L("TO3_NEED") == "Ice Shards:next:10"
assert L("TO3_SAME") is True and L("TO3_CLICK") == 2

# --- talent overlay beta 4: tooltips on panel lines (game description + build pick) and on marked talents
lua.execute("""
local TO = FlipForever.TalentOverlay
local savedTip = GameTooltip
TIP4 = {}
GameTooltip = {
  SetOwner = function(self, o) self.owner = o TIP4 = {} end,
  SetTalent = function(self, tab, i) TIP4[#TIP4 + 1] = "talent " .. tab .. ":" .. i end,
  AddLine = function(self, t) TIP4[#TIP4 + 1] = t end,
  Show = function() end, Hide = function() end,
  IsOwned = function(self, o) return self.owner == o end,
}
UnitClass = function() return "Mage", "MAGE" end
TF.shown = true
TF.selectedTab = 1
TO:Refresh()
local row = FlipForeverTalentPanel.rows[2]
TO4_ROW = TO:RowTooltip(row) and table.concat(TIP4, "|")
-- a marked talent button adds the build's line to the game's tooltip
local b = TalentFrameTalent3
GameTooltip.owner = b
TIP4 = {}
for _, fn in ipairs(b.hooks.OnEnter or {}) do fn(b) end
TO4_BTN = table.concat(TIP4, "|")
TO4_HOOKS = #(b.hooks.OnEnter or {})
TO:Refresh()
TO4_HOOKS2 = #(b.hooks.OnEnter or {})
TF.shown = false
GameTooltip = savedTip
UnitClass = SAVED_CLASS
""")
print("row tooltip:", L("TO4_ROW"), "| button tooltip:", L("TO4_BTN"))
assert L("TO4_ROW").startswith("talent 1:1|") and "FlipForever build: pick 1 - 5/5 - done" in L("TO4_ROW") and "Click to open this tree." in L("TO4_ROW")
assert L("TO4_BTN").startswith("FlipForever build: pick 3") and L("TO4_HOOKS") == 1 and L("TO4_HOOKS2") == 1

assert L("TO2_TOGGLED") == 1 and L("TO2_LOW") == 1 and "level 10" in L("TO2_LOWMSG") and L("TO2_SLASH") == 2
# --- merchant: sell grey items and repair (button always there, automatic only when switched on)
lua.execute("""
local FF = FlipForever
local M = FF.Merchant
local oldCont, oldVendor, oldMoney = C_Container, FF.VendorPrice, GetMoney
MerchantFrame = CreateFrame("Frame", "MerchantFrame")
MerchantFrame.shown = true
local BAGS = { [0] = {
  [1] = { itemID = 1, stackCount = 3, quality = 0 },                    -- grey, 5c each
  [2] = { itemID = 2, stackCount = 1, quality = 1 },                    -- white: kept
  [3] = { itemID = 3, stackCount = 1, quality = 0, hasNoValue = true }, -- grey without value: kept
  [4] = { itemID = 4, stackCount = 1, quality = 0, isLocked = true },   -- locked: kept
} }
SOLD = {}
C_Container = {
  GetContainerNumSlots = function(bag) return bag == 0 and 4 or 0 end,
  GetContainerItemInfo = function(bag, slot) return BAGS[bag] and BAGS[bag][slot] end,
  UseContainerItem = function(bag, slot) SOLD[#SOLD + 1] = BAGS[bag][slot].itemID end,
}
FF.VendorPrice = function(self, id) return 5 end
REPAIRED = 0
CanMerchantRepair = function() return true end
GetRepairAllCost = function() return 250, true end
RepairAllItems = function(guild) REPAIRED = REPAIRED + 1 end
GetMoney = function() return 10000 end
FlipForeverDB.settings.autoJunk, FlipForeverDB.settings.autoRepair = nil, nil
-- off at first: a visit sells and repairs nothing, the strip shows up
Fire("MERCHANT_SHOW")
M_OFF = #SOLD .. ":" .. REPAIRED
M_STRIP = FlipForeverMerchantStrip and FlipForeverMerchantStrip:IsShown()
-- the button sells only the grey item with a value
printed = {}
local n, gold = M:SellJunk()
M_SELL = n .. ":" .. gold .. ":" .. table.concat(SOLD, ",")
M_MSG = printed[#printed] or ""
-- switched on: both happen on the next visit
SOLD = {}
FlipForeverDB.settings.autoJunk, FlipForeverDB.settings.autoRepair = true, true
Fire("MERCHANT_SHOW")
M_ON = #SOLD .. ":" .. REPAIRED
-- not enough gold: no repair
GetMoney = function() return 100 end
M_POOR = M:Repair(true)
-- merchant window closed: nothing sold
MerchantFrame.shown = false
SOLD = {}
M:SellJunk(true)
M_CLOSED = #SOLD
FlipForeverDB.settings.autoJunk, FlipForeverDB.settings.autoRepair = nil, nil
C_Container, FF.VendorPrice, GetMoney = oldCont, oldVendor, oldMoney
CanMerchantRepair, GetRepairAllCost, RepairAllItems = nil, nil, nil
""")
print("merchant:", L("M_OFF"), L("M_SELL"), repr(L("M_MSG")), L("M_ON"), L("M_POOR"), L("M_CLOSED"))
assert L("M_OFF") == "0:0" and L("M_STRIP")
assert L("M_SELL") == "1:15:1" and "15" in L("M_MSG")
assert L("M_ON") == "1:1" and L("M_POOR") == 0 and L("M_CLOSED") == 0

# --- Settings: a switch for every feature; switching one off turns the feature off
lua.execute("""
local FF = FlipForever
local s = FlipForeverDB.settings
FF.Hub:Show("settings")
local f = FlipForeverHub
SW = {}
for _, c in ipairs(f.features or {}) do SW[#SW + 1] = c.key .. "=" .. tostring(c:GetChecked()) end
SW = table.concat(SW, ",")
-- click every switch off
for _, c in ipairs(f.features) do c:SetChecked(false) c:OnClick() end
-- merchant strip gone
MerchantFrame = MerchantFrame or CreateFrame("Frame", "MerchantFrame")
MerchantFrame.shown = true
FF.Merchant:RefreshStrip()
SW_STRIP = FlipForeverMerchantStrip and FlipForeverMerchantStrip:IsShown()
-- mailbox button not shown
Fire("MAIL_SHOW")
SW_MAIL = FlipForeverMailButton and FlipForeverMailButton:IsShown() or false
-- no gear line in tooltips
local oldUp = FF.Tooltip and FF.Tooltip.Upgrade
UPCALLS = 0
if FF.Tooltip then FF.Tooltip.Upgrade = function() UPCALLS = UPCALLS + 1 return { "x", "y" } end end
if FF.Tooltip and FF.Tooltip.Lines then pcall(FF.Tooltip.Lines, FF.Tooltip, 2589) end
if FF.Tooltip then FF.Tooltip.Upgrade = oldUp end
SW_OFF = tostring(s.merchantStrip) .. "," .. tostring(s.autoJunk) .. "," .. tostring(s.autoRepair) .. "," .. tostring(s.undercutCheck) .. "," .. tostring(s.mailButton) .. "," .. tostring(s.gearTooltip)
for _, c in ipairs(f.features) do s[c.key] = nil end
FF.Hub:Toggle()
""")
print("feature switches:", L("SW"), "| off:", L("SW_OFF"), "| strip:", L("SW_STRIP"), "| mail button:", L("SW_MAIL"), "| tooltip upgrade calls:", L("UPCALLS"))
assert L("SW") == "merchantStrip=true,autoJunk=false,autoRepair=false,undercutCheck=true,undercutFix=true,goldReserve=true,bagSpace=true,fastFlips=true,expirySaver=true,relistHelper=true,disenchant=true,vendorResale=true,watchList=true,watchSell=true,floodWarning=true,sellNow=true,fallingPrice=true,depositTooltip=true,itemNotes=true,lastSale=true,ahSummary=true,loginRecap=true,goldGoals=true,restock=true,matsList=true,profitAlert=true,craftButton=true,profCooldowns=true,altCounts=true,findItem=true,chatDialect=true,dialectChatButton=true,dialectAutocorrect=true,dialectVoices=true,dialectEmote=true,craftCostTooltip=true,bestPostTime=true,headStart=true,mailButton=true,mailOpenAll=true,sendToAlt=true,nodeTimers=true,riskySpots=true,quietChat=true,enemyAlert=true,fishingLog=true,mobValue=true,bagValue=true,trainerReminder=true,levelInfo=true,talentOverlay=true,talentLevels=true,questHelper=true,advisorPins=true,questLogPin=true,levelRoute=true,dungeonAdvisor=true,advisorQuestSpots=true,combatBuffs=true,groupBuffs=true,resurrectHelper=true,threatWarning=true,healHelper=true,healDispel=true,healWarnings=true,healTips=true,combatLearn=true,combatTips=true,combatGuide=true,combatTutorial=true,controller=true,combatShare=true,gearTooltip=true,gearStats=true,lootRollValues=true,questRewardPicker=true,durabilityAlert=true,reagentAlert=true,foodHelper=true,restedXP=true,weaponSkill=true,mailExpiry=true,consumables=true,reputationTracker=true,petCare=true,flightFinder=true,leftoverQuestItems=true,hearthTracker=true,rareAlert=true,firstAidHelper=true,dungeonLoot=true,questLogCleanup=true,spellRankCheck=true,classQuestTracker=true,gatherGuide=true,mountGoal=true,groupQuestHelper=true,keyTracker=true,dungeonSetTracker=true,bagUpgrade=true,cookingGuide=true,profCapReminder=true,lockoutTracker=true,honorTracker=true,repTurnIn=true,darkmoonHelper=true,worldBuffs=true,recipeFinder=true,preRaidList=true,dungeonRuns=true,xpPerHour=true,trainingPlanner=true,entranceFinder=true,enchantPlanner=true,bgMarks=true,elixirTimer=true,skillUpPlanner=true,talentResetCost=true,moneyBreakdown=true"
assert L("SW_OFF") == "false,false,false,false,false,false"
assert not L("SW_STRIP") and not L("SW_MAIL") and L("UPCALLS") == 0

# --- trainer reminder: the class trainer's list is kept; the Advisor shows what you can learn now
lua.execute("""
local FF = FlipForever
local AD = FF.Advisor
SERVICES = {
  { "Frostbolt", "Rank 3", "available", 14, 1000 },
  { "Arcane Intellect", "Rank 2", "unavailable", 28, 5000 },
  { "Fireball", "Rank 2", "used", 12, 600 },
  { "Blink", "", "unavailable", 20, 2000 },
}
GetNumTrainerServices = function() return #SERVICES end
GetTrainerServiceInfo = function(i) local s = SERVICES[i] return s[1], s[2], s[3] end
GetTrainerServiceLevelReq = function(i) return SERVICES[i][4] end
GetTrainerServiceCost = function(i) return SERVICES[i][5] end
IsTradeskillTrainer = function() return false end
Fire("TRAINER_SHOW")
TR_SAVED = #(AD:CharStore().trainer.services)
local due, cost = FF.Trainer:Due(22)
TR_DUE = #due .. ":" .. cost .. ":" .. due[1].name .. ":" .. due[2].name
TR_WHY = FF.Trainer:Why(due)
-- the Advisor step at level 22
local oldLevel = UnitLevel
UnitLevel = function() return 22 end
local recs = AD:Compute()
TR_STEP = ""
for _, r in ipairs(recs) do if r.kind == "trainer" then TR_STEP = r.text end end
-- switched off: no step
FlipForeverDB.settings.trainerReminder = false
TR_OFF = ""
for _, r in ipairs((AD:Compute())) do if r.kind == "trainer" then TR_OFF = r.text end end
FlipForeverDB.settings.trainerReminder = nil
UnitLevel = oldLevel
-- profession trainers are ignored
IsTradeskillTrainer = function() return true end
TR_PROF = FF.Trainer:Read() == nil
AD:CharStore().trainer = nil
GetNumTrainerServices, GetTrainerServiceInfo, GetTrainerServiceLevelReq, GetTrainerServiceCost, IsTradeskillTrainer = nil, nil, nil, nil, nil
""")
print("trainer:", L("TR_SAVED"), L("TR_DUE"), "|", L("TR_STEP"), "|", L("TR_WHY"))
assert L("TR_SAVED") == 3 and L("TR_DUE") == "2:3000:Frostbolt:Blink"
assert "New at your class trainer: 2 spells" in L("TR_STEP") and L("TR_OFF") == "" and L("TR_PROF")
assert "Frostbolt (Rank 3), Blink" in L("TR_WHY")

# --- leveling: XP per hour this session, time to the next level, rested XP
lua.execute("""
local LV = FlipForever.Leveling
local oldLevel, oldNow = UnitLevel, NOW
local XP, XPMAX, LVL = 1000, 10000, 20
UnitXP = function() return XP end
UnitXPMax = function() return XPMAX end
UnitLevel = function() return LVL end
GetXPExhaustion = function() return 4500 end
NOW = 1000
LV:Start()
LV_EARLY = LV:Line()
-- 30 minutes later: 3,000 XP earned, then a level-up with 500 XP into the next level
NOW = 1000 + 1800
XP = 4000
Fire("PLAYER_XP_UPDATE")
LV_RATE = math.floor(LV:PerHour())
LV_LINE = LV:Line()
XP, XPMAX, LVL = 500, 11000, 21
LV:Update()
LV_GAINED = LV.gained
-- at the level cap or switched off: no line
LVL = 60
LV_CAP = LV:Line()
LVL = 21
FlipForeverDB.settings.levelInfo = false
LV_OFF = LV:Line()
FlipForeverDB.settings.levelInfo = nil
UnitLevel, NOW = oldLevel, oldNow
UnitXP, UnitXPMax, GetXPExhaustion = nil, nil, nil
""")
print("leveling:", repr(L("LV_EARLY")), "|", L("LV_LINE"), "| gained:", L("LV_GAINED"))
assert "first kills" in L("LV_EARLY") and "rested 4,500 XP" in L("LV_EARLY")
assert L("LV_RATE") == 6000 and "6,000 XP/hour" in L("LV_LINE") and "level 21 in 1 h 0 min" in L("LV_LINE")
assert L("LV_GAINED") == 9500 and L("LV_CAP") == "" and L("LV_OFF") == ""

# --- combat helper: threat warning (non-tanks near the aggro limit or tanked, tanks losing aggro)
lua.execute("""
local C = FlipForever.Combat
local s = FlipForeverDB.settings
local oldExists, oldAttack = UnitExists, UnitCanAttack
UnitExists = function(u) return u == "target" or u == "targettarget" end
UnitCanAttack = function() return true end
THREAT = { false, 1, 92 }
UnitDetailedThreatSituation = function() return THREAT[1], THREAT[2], THREAT[3] end
s.combatTank = false
TH_HIGH = C:ThreatWarning() or ""
THREAT = { false, 0, 40 }
TH_LOW = C:ThreatWarning() or ""
THREAT = { true, 3, 100 }
TH_TANKED = C:ThreatWarning() or ""
s.combatTank = true
THREAT = { false, 1, 80 }
TH_TANK_LOST = C:ThreatWarning() or ""
THREAT = { true, 3, 100 }
TH_TANK_OK = C:ThreatWarning() or ""
s.threatWarning = false
TH_OFF = C:ThreatWarning() or ""
s.threatWarning, s.combatTank = nil, nil
UnitExists, UnitCanAttack, UnitDetailedThreatSituation = oldExists, oldAttack, nil
""")
print("threat:", L("TH_HIGH"), "|", L("TH_TANKED"), "|", L("TH_TANK_LOST"))
assert "Threat 92%" in L("TH_HIGH") and L("TH_LOW") == "" and "attacking you" in L("TH_TANKED")
assert "lost aggro" in L("TH_TANK_LOST") and L("TH_TANK_OK") == "" and L("TH_OFF") == ""

# --- mailbox: open all mail (gold and items, one at a time; cash on delivery skipped; stops on full bags)
lua.execute("""
local MB = FlipForever.Mailbox
local oldHeader, oldMoney, oldCont = GetInboxHeaderInfo, TakeInboxMoney, C_Container
MAILS = {
  { money = 500, items = {} },                         -- gold only
  { money = 0, items = { "Linen Cloth", "Copper Ore" } }, -- two items
  { money = 0, cod = 900, items = { "Sword" } },       -- cash on delivery: skipped
  { money = 200, items = { "Silk" } },                 -- gold and an item
}
INBOX = MAILS
GetInboxHeaderInfo = function(i) local m = MAILS[i] local n = 0 for _ in pairs(m.items) do n = n + 1 end return nil, nil, "x", "y", m.money, m.cod or 0, 30, n end
GetInboxItem = function(i, a) return MAILS[i].items[a] end
local function landed(i) local m = MAILS[i] if m.money == 0 and #m.items == 0 then table.remove(MAILS, i) end end
TakeInboxMoney = function(i) local m = MAILS[i] C_Timer.After(0.1, function() m.money = 0 for k, x in ipairs(MAILS) do if x == m then landed(k) break end end end) end
TakeInboxItem = function(i, a) local m = MAILS[i] C_Timer.After(0.1, function() table.remove(m.items, a) for k, x in ipairs(MAILS) do if x == m then landed(k) break end end end) end
FREE = 10
C_Container = { GetContainerNumFreeSlots = function(bag) return bag == 0 and FREE or 0 end }
MailFrame = MailFrame or CreateFrame("Frame", "MailFrame")
Fire("MAIL_SHOW")
local mails, gold, items = MB:Open()
MB_OPEN = mails .. ":" .. gold .. ":" .. items
printed = {}
MB:OpenAll()
RunTimers(30)
MB_LEFT = #MAILS
MB_MSG = printed[#printed] or ""
-- bags full: stops with a message, gold still taken
MAILS = { { money = 0, items = { "Ore" } } }
FREE = 0
printed = {}
MB:OpenAll()
RunTimers(30)
MB_FULL = (printed[#printed] or "") .. " | left " .. #MAILS
-- switched off: the button hides
FlipForeverDB.settings.mailOpenAll = false
MB:Refresh()
MB_OFF = FlipForeverOpenAllButton:IsShown()
FlipForeverDB.settings.mailOpenAll = nil
INBOX = {}
GetInboxHeaderInfo, TakeInboxMoney, C_Container = oldHeader, oldMoney, oldCont
GetInboxItem, TakeInboxItem = nil, nil
""")
print("mailbox:", L("MB_OPEN"), "| left:", L("MB_LEFT"), "|", L("MB_MSG"), "|", L("MB_FULL"))
lua.execute("""
-- send to alt: trade goods and flip stock, not soulbound; 12 per mail; right-click cycles characters
local FF, MB = FlipForever, FlipForever.Mailbox
local oldCont, oldInst, oldPlan, oldProg = C_Container, C_Item.GetItemInfoInstant, FF.Plan, FF.Progress
local chars = FF:DB().chars
local saved = {} for k, v in pairs(chars) do saved[k] = v chars[k] = nil end
chars[UnitName("player")] = {} chars["Zed"] = {} chars["Bank"] = {}
local BAG = {}
for s = 1, 14 do BAG[s] = { itemID = 700 + s } end         -- 14 stacks of trade goods
BAG[15] = { itemID = 900 }                                  -- flip stock (on the sell list)
BAG[16] = { itemID = 901 }                                  -- other item: stays
BAG[17] = { itemID = 701, isBound = true }                  -- soulbound: stays
local picked, attached, sentTo = 0, 0, nil
C_Container = { GetContainerNumSlots = function(b) return b == 0 and 17 or 0 end,
  GetContainerItemInfo = function(b, s) return b == 0 and BAG[s] or nil end,
  PickupContainerItem = function() picked = picked + 1 end }
C_Item.GetItemInfoInstant = function(id) return id, "", "", "", 0, (id < 800) and 7 or 2, 0 end
FF.Plan = function() return { sell = { { id = 900 } } } end
FF.Progress = function() return { bought = {} } end
ClickSendMailItemButton = function() attached = attached + 1 end
SendMail = function(to) sentTo = to end
local a1 = MB:Alt()
local n = #MB:AltItems()
local a2 = MB:NextAlt()
local a3 = MB:NextAlt()
local ok = MB:SendToAlt()
local again = MB:SendToAlt()        -- busy until the server confirms
printed = {}
Fire("MAIL_SEND_SUCCESS")
FlipForeverDB.settings.sendToAlt = false
local off = MB:AltEnabled()
FlipForeverDB.settings.sendToAlt = nil
SEND_ALT = table.concat({ a1, n, a2, a3, tostring(ok), tostring(again), attached, picked, tostring(sentTo), printed[#printed] or "", tostring(off) }, "|")
for k in pairs(chars) do chars[k] = nil end for k, v in pairs(saved) do chars[k] = v end
FF:DB().sendAlt = nil
C_Container, C_Item.GetItemInfoInstant, FF.Plan, FF.Progress = oldCont, oldInst, oldPlan, oldProg
ClickSendMailItemButton, SendMail = nil, nil
""")
print("send to alt:", L("SEND_ALT"))
lua.execute("""
-- vendor resale: limited items remembered with the spot; only clear profits; /ff vendors pins the best spot
local FF, V, QH = FlipForever, FlipForever.VendorResale, FlipForever.QuestHelper
local oName, oPrice, oMap = UnitName, FF.PriceOf, C_Map
local SHOP = {
  { 101, 1000, 1, 2 },    -- recipe, 10s, 2 in stock; sells for 50s
  { 102, 1000, 1, -1 },   -- unlimited: not remembered
  { 103, 1000, 1, 1 },    -- sells for 11s: not enough margin
  { 104, 600, 5, 3 },     -- 5 for 6s (1.2s each), sells for 1.6s each: too little profit (< 50c)
}
UnitName = function(u) if u == "npc" then return "Recipe Seller" end return oName(u) end
GetMerchantNumItems = function() return #SHOP end
GetMerchantItemInfo = function(i) local s = SHOP[i] return "x", nil, s[2], s[3], s[4] end
GetMerchantItemLink = function(i) return "|Hitem:" .. SHOP[i][1] .. ":0|h" end
local AH = { [101] = 5000, [102] = 9000, [103] = 1100, [104] = 160 }
FF.PriceOf = function(_, id) return AH[id] end
C_Map = { GetBestMapForUnit = function() return 1429 end,
  GetPlayerMapPosition = function() return { GetXY = function() return 0.4, 0.6 end } end }
local spots = FF:DB().vendorSpots
FF:DB().vendorSpots = {}
printed = {}
Fire("MERCHANT_SHOW")
local s = FF:DB().vendorSpots["Recipe Seller"]
local kept = 0 for _ in pairs(s.items) do kept = kept + 1 end
local atShop = printed[1] or ""
local pins = QH:PinStore() local oldPins = {} for i, p in ipairs(pins) do oldPins[i] = p end for k in pairs(pins) do pins[k] = nil end
V:Command()
local pinned = QH:IsPinned(1429, 0.4, 0.6, "Recipe Seller")
V:Command()                     -- second call keeps the pin
local still = QH:IsPinned(1429, 0.4, 0.6, "Recipe Seller")
FlipForeverDB.settings.vendorResale = false
printed = {}
Fire("MERCHANT_SHOW")
local off = #printed
FlipForeverDB.settings.vendorResale = nil
VENDOR = table.concat({ kept, s.items[101].price, tostring(s.x), atShop, #V:Best(), V:Best()[1].total, tostring(pinned), tostring(still), off }, "|")
for k in pairs(pins) do pins[k] = nil end for i, p in ipairs(oldPins) do pins[i] = p end
FF:DB().vendorSpots = spots
UnitName, FF.PriceOf, C_Map = oName, oPrice, oMap
GetMerchantNumItems, GetMerchantItemInfo, GetMerchantItemLink = nil, nil, nil
""")
print("vendor resale:", L("VENDOR"))
lua.execute("""
-- auction session summary: log entries since the auction house opened, this character only; gold change
local FF, S = FlipForever, FlipForever.Session
local oMoney = GetMoney
local gold = 500000
GetMoney = function() return gold end
Fire("AUCTION_HOUSE_SHOW")
FF:Log({ e = "buy", id = 1, q = 10, p = 300 })
FF:Log({ e = "buy", id = 2, q = 2, p = 1000 })
FF:Log({ e = "post", id = 1, q = 10, p = 500 })
FF:Log({ e = "sold", name = "x" })
FF:Log({ e = "buy", id = 3, q = 5, p = 100, char = "Other" })
FF:DB().log[#FF:DB().log].char = "Other"
gold = 495000
printed = {}
Fire("AUCTION_HOUSE_CLOSED")
local s1 = printed[#printed] or ""
Fire("AUCTION_HOUSE_SHOW")
printed = {}
Fire("AUCTION_HOUSE_CLOSED")
local quiet = #printed
FlipForeverDB.settings.ahSummary = false
Fire("AUCTION_HOUSE_SHOW")
FF:Log({ e = "sold", name = "y" })
printed = {}
Fire("AUCTION_HOUSE_CLOSED")
local off = #printed
FlipForeverDB.settings.ahSummary = nil
GetMoney = oMoney
AHSUM = s1 .. "|" .. quiet .. "|" .. off
""")
print("ah summary:", L("AHSUM"))
lua.execute("""
-- gold goals: /ff goal sets them; progress from today's and this week's trades; switch hides it
local FF = FlipForever
local log = FF:DB().log
local saved = {} for i, e in ipairs(log) do saved[i] = e end for k in pairs(log) do log[k] = nil end
local s = FlipForeverDB.settings
SlashCmdList.FLIPFOREVER("goal day 50")
SlashCmdList.FLIPFOREVER("goal week 200")
local none = FF:GoalSuffix("day")
FF:Log({ e = "invoice", gross = 300000, cut = 15000 })
FF:Log({ e = "buy", q = 10, p = 3500 })
local day, week = FF:GoalSuffix("day"), FF:GoalSuffix("week")
FF:Log({ e = "invoice", gross = 300000, cut = 0 })
local reached = FF:GoalSuffix("day")
s.goldGoals = false
local off = FF:GoalSuffix("day")
s.goldGoals = nil
SlashCmdList.FLIPFOREVER("goal off")
GOALS = table.concat({ none, day, week, reached, off, tostring(s.goalDay) }, "|")
for k in pairs(log) do log[k] = nil end for i, e in ipairs(saved) do log[i] = e end
""")
print("gold goals:", L("GOALS"))
lua.execute("""
-- restock: crafted + posted lately + not up + not in bags -> one reminder per day
local FF, R, P = FlipForever, FlipForever.Restock, FlipForever.Professions
local oStore, oCount = P.Store, C_Item.GetItemCount
P.Store = function() return { Tailoring = { recipes = {
  { learned = true, out = 501 }, { learned = true, out = 502 }, { learned = true, out = 503 }, { learned = false, out = 504 } } } } end
local BAGS2 = { [503] = 2 }
C_Item.GetItemCount = function(id) return BAGS2[id] or 0 end
local log = FF:DB().log
local saved = {} for i, e in ipairs(log) do saved[i] = e end for k in pairs(log) do log[k] = nil end
FF:Log({ e = "post", id = 501, q = 4 })   -- gone: reminder
FF:Log({ e = "sold", id = 501 })
FF:Log({ e = "sold", id = 501 })
FF:Log({ e = "post", id = 502, q = 1 })   -- still up
FF:Log({ e = "post", id = 503, q = 1 })   -- still in bags
FF:Log({ e = "post", id = 504, q = 1 })   -- recipe not learned
FF:Log({ e = "post", id = 600, q = 1 })   -- not crafted (a flip)
FF:DB().restockSeen = nil
printed = {}
local n1 = R:Remind({ { id = 502 } })
local msg = printed[1] or ""
local n2 = R:Remind({ { id = 502 } })     -- same day: quiet
FF:DB().restockSeen = nil
FlipForeverDB.settings.restock = false
local n3 = R:Remind({})
FlipForeverDB.settings.restock = nil
RESTOCK = n1 .. "|" .. n2 .. "|" .. n3 .. "|" .. msg
for k in pairs(log) do log[k] = nil end for i, e in ipairs(saved) do log[i] = e end
FF:DB().restockSeen = nil
P.Store, C_Item.GetItemCount = oStore, oCount
""")
print("restock:", L("RESTOCK"))
lua.execute("""
-- enemy player alert: enemy players who can attack you, once per player and minute, quiet inside
local FF, A = FlipForever, FlipForever.EnemyAlert
local G = _G
local keep = {}
for _, k in ipairs({ "UnitExists", "UnitIsPlayer", "UnitIsDeadOrGhost", "UnitCanAttack", "UnitIsEnemy",
  "UnitName", "UnitLevel", "UnitClass", "UnitIsUnit", "IsInInstance", "GetTime", "PlaySound" }) do keep[k] = G[k] end
local U = { nameplate1 = { name = "Gruk", lvl = 24, class = "Warrior", enemy = true, attack = true },
  nameplate2 = { name = "Ally", lvl = 20, class = "Mage", enemy = false, attack = false },
  nameplate3 = { name = "Calm", lvl = -1, class = "Rogue", enemy = true, attack = false } }
local clock, inside, sounds = 100, false, 0
G.UnitExists = function(u) return U[u] ~= nil end
G.UnitIsPlayer = function(u) return U[u] ~= nil end
G.UnitIsDeadOrGhost = function() return false end
G.UnitCanAttack = function(u) return U[u] and U[u].attack end
G.UnitIsEnemy = function(_, u) return U[u] and U[u].enemy end
G.UnitName = function(u) return U[u] and U[u].name end
G.UnitLevel = function(u) return U[u] and U[u].lvl end
G.UnitClass = function(u) return U[u] and U[u].class end
G.UnitIsUnit = function() return false end
G.IsInInstance = function() return inside end
G.GetTime = function() return clock end
G.PlaySound = function() sounds = sounds + 1 end
A:Reset()
local r = {}
r[#r + 1] = A:Check("nameplate1") or "-"          -- line + sound
r[#r + 1] = A:Check("nameplate1") or "-"          -- same minute: quiet
r[#r + 1] = A:Check("nameplate1", true) or "-"    -- targets you: line, no sound (10 s gap)
r[#r + 1] = A:Check("nameplate2") or "-"          -- same faction
r[#r + 1] = A:Check("nameplate3") or "-"          -- not flagged, can't attack
clock = 200
inside = true
r[#r + 1] = A:Check("nameplate1") or "-"          -- dungeon/battleground: quiet
inside = false
FlipForeverDB.settings.enemyAlert = false
r[#r + 1] = A:Check("nameplate1") or "-"          -- switched off
FlipForeverDB.settings.enemyAlert = nil
r[#r + 1] = A:Check("nameplate1") or "-"          -- a minute later: again
ENEMY = table.concat(r, "#") .. "#" .. sounds
for k, v in pairs(keep) do G[k] = v end
A:Reset()
""")
print("enemy alert:", L("ENEMY"))
lua.execute("""
-- new realm head start: no scans here -> the other realm's price (same faction first), marked; never bought
local FF, P = FlipForever, FlipForever.Professions
local oKey = FF.RealmKey
FF.RealmKey = function() return "NewRealm - Alliance" end
local R = FlipForeverDB.realms
R["NewRealm - Alliance"] = nil
R["Old - Alliance"] = { scans = { { t = 10, d = "77701:100:300:1:1" } } }
R["Other - Horde"] = { scans = { { t = 9e9, d = "77701:100:800:1:1" } } }
local r = {}
local e, realm = FF:EstimateOf(77701)
r[#r + 1] = tostring(e) .. "@" .. tostring(realm)
local pp, est = FF:PlanPriceOf(77701)
r[#r + 1] = pp .. "/" .. tostring(est)
local u, src = P:UnitCost(77701)
r[#r + 1] = u .. "/" .. src
local tip = {}
for _, l in ipairs(FF.Tooltip:Lines(77701)) do tip[#tip + 1] = l[1] .. "=" .. l[2] end
r[#r + 1] = table.concat(tip, ";")
r[#r + 1] = P:EstimateNote() ~= "" and "note" or "nonote"
FlipForeverDB.settings.headStart = false
r[#r + 1] = tostring(FF:EstimateOf(77701)) .. "/" .. P:EstimateNote()
FlipForeverDB.settings.headStart = nil
FF:DB().scans[1] = { t = 20, d = "1:1:1:1:1" }   -- own scan arrived: estimates stop
r[#r + 1] = tostring(FF:EstimateOf(77701)) .. "/" .. tostring(FF:PlanPriceOf(77701))
HEAD = table.concat(r, "#")
R["NewRealm - Alliance"], R["Old - Alliance"], R["Other - Horde"] = nil, nil, nil
FF.RealmKey = oKey
""")
print("head start:", L("HEAD"))
lua.execute("""
-- profession cooldowns: transmutes merged into one entry, known crafts kept when ready, all characters listed
local FF, C = FlipForever, FlipForever.Cooldowns
local oTS, oName = C_TradeSkillUI, UnitName
local CD = { [17187] = 7200, [11479] = 7200, [18560] = 0, [3275] = 0 }
C_TradeSkillUI = { GetRecipeCooldown = function(id) return CD[id] end }
local chars = FF:DB().chars
local keep = {}
for k, v in pairs(chars) do keep[k] = v.cooldowns end
UnitName = function() return "Cdone" end
local recipes = { { id = 17187, name = "Transmute: Arcanite", learned = true }, { id = 11479, name = "Transmute: Iron to Gold", learned = true },
  { id = 18560, name = "Mooncloth", learned = true }, { id = 3275, name = "Linen Bandage", learned = true },
  { id = 99, name = "Transmute: Unlearned", learned = false } }
C:Read(recipes)
UnitName = function() return "Cdtwo" end
CD[18560] = 3 * 86400
C:Read({ recipes[3] })
local r = {}
for _, e in ipairs(C:List()) do r[#r + 1] = e.char .. ":" .. e.name .. ":" .. (e.ready - time() > 60 and "wait" or "ready") end
CDL = table.concat(r, ",") .. "#" .. C:Line()
FlipForeverDB.settings.profCooldowns = false
CDL = CDL .. "#" .. C:Line()
FlipForeverDB.settings.profCooldowns = nil
chars.Cdone, chars.Cdtwo = nil, nil
for k, v in pairs(keep) do if chars[k] then chars[k].cooldowns = v end end
C_TradeSkillUI, UnitName = oTS, oName
""")
print("cooldowns:", L("CDL"))
lua.execute("""
-- expiry saver: 2 expiries since the last sale -> compare with merchant / disenchant before posting
local FF, X, D = FlipForever, FlipForever.ExpirySaver, FlipForever.Disenchant
local oV, oDV, oDE, oName = FF.VendorPrice, D.Value, D.Enabled, FF.ItemName
local VEND, DEV = { [801] = 900 }, { [801] = 3000 }
FF.VendorPrice = function(_, id) return VEND[id] end
D.Value = function(_, id) return DEV[id] end
D.Enabled = function() return true end
FF.ItemName = function(_, id) return "item:" .. id end
local log = FF:DB().log
local saved = {} for i, e in ipairs(log) do saved[i] = e end for k in pairs(log) do log[k] = nil end
FF:Log({ e = "expired", id = 801 })
FF:Log({ e = "sold", id = 801 })
FF:Log({ e = "expired", id = 801 })
local r = { X:Streak(801) }
FF:Log({ e = "expired", name = "item:801" })   -- id unknown: matched by name
r[#r + 1] = X:Streak(801)
printed = {}
r[#r + 1] = tostring(X:Check(801, 2500, 1, 100, 0.05))   -- net ~2275 < DE 3000 -> hold
r[#r + 1] = (printed[1] or ""):find("Disenchanting gives") and "de" or "?"
printed = {}
r[#r + 1] = tostring(X:Check(801, 5000, 1, 100, 0.05))   -- net 4650 > 3000 -> post, with a note
r[#r + 1] = (printed[1] or ""):find("posting it at") and "note" or "?"
DEV[801] = nil
r[#r + 1] = tostring(X:Check(801, 1000, 1, 100, 0.05))   -- net 850 < merchant 900 -> hold
local tl = X:TooltipLines(801)
r[#r + 1] = (tl[1] and tl[1][1]:find("expired 2 times") and tl[1][2]) or "?"
FlipForeverDB.settings.expirySaver = false
r[#r + 1] = tostring(X:Check(801, 1000, 1, 100, 0.05)) .. "/" .. #X:TooltipLines(801)
FlipForeverDB.settings.expirySaver = nil
r[#r + 1] = X:Streak(802)
EXPS = table.concat(r, "#")
for k in pairs(log) do log[k] = nil end for i, e in ipairs(saved) do log[i] = e end
FF.VendorPrice, D.Value, D.Enabled, FF.ItemName = oV, oDV, oDE, oName
""")
print("expiry saver:", L("EXPS"))
lua.execute("""
-- quiet chat: RP realm -> lines kept (or sent to the FlipForever tab); /ff answers and alerts still print
local FF, Q = FlipForever, FlipForever.QuietChat
local oRules, oInfo, oN = FF.Ruleset, GetChatWindowInfo, NUM_CHAT_WINDOWS
local r = {}
Q.log, Q.told = {}, nil
FF.Ruleset = function() return nil end
printed = {}
FF:Print("normal realm")
r[#r + 1] = #printed
FF.Ruleset = function() return "RPPvP" end
printed = {}
FF:Print("kept one")
FF:Print("kept two")
r[#r + 1] = #printed .. "/" .. #Q.log                       -- one notice, two kept
printed = {}
FF:Loud("alert")
SlashCmdList.FLIPFOREVER("reserve")                          -- own command: answers in chat
r[#r + 1] = #printed
printed = {}
SlashCmdList.FLIPFOREVER("log")
r[#r + 1] = (printed[#printed] or ""):find("kept two") and "log" or "?"
local tab = { got = {} }
function tab:AddMessage(t) self.got[#self.got + 1] = t end
NUM_CHAT_WINDOWS = 2
GetChatWindowInfo = function(i) return i == 2 and "FlipForever" or "General" end
ChatFrame2 = tab
printed = {}
FF:Print("to the tab")
r[#r + 1] = #printed .. "/" .. #tab.got
FlipForeverDB.settings.quietChat = false
printed = {}
FF:Print("switched off")
r[#r + 1] = #printed
FlipForeverDB.settings.quietChat = nil
QUIET = table.concat(r, "#")
FF.Ruleset, GetChatWindowInfo, NUM_CHAT_WINDOWS, ChatFrame2 = oRules, oInfo, oN, nil
Q.log, Q.told = {}, nil
""")
print("quiet chat:", L("QUIET"))
assert L("QUIET") == "1#1/2#2#log#0/1#1", L("QUIET")
_x = L("EXPS").split("#")
assert _x[:7] == ["1", "2", "true", "de", "false", "note", "true"], _x
assert "merchant" in _x[7] and _x[8] == "false/0" and _x[9] == "0", _x
_c = L("CDL").split("#")
assert _c[0] == "Cdone:Mooncloth:ready,Cdone:Transmute:wait,Cdtwo:Mooncloth:wait", _c
assert _c[1].startswith("Cooldowns: Mooncloth |cff33ff99ready|r (Cdone)") and "Transmute 2 h (Cdone)" in _c[1] and "Mooncloth 3 days (Cdtwo)" in _c[1], _c
assert _c[2] == "", _c
_h = L("HEAD").split("#")
assert _h[0] == "300@Old - Alliance" and _h[1] == "300/true" and _h[2] == "300/estimate", _h
assert "estimate" in _h[3] and "from Old - Alliance" in _h[3] and _h[4] == "note", _h
assert _h[5] == "nil/" and _h[6] == "nil/nil", _h
assert L("ENEMY") == "Enemy player nearby: Gruk (level 24 Warrior).#-#Enemy player Gruk (level 24 Warrior) is targeting you!#-#-#-#-#Enemy player nearby: Gruk (level 24 Warrior).#2", L("ENEMY")
lua.execute("""
-- craft button: top skill-up (not a trainer recipe), capped by what the bags allow; profit mode only for the open profession
local FF, P = FlipForever, FlipForever.Professions
local oPlan, oProfit, oTS, oPF, oMode, oCur = P.Plan, P.ProfitList, C_TradeSkillUI, ProfessionsFrame, P.mode, P.current
local made = {}
local avail = 3
ProfessionsFrame = { IsShown = function() return true end }
C_TradeSkillUI = { GetBaseProfessionInfo = function() return { professionName = "Tailoring" } end,
  GetRecipeInfo = function(id) return { numAvailable = avail } end,
  CraftRecipe = function(id, n) made[#made + 1] = id .. "x" .. n end }
P.Plan = function() return { { recipe = { id = 11, name = "Linen Bolt" }, crafts = 5 } }, {} end
P.ProfitList = function() return { { recipe = { id = 21, name = "Fire Oil" }, crafts = 4, prof = "Alchemy" },
                                   { recipe = { id = 22, name = "Silk Bag" }, crafts = 2, prof = "Tailoring" } } end
P.mode, P.current = "skill", "Tailoring"
local a = tostring(P:CraftTop())        -- 3 of 5 (materials)
avail = 0
printed = {}
local b = tostring(P:CraftTop())        -- no materials
local bmsg = printed[#printed] or ""
avail = 9
P.mode = "profit"
local c = tostring(P:CraftTop())        -- Silk Bag: the open profession's best
P.Plan = function() return { { recipe = { id = 12, name = "New" }, crafts = 1, learnable = true } }, {} end
P.mode = "skill"
local d = tostring(P:CraftTop())        -- trainer recipe: nothing to craft
FlipForeverDB.settings.craftButton = false
local e = tostring(P:CraftTop())
FlipForeverDB.settings.craftButton = nil
CRAFT = table.concat({ a, b, c, d, e, table.concat(made, ",") }, "|") .. "|" .. bmsg
P.Plan, P.ProfitList, C_TradeSkillUI, ProfessionsFrame, P.mode, P.current = oPlan, oProfit, oTS, oPF, oMode, oCur
""")
print("craft button:", L("CRAFT"))
assert L("CRAFT").startswith("true|false|true|false|false|11x3,22x2|") and "materials for Linen Bolt" in L("CRAFT"), L("CRAFT")
assert L("RESTOCK").startswith("1|0|0|") and "item:501 is sold out (2 sold" in L("RESTOCK"), L("RESTOCK")
assert L("GOALS") == ("  ·  goal |cffffd2000%|r of 50g|  ·  goal |cffffd20050%|r of 50g|  ·  goal |cffffd20012%|r of 200g|"
                      "  ·  goal |cff33ff99110%|r of 50g||nil"), L("GOALS")
assert "bought 12 for" in L("AHSUM") and "posted 10 worth" in L("AHSUM") and "1 auction sold" in L("AHSUM") and "Gold: -" in L("AHSUM") and L("AHSUM").endswith("|0|0"), L("AHSUM")
assert L("VENDOR").startswith("3|1000|0.4|") and L("VENDOR").endswith("|1|7500|true|true|0") and "1 item here can sell for more" in L("VENDOR"), L("VENDOR")
assert L("SEND_ALT") == "Bank|15|Zed|Bank|true|false|12|12|Bank||cff33ff99FlipForever|r: Sent 12 stacks to Bank. Click again to send the rest (3).|false", L("SEND_ALT")
assert L("MB_OPEN") == "3:700:3" and L("MB_LEFT") == 1 and "7s 0c and 3 items" in L("MB_MSG")
assert "bags are full" in L("MB_FULL") and L("MB_FULL").endswith("left 1") and L("MB_OFF") is False

# --- bag value: merchant value, best-way value, items worth posting
lua.execute("""
local FF = FlipForever
local BV = FF.BagValue
local oldCont, oldVendor, oldPrice, oldName = C_Container, FF.VendorPrice, FF.PriceOf, FF.ItemName
local BAGS = { [0] = {
  { itemID = 1, stackCount = 20, quality = 1 },                 -- cloth: AH 50c each, vendor 10c -> post
  { itemID = 2, stackCount = 1, quality = 2, isBound = true },  -- soulbound: vendor only
  { itemID = 3, stackCount = 5, quality = 0 },                  -- grey: vendor only
  { itemID = 4, stackCount = 1, quality = 1 },                  -- AH barely above vendor: not worth it
} }
C_Container = {
  GetContainerNumSlots = function(bag) return bag == 0 and 4 or 0 end,
  GetContainerItemInfo = function(bag, slot) return BAGS[bag] and BAGS[bag][slot] end,
}
local VENDOR = { [1] = 10, [2] = 500, [3] = 20, [4] = 100 }
local AH = { [1] = 50, [2] = 9000, [3] = 999, [4] = 120 }
FF.VendorPrice = function(self, id) return VENDOR[id] end
FF.PriceOf = function(self, id) return AH[id] end
FF.ItemName = function(self, id) return "Item" .. id end
BV.cache = nil
local v = BV:Get()
BV_NUMS = v.vendor .. ":" .. v.ah .. ":" .. #v.post .. ":" .. (v.post[1] and v.post[1].id or 0)
BV_LINE = BV:Line()
TIPL = {}
local tip = { AddLine = function(self, t) TIPL[#TIPL + 1] = t end, AddDoubleLine = function(self, a, b) TIPL[#TIPL + 1] = a .. " = " .. b end }
BV:Tooltip(tip)
BV_TIP = table.concat(TIPL, "|")
FlipForeverDB.settings.bagValue = false
BV_OFF = BV:Line()
FlipForeverDB.settings.bagValue = nil
BV.cache = nil
C_Container, FF.VendorPrice, FF.PriceOf, FF.ItemName = oldCont, oldVendor, oldPrice, oldName
""")
print("bag value:", L("BV_NUMS"), "|", L("BV_LINE"), "|", L("BV_TIP"))
# vendor 200+500+100+100 = 900; best way: cloth 20*47=940, bound 500, grey 100, item4 max(114,100)=114 -> 1654

# --- gathering node timers: spots gathered in the last 15 min are skipped by the next stop
lua.execute("""
local ns = FlipForever.gatherNS
local T = 100000
local route = { mapID = 1, W = 1000, H = 1000, pts = {
  { x = 0.10, y = 0.10, node = { lastMined = T - 60 } },      -- gathered a minute ago: waiting
  { x = 0.50, y = 0.50, node = { lastMined = T - 20 * 60 } }, -- back already
  { x = 0.90, y = 0.90, node = {} },                           -- never gathered
}, order = { 1, 2, 3 } }
local r, w, s = ns.RouteTimers(route, T)
NT_TIMERS = r .. ":" .. w .. ":" .. math.floor(s)
NT_WAIT = math.floor(ns.NodeWait(route.pts[1].node, T))
FlipForeverDB.settings.nodeTimers = false
NT_OFF = ns.NodeWait(route.pts[1].node, T)
FlipForeverDB.settings.nodeTimers = nil
-- risky spots: an enemy alert 2 minutes ago right next to spot 3 makes it wait 8 more minutes
local EA = FlipForever.EnemyAlert
local oldSpots = EA.spots
EA.spots = { { map = 1, x = 0.91, y = 0.90, t = T - 120 }, { map = 2, x = 0.50, y = 0.50, t = T - 10 } }
local r2, w2, s2 = ns.RouteTimers(route, T)
RS_TIMERS = r2 .. ":" .. w2 .. ":" .. math.floor(s2)
RS_WAIT = math.floor(ns.RiskWait(route.pts[3], route, T))
RS_OLD = ns.RiskWait(route.pts[3], route, T + 600)
FlipForeverDB.settings.riskySpots = false
RS_OFF = ns.RiskWait(route.pts[3], route, T)
FlipForeverDB.settings.riskySpots = nil
EA.spots = oldSpots
""")
print("node timers:", L("NT_TIMERS"), L("NT_WAIT"), L("NT_OFF"), "| risky spots:", L("RS_TIMERS"), L("RS_WAIT"), L("RS_OLD"), L("RS_OFF"))
assert L("NT_TIMERS") == "2:1:840" and L("NT_WAIT") == 840 and L("NT_OFF") == 0
assert L("RS_TIMERS") == "1:2:480" and L("RS_WAIT") == 480 and L("RS_OLD") == 0 and L("RS_OFF") == 0
assert L("BV_NUMS") == "900:1654:1:1" and "1 worth posting" in L("BV_LINE") and "Item1 x20" in L("BV_TIP") and L("BV_OFF") == ""

# --- quest helper: learns the giver, objective spots and the hand-in; arrow and map pins
lua.execute("""
local QH, FF = FlipForever.QuestHelper, FlipForever
local oldQL, oldPos, oldName, oldSet = C_QuestLog, FF.Arrow.PlayerPos, UnitName, FF.Arrow.SetTarget
FlipForeverDB.quests = nil
POS = { 1411, 0.50, 0.50 }
FF.Arrow.PlayerPos = function() return POS[1], POS[2], POS[3] end
NPC = "Gornek"
UnitName = function(unit) if unit == "npc" then return NPC end return "Tester" end
QLOG = {}
C_QuestLog = {
  GetNumQuestLogEntries = function() return #QLOG end,
  GetInfo = function(i) local q = QLOG[i] return q and { title = q.title, questID = q.id } end,
  IsComplete = function(id) for _, q in ipairs(QLOG) do if q.id == id then return q.complete end end return false end,
  GetQuestObjectives = function(id) for _, q in ipairs(QLOG) do if q.id == id then return q.objs end end return {} end,
}
ARROWED = nil
FF.Arrow.SetTarget = function(self, m, x, y, label) ARROWED = m .. ":" .. x .. ":" .. y .. ":" .. label end
-- take the quest from Gornek at 50,50
Fire("QUEST_DETAIL")
QLOG[1] = { id = 788, title = "Cutting Teeth", objs = { { text = "Mottled Boar slain: 0/10", numFulfilled = 0, finished = false } } }
Fire("QUEST_ACCEPTED", 788)
Fire("QUEST_LOG_UPDATE")                    -- first look: no point
QH_EMPTY = QH:Spot(QH:Log()[1]) == nil
-- two kills, at 40,60 and 44,64
POS = { 1411, 0.40, 0.60 }
QLOG[1].objs[1].numFulfilled = 1
Fire("QUEST_LOG_UPDATE")
POS = { 1411, 0.44, 0.64 }
QLOG[1].objs[1].numFulfilled = 2
Fire("QUEST_LOG_UPDATE")
local s = QH:Spot(QH:Log()[1])
QH_OBJ = s.kind .. ":" .. string.format("%.2f,%.2f", s.x, s.y) .. ":" .. s.label
-- done: the hand-in goes back to the giver (no hand-in seen yet), with a chat line
QLOG[1].objs[1].numFulfilled, QLOG[1].objs[1].finished, QLOG[1].complete = 10, true, true
PRINTED = {}
local oldPrint = FF.Print
FF.Print = function(self, msg) PRINTED[#PRINTED + 1] = msg end
Fire("QUEST_LOG_UPDATE")
FF.Print = oldPrint
QH_READY_MSG = PRINTED[1] or ""
s = QH:Spot(QH:Log()[1])
QH_TURNIN_GUESS = s.kind .. ":" .. string.format("%.2f,%.2f", s.x, s.y) .. ":" .. s.label
QH:Next()
QH_ARROW = ARROWED
-- a world map showing zone 1411: one pin at the giver
local canvas = CreateFrame("Frame")
canvas.GetWidth = function() return 1000 end
canvas.GetHeight = function() return 600 end
WorldMapFrame = CreateFrame("Frame")
WorldMapFrame.GetMapID = function() return 1411 end
WorldMapFrame.GetCanvas = function() return canvas end
WorldMapFrame.shown = true
QH_PINS = QH:RefreshMap()
WorldMapFrame.GetMapID = function() return 1412 end
QH_PINS_OTHER = QH:RefreshMap()
-- handed in to Gornek, now standing at 52,48
POS = { 1411, 0.52, 0.48 }
Fire("QUEST_COMPLETE")
Fire("QUEST_TURNED_IN", 788, 100, 0)
QH_TURNIN = FlipForeverDB.quests[788].turnin.n .. ":" .. FlipForeverDB.quests[788].turnin.x
-- the next character with the same quest done goes to the learned hand-in
s = QH:Spot(QH:Log()[1])
QH_TURNIN2 = s.label
-- minimap: 1000 x 1000 yard map, 100 yards to the edge of a 140 px minimap
local oldNS, oldCMap, oldCMini = FF.gatherNS, C_Map, C_Minimap
FF.gatherNS = nil
C_Map = { GetMapWorldSize = function() return 1000, 1000 end }
C_Minimap = { GetViewRadius = function() return 100 end }
Minimap = CreateFrame("Frame")
Minimap.GetWidth = function() return 140 end
local n, pins = QH:RefreshMinimap()                    -- standing on the hand-in spot
local p = pins[1]
QH_MM1 = n .. ":" .. string.format("%.0f,%.0f", p.ox + 0, p.oy + 0) .. ":" .. tostring(p.outside)
POS = { 1411, 0.40, 0.48 }                           -- 120 yards west of it: on the edge (64 px east), faded
n, pins = QH:RefreshMinimap()
p = pins[1]
QH_MM2 = n .. ":" .. string.format("%.0f,%.0f", p.ox + 0, p.oy + 0) .. ":" .. tostring(p.outside)
POS = { 1412, 0.40, 0.48 }                           -- another map: none
QH_MM3 = QH:RefreshMinimap()
FF.gatherNS, C_Map, C_Minimap, Minimap = oldNS, oldCMap, oldCMini, nil
-- switched off: no arrow, no pins
FlipForeverDB.settings.questHelper = false
ARROWED = nil
QH:Next()
QH_OFF = (ARROWED == nil) and QH:RefreshMap() == 0
-- an Advisor step pinned on the map shows even with the quest helper off; its own switch hides it
WorldMapFrame.GetMapID = function() return 1411 end
local on = QH:TogglePin(1411, 0.3, 0.7, "Gornek", "Talk to Gornek")
local shown = QH:RefreshMap()
FlipForeverDB.settings.advisorPins = false
local hidden = QH:RefreshMap()
FlipForeverDB.settings.advisorPins = nil
local off = QH:TogglePin(1411, 0.3, 0.7, "Gornek", "Talk to Gornek")
ADV_PIN = tostring(on) .. ":" .. shown .. ":" .. hidden .. ":" .. tostring(off) .. ":" .. #QH:PinStore() .. ":" .. QH:RefreshMap()
FlipForeverDB.settings.questHelper = nil
WorldMapFrame = nil
C_QuestLog, FF.Arrow.PlayerPos, UnitName, FF.Arrow.SetTarget = oldQL, oldPos, oldName, oldSet
""")
print("quest helper:", L("QH_OBJ"), "|", L("QH_TURNIN_GUESS"), "|", L("QH_ARROW"), "| pins:", L("QH_PINS"), L("QH_PINS_OTHER"))
print("quest ready line:", L("QH_READY_MSG"), "| hand-in:", L("QH_TURNIN"), "|", L("QH_TURNIN2"))
assert L("QH_EMPTY") and L("QH_OBJ") == "objective:0.42,0.62:Mottled Boar slain: 0/10"
assert L("QH_TURNIN_GUESS") == "turnin:0.50,0.50:Hand in (quest giver): Gornek"
assert L("QH_ARROW") == "1411:0.5:0.5:Cutting Teeth - Hand in (quest giver): Gornek"
assert "Cutting Teeth" in L("QH_READY_MSG") and L("QH_PINS") == 1 and L("QH_PINS_OTHER") == 0
assert L("QH_TURNIN") == "Gornek:0.52" and L("QH_TURNIN2") == "Hand in: Gornek" and L("QH_OFF")
print("minimap quest pins:", L("QH_MM1"), "|", L("QH_MM2"), "|", L("QH_MM3"))
assert L("QH_MM1") == "1:0,0:false" and L("QH_MM2") == "1:64,0:true" and L("QH_MM3") == 0
lua.execute("""
-- one window style: position saved under its key, Escape closes it unless turned off
local FF = FlipForever
FlipForeverDB.settings.testPos = nil
local n0 = #UISpecialFrames
local w = FF:Window("FlipForeverTestWin", 200, 100, { pos = "testPos", default = { "CENTER", 0, 0 } })
local n1 = #UISpecialFrames
FF:Window("FlipForeverTestWin2", 200, 100, { escape = false, close = false })
WIN = (n1 - n0) .. ":" .. (#UISpecialFrames - n1) .. ":" .. tostring(w.close ~= nil)
""")
print("window style:", L("WIN"))
assert L("WIN") == "1:0:true", L("WIN")
print("advisor map pin:", L("ADV_PIN"))
assert L("ADV_PIN") == "true:1:0:false:0:0"
lua.execute("""
-- controller support: pad names, keyboard keys unchanged, switch off = raw names, next-spot binding
local FF = FlipForever
local oldGBT, oldSet, oldPos = GetBindingText, FF.Arrow.SetTarget, FF.Arrow.PlayerPos
GetBindingText = function(key) return (key:gsub("PAD1$", "A")) end
local l1, l2, l3 = FF:KeyLabel("PAD1"), FF:KeyLabel("SHIFT-PAD1"), FF:KeyLabel("NUMPADPLUS")
FlipForeverDB.settings.controller = false
local l4 = FF:KeyLabel("PAD1")
FlipForeverDB.settings.controller = nil
GetBindingText = nil
local l5 = FF:KeyLabel("PAD1")
GetBindingText = oldGBT
PAD_LABEL = table.concat({ l1, l2, l3, l4, l5 }, ",")
local b = CreateFrame("Button")
local hit = 0
b.SetHitRectInsets = function(_, l) hit = l end
FF:PadFriendly(b, nil)
PAD_HIT = hit
local QH = FF.QuestHelper
local target
FF.Arrow.SetTarget = function(_, m, x, y, label) target = label end
local ps = QH:PinStore() for k in pairs(ps) do ps[k] = nil end
FlipForeverDB.settings.questHelper = false
local none = QH:NextSpot()
QH:TogglePin(1411, 0.3, 0.7, "Gornek", "Talk to Gornek")
QH:NextSpot()
NEXT_SPOT = tostring(none) .. ":" .. tostring(target)
local ps = QH:PinStore() for k in pairs(ps) do ps[k] = nil end
FlipForeverDB.settings.questHelper = nil
FF.Arrow.SetTarget = oldSet
""")
lua.execute("""
-- leveling route: step by race, faction and level; map by learned name first; switch brings back "Level in:"
local FF, AD = FlipForever, FlipForever.Advisor
local oU = { UnitRace, UnitFactionGroup, UnitLevel, UnitClass }
local race, fac, lvl = "Tauren", "Horde", 14
UnitRace = function() return race, race end
UnitFactionGroup = function() return fac end
UnitLevel = function() return lvl end
UnitClass = function() return "Druid", "DRUID" end
local function zoneLine()
  for _, r in ipairs(AD:Compute()) do
    if r.kind == "zone" then return r.text:gsub("^|T.-|t ", ""), r.target end
  end
end
local t1, g1 = zoneLine()
lvl = 3
local t2 = zoneLine()
lvl = 14
FlipForeverDB.mapNames = FlipForeverDB.mapNames or {}
FlipForeverDB.mapNames[99001] = "The Barrens"
local _, g3 = zoneLine()
FlipForeverDB.mapNames[99001] = nil
race, lvl = "Skyborne", 13
local t4, g4 = zoneLine()
race, fac, lvl = "Human", "Alliance", 59
local t5 = zoneLine()
lvl = 60
local _, _, r60 = AD:RouteStep(AD:Player())
t5 = t5 .. ':' .. tostring(r60)
FlipForeverDB.settings.levelRoute = false
lvl = 14
local t6 = zoneLine()
FlipForeverDB.settings.levelRoute = nil
ROUTE = table.concat({ t1, g1 and (g1.mapID .. "@" .. g1.x) or "-", t2, g3 and g3.mapID or "-", t4, tostring(g4), t5, t6 }, "|")
UnitRace, UnitFactionGroup, UnitLevel, UnitClass = oU[1], oU[2], oU[3], oU[4]
""")
print("route:", L("ROUTE"))
assert L("ROUTE") == ("Route (level 11-17): The Crossroads, The Barrens|1413@0.52|Route (level 1-5): Camp Narache, Mulgore|99001|"
                      "Route (level 12-17): Level in The Barrens (Crossroads) or Silverpine Forest.|nil|"
                      "Route (level 58-60): Light's Hope Chapel, Eastern Plaguelands:nil|Level in: Westfall, Loch Modan or Darkshore"), L("ROUTE")
lua.execute("""
-- dungeon advisor: weak slots and armor pick the dungeon; arrow to the entrance; switch brings back the list
local FF, AD, DD = FlipForever, FlipForever.Advisor, FlipForever.DungeonData
local oU = { UnitRace, UnitFactionGroup, UnitLevel, UnitClass, AD.Gear }
local lvl, cls = 22, "WARRIOR"
UnitRace = function() return "Human", "Human" end
UnitFactionGroup = function() return "Alliance" end
UnitLevel = function() return lvl end
UnitClass = function() return cls, cls end
AD.Gear = function()
  return {}, { [5] = { slot = 5, label = "Chest" }, [16] = { slot = 16, label = "Main hand", id = 1, quality = 1, ilvl = 10 },
               [7] = { slot = 7, label = "Legs", id = 2, quality = 2, ilvl = 20 } }
end
local function line()
  for _, r in ipairs(AD:Compute()) do
    if r.kind == "dungeon" then return (r.text:gsub("^|T.-|t ", "")), r.target, r.why end
  end
end
local t1, g1, w1 = line()
cls = "MAGE"
local t2 = line()
local e = DD:Best(22, "Alliance", "WARRIOR", {})
FlipForeverDB.settings.dungeonAdvisor = false
cls = "WARRIOR"
local t3 = line()
FlipForeverDB.settings.dungeonAdvisor = nil
DUNGEON = table.concat({ t1, g1 and (g1.mapID .. "@" .. g1.x .. ":" .. g1.label) or "-", tostring(w1:find("Mutant Scale Breastplate", 1, true) ~= nil),
  t2, tostring(e), t3, tostring(DD:Fits({ "Chest", "Cloth" }, "Plate")), tostring(DD:Armor("HUNTER", 40)) }, "|")
UnitRace, UnitFactionGroup, UnitLevel, UnitClass, AD.Gear = oU[1], oU[2], oU[3], oU[4], oU[5]
""")
print("dungeon:", L("DUNGEON"))
assert L("DUNGEON") == ("Dungeon for upgrades: Wailing Caverns - Chest, Main hand (entrance: The Barrens)|1413@0.46:Wailing Caverns|true|"
                        "Dungeon for upgrades: The Deadmines - Chest, Main hand (entrance: Westfall)|nil|"
                        "Dungeons for your level: The Deadmines, Wailing Caverns, Shadowfang Keep|false|Mail"), L("DUNGEON")
xml = (ADDON / "Bindings.xml").read_text(encoding="utf-8")
print("controller:", L("PAD_LABEL"), "| hit", L("PAD_HIT"), "|", L("NEXT_SPOT"))
assert L("PAD_LABEL") == "A,SHIFT-A,NUMPADPLUS,PAD1,PAD1" and L("PAD_HIT") == -5
assert L("NEXT_SPOT") == "nil:Talk to Gornek - Gornek"
for name in ("CLICK FlipForeverCombatButton:LeftButton", "CLICK FlipForeverEmergencyButton:LeftButton",
             "FLIPFOREVER_NEXT_SPOT", "FLIPFOREVER_ARROW_CLEAR"):
    assert f'name="{name}"' in xml, name
assert "QuestHelper:NextSpot()" in xml and "Arrow:SetManual()" in xml
lua.execute("""
-- crafting cost in tooltips: a known recipe makes the item -> material cost next to the price
local FF, P, TT = FlipForever, FlipForever.Professions, FlipForever.Tooltip
local oStore, oPrice, oEst = P.Store, FF.PriceOf, FF.EstimateOf
local PR = { [2589] = 100, [2996] = 2000 }
FF.PriceOf = function(_, id) return PR[id] end
FF.EstimateOf = function() return nil end
P.Store = function() return { Tailoring = { recipes = {
  { id = 1, name = "Bolt of Linen Cloth", learned = true, out = 2996, outQty = 1, mats = { { 2589, 2 } } },
  { id = 2, name = "Linen Bag", learned = true, out = 4238, outQty = 1, mats = { { 2996, 3 }, { 9999, 1 } } },
  { id = 3, name = "Unlearned", learned = false, out = 2997, mats = { { 2589, 1 } } } } } } end
local r = {}
local c, name, prof, unk = P:CraftCostOf(2996)
r[#r + 1] = table.concat({ c, name, prof, tostring(unk) }, ",")
c, name, prof, unk = P:CraftCostOf(4238)
r[#r + 1] = c .. "," .. tostring(unk)
r[#r + 1] = tostring(P:CraftCostOf(2997))
local function line(id)
  for _, l in ipairs(TT:Lines(id)) do if l[1]:find("crafting cost") then return l[2] end end
  return "none"
end
r[#r + 1] = line(2996)
PR[2996] = 150
r[#r + 1] = line(2996)
FlipForeverDB.settings.craftCostTooltip = false
r[#r + 1] = line(2996)
FlipForeverDB.settings.craftCostTooltip = nil
CRAFTTT = table.concat(r, "#")
P.Store, FF.PriceOf, FF.EstimateOf = oStore, oPrice, oEst
""")
print("craft cost tooltip:", L("CRAFTTT"))
assert L("CRAFTTT").split("#")[:3] == ["200,Bolt of Linen Cloth,Tailoring,false", "6000,true", "nil"], L("CRAFTTT")
assert "profit" in L("CRAFTTT").split("#")[3] and "cheaper to buy" in L("CRAFTTT").split("#")[4], L("CRAFTTT")
assert L("CRAFTTT").split("#")[5] == "none", L("CRAFTTT")
lua.execute("""
-- login recap: auctions that ended while away (minus ones settled while playing), mail flag
local FF, R = FlipForever, FlipForever.LoginRecap
local me = UnitName("player")
local log = FF:DB().log
local saved = {} for i, e in ipairs(log) do saved[i] = e end for k in pairs(log) do log[k] = nil end
local oMail = HasNewMail
local NOW, OUT = 1000000, 1000000 - 30 * 3600   -- logged out 30 h ago
local function add(e) e.char = e.char or me log[#log + 1] = e end
add({ e = "post", id = 1, p = 100, q = 2, dur = 2, t = OUT - 3600 })      -- ends 23 h after logout -> counted
add({ e = "post", id = 2, p = 500, q = 1, dur = 1, t = OUT - 3600 })      -- sold before logout -> settled
add({ e = "sold", id = 2, t = OUT - 600 })
add({ e = "post", id = 3, p = 900, q = 1, dur = 1, t = OUT - 20 * 3600 }) -- ended before logout -> not counted
add({ e = "post", id = 4, p = 700, q = 1, dur = 2, t = OUT - 3600, char = "Alt" }) -- other character
FF:DB().chars[me] = FF:DB().chars[me] or {}
FF:DB().chars[me].logout = OUT
local r = {}
local n, v = R:Ended(me, OUT, NOW)
r[#r + 1] = n .. "," .. v
HasNewMail = function() return true end
r[#r + 1] = R:Line(NOW) or "nil"
FF:DB().chars[me].logout = NOW - 60                 -- short break -> no recap
r[#r + 1] = tostring(R:Line(NOW))
FF:DB().chars[me].logout = OUT
FlipForeverDB.settings.loginRecap = false
r[#r + 1] = tostring(R:Line(NOW))
FlipForeverDB.settings.loginRecap = nil
LRECAP = table.concat(r, "#")
HasNewMail = oMail
FF:DB().chars[me].logout = nil
for k in pairs(log) do log[k] = nil end for i, e in ipairs(saved) do log[i] = e end
""")
print("login recap:", L("LRECAP"))
lr = L("LRECAP").split("#")
assert lr[0] == "1,200" and "1 of your auctions ended" in lr[1] and "new mail" in lr[1] and "30 h" in lr[1], lr
assert lr[2] == "nil" and lr[3] == "nil", lr
lua.execute("""
-- watch list: /ff watch adds, scans and browse rows alert once per 10 min at or below the price
local FF, W = FlipForever, FlipForever.WatchList
local list = W:List()
for k in pairs(list) do list[k] = nil end
W:Reset()
FF:DB().names[2589] = "Linen Cloth"
local r = {}
r[#r + 1] = table.concat({ W:ParseMoney("2g"), W:ParseMoney("1.5"), W:ParseMoney("50s"), W:ParseMoney("1g50s"), tostring(W:ParseMoney("x")) }, ",")
printed = {}
SlashCmdList.FLIPFOREVER("watch linen cloth 50s")
r[#r + 1] = tostring(list[2589])
SlashCmdList.FLIPFOREVER("watch |cffffffff|Hitem:2592::::|h[Wool Cloth]|h|r 1g")
r[#r + 1] = tostring(list[2592])
r[#r + 1] = tostring(W:Seen(2589, 6000, 100))                 -- above the price
r[#r + 1] = (W:Seen(2589, 4000, 100) or "nil"):find("Linen Cloth is listed at") and "alert" or "?"
r[#r + 1] = tostring(W:Seen(2589, 3000, 200))                 -- within 10 min
FF:AddScan("full", { [2592] = { min = 9000, p25 = 9000, qty = 5, n = 1 } })
r[#r + 1] = W.lastScanHit or "scan"
printed = {}
FF:AddScan("full", { [2589] = { min = 100, p25 = 100, qty = 5, n = 1 } }) -- still quiet for 2589 (GetTime based)
SlashCmdList.FLIPFOREVER("watch remove 2592")
r[#r + 1] = tostring(list[2592])
FlipForeverDB.settings.watchList = false
r[#r + 1] = tostring(W:Seen(2589, 1, 99999))
FlipForeverDB.settings.watchList = nil
WATCHL = table.concat(r, "#")
for k in pairs(list) do list[k] = nil end
""")
print("watch list:", L("WATCHL"))
wl = L("WATCHL").split("#")
assert wl[0] == "20000,15000,5000,15000,nil" and wl[1] == "5000" and wl[2] == "10000", wl
assert wl[3] == "nil" and wl[4] == "alert" and wl[5] == "nil" and wl[7] == "nil" and wl[8] == "nil", wl
lua.execute("""
-- sell alerts (switch watchSell): /ff watch sell adds, alert at or above the price, quiet 10 min, scans too
local FF, W = FlipForever, FlipForever.WatchList
local sell = W:SellList()
for k in pairs(sell) do sell[k] = nil end
W:Reset()
local r = {}
SlashCmdList.FLIPFOREVER("watch sell linen cloth 2g")
r[#r + 1] = tostring(sell[2589])
r[#r + 1] = tostring(W:List()[2589])                             -- the buy watch list is untouched
r[#r + 1] = tostring(W:SeenSell(2589, 15000, 100))              -- below the sell price
r[#r + 1] = (W:Seen(2589, 25000, 100) or "nil") .. "|" .. tostring(W:SeenSell(2589, 30000, 200))
local said = {}
local oldLoud = FF.Loud
FF.Loud = function(_, m) said[#said + 1] = m end
W:Reset()
FF:AddScan("full", { [2589] = { min = 22000, p25 = 22000, qty = 5, n = 1 } })
FF.Loud = oldLoud
r[#r + 1] = tostring(#said == 1 and said[1]:find("Sell alert: Linen Cloth now sells at") ~= nil)
SlashCmdList.FLIPFOREVER("watch sell remove linen cloth")
r[#r + 1] = tostring(sell[2589])
sell[2589] = 1
FlipForeverDB.settings.watchSell = false
W:Reset()
r[#r + 1] = tostring(W:SeenSell(2589, 99999, 1))
FlipForeverDB.settings.watchSell = nil
sell[2589] = nil
WSELL = table.concat(r, "#")
""")
lua.execute("""
-- your last sale in tooltips (switch lastSale): newest invoice by id or by name, price each before the cut
local FF, TT = FlipForever, FlipForever.Tooltip
local log = FF:DB().log
local n0 = #log
FF:DB().names[77001] = "Test Silk"
FF:DB().names[77002] = "Test Wool"
log[#log + 1] = { e = "invoice", id = 77001, name = "Test Silk", q = 4, gross = 2000, cut = 100, t = 1000 }
log[#log + 1] = { e = "invoice", name = "Test Silk", q = 1, gross = 700, cut = 35, t = 5000 }
log[#log + 1] = { e = "invoice", id = 77002, name = "Test Wool", q = 2, gross = 3000, cut = 150, t = 4000 }
local r = {}
local l = TT:LastSaleLine(77001, 5000 + 7200)
r[#r + 1] = l and l[2] or "nil"
l = TT:LastSaleLine(77002, 4000 + 3 * 86400)
r[#r + 1] = l and l[2] or "nil"
r[#r + 1] = tostring(TT:LastSaleLine(12345))
FlipForeverDB.settings.lastSale = false
r[#r + 1] = tostring(TT:LastSaleLine(77001))
FlipForeverDB.settings.lastSale = nil
for i = #log, n0 + 1, -1 do log[i] = nil end
LASTS = table.concat(r, "#")
""")
lua.execute("""
-- item notes (switch itemNotes): /ff note sets, tooltip line, app notes newer win, remove, switch off
local FF, N = FlipForever, FlipForever.Notes
local store = N:Store()
FF:DB().names[77001] = "Test Silk"
FF:DB().names[77003] = "Big Iron Bar"
local r = {}
SlashCmdList.FLIPFOREVER("note test silk sells on weekends")
r[#r + 1] = tostring(N:Get(77001))
SlashCmdList.FLIPFOREVER("note |cffffffff|Hitem:77003::::|h[Big Iron Bar]|h|r keep 20")
r[#r + 1] = tostring(N:Get(77003))
local l = FF.Tooltip:Lines(77001)
local seen = false
for _, x in ipairs(l) do if x[2] == "sells on weekends" then seen = true end end
r[#r + 1] = tostring(seen)
FlipForever_Notes = { [FF:RealmKey()] = { [77001] = { text = "from the app", t = store[77001].t + 10 },
                                          [77003] = { text = "old app note", t = 1 } } }
r[#r + 1] = N:Get(77001) .. "|" .. N:Get(77003)
SlashCmdList.FLIPFOREVER("note remove 77003")
r[#r + 1] = tostring(N:Get(77003)) .. "|" .. tostring(store[77003].text)
FlipForeverDB.settings.itemNotes = false
r[#r + 1] = tostring(N:TooltipLine(77001))
FlipForeverDB.settings.itemNotes = nil
FlipForever_Notes = nil
store[77001], store[77003] = nil, nil
NOTES = table.concat(r, "#")
""")
print("item notes:", L("NOTES"))
assert L("NOTES") == "sells on weekends#keep 20#true#from the app|keep 20#nil|#nil", L("NOTES")
_nc = _sqlite3.connect(":memory:")
_nc.executescript(_store.SCHEMA)
_engine.set_note(_nc, "R", 5, "buy under 2g", t=100)
assert _engine.merge_notes(_nc, "R", {5: {"text": "older", "t": 50}, 6: {"text": "game note", "t": 70}}) == 1
assert _engine.notes_text(_nc, "R") == {5: "buy under 2g", 6: "game note"}
assert _engine.merge_notes(_nc, "R", {5: {"text": "", "t": 200}}) == 1   # removed in game
assert _engine.notes_text(_nc, "R") == {6: "game note"} and list(_engine.all_notes(_nc)) == ["R"]
# scans keep prices above 2^31 copper (an 800,000g listing broke WoW's %d on AUCTION_HOUSE_CLOSED)
lua.execute("""
local FF = FlipForever
FF:AddScan("partial", { [77001] = { min = 8000000000, p25 = 8000000000, qty = 1, n = 1 } })
local scans = FF:DB().scans
BIGSCAN = scans[#scans].d
""")
assert L("BIGSCAN") == "77001:8000000000:8000000000:1:1", L("BIGSCAN")
# gold per hour (app setting gold_per_hour): play sessions from the addon, gold change per hour played
lua.execute("""
local FF, S = FlipForever, FlipForever.Sessions
local oldMoney = GetMoney
local m = 1000
GetMoney = function() return m end
FF:DB().sessions = nil
S:Start(10000); m = 51000
local a = S:Stop(10000 + 3600)                 -- one hour, +4g
S:Start(20000)
local b = S:Stop(20000 + 60)                   -- a quick relog: not kept
S:Stop(30000)                                  -- not started: nothing
GetMoney = oldMoney
local list = FF:DB().sessions
SESS = #list .. "#" .. a.c .. "#" .. (a.m1 - a.m0) .. "#" .. (a.e - a.s) .. "#" .. tostring(b)
""")
print("sessions:", L("SESS"))
assert L("SESS").split("#")[0] == "1" and L("SESS").split("#")[2:] == ["50000", "3600", "nil"], L("SESS")
_gc = _sqlite3.connect(":memory:")
_gc.executescript(_store.SCHEMA)
_now = 2_000_000
_ses = [{"c": "A", "s": _now - 3 * 3600, "e": _now - 2 * 3600, "m0": 0, "m1": 100000},        # today: +10g in 1 h
        {"c": "A", "s": _now - 3 * 86400, "e": _now - 3 * 86400 + 7200, "m0": 0, "m1": -20000},  # week: -2g in 2 h
        {"c": "B", "s": _now - 600, "e": _now - 300, "m0": 0, "m1": 5000},                       # 5 min: too short for a rate
        {"c": "C", "s": _now - 20 * 86400, "e": _now - 20 * 86400 + 3600, "m0": 0, "m1": 1},     # older than a week
        {"c": "D", "s": 5, "e": 4}, "junk"]
assert _engine.merge_sessions(_gc, "R", _ses, now=_now) == 4
assert _engine.merge_sessions(_gc, "R", _ses[:2], now=_now) == 0           # same sessions again: not doubled
_gc.execute("INSERT INTO events VALUES ('u1','R',?, 'invoice', 1, 'Item', 1, 0, 0, 33000, 3000, 0, 'A')", (_now - 3600,))
_gph = _engine.gold_per_hour(_gc, "R", now=_now)
print("gold per hour:", _gph)
assert [r["char"] for r in _gph] == ["A", "B"], _gph
assert (_gph[0]["day_rate"], _gph[0]["week_rate"], _gph[0]["sales_rate"], _gph[0]["week_secs"]) == (100000, 26667, 10000, 10800), _gph[0]
assert _gph[1]["week_rate"] is None and _gph[1]["day_secs"] == 300, _gph[1]
# budget split across characters (app setting budget_split): half even, half by 14-day flip profit
_bs = _engine.budget_split([{"char": "A", "profit14": 30000}, {"char": "B", "profit14": 10000}, {"char": "C", "profit14": -5000}],
                           {"A": 500, "B": 500, "C": 500})
assert [(s["char"], s["suggest"]) for s in _bs] == [("A", 810), ("B", 440), ("C", 250)], _bs
_bs = _engine.budget_split([{"char": "A", "profit14": 0}, {"char": "B", "profit14": -1}], {"A": 300, "B": 100})
assert [s["suggest"] for s in _bs] == [200, 200] and _engine.budget_split([{"char": "A"}], {"A": 1}) == [], _bs
print("last sale:", L("LASTS"))
_ls = L("LASTS").split("#")
assert "each, 2 h ago" in _ls[0] and "x" not in _ls[0].split("each")[1] and "x2, 3 days ago" in _ls[1] and _ls[2] == "nil" and _ls[3] == "nil", _ls
print("sell alerts:", L("WSELL"))
ws = L("WSELL").split("#")
assert ws[0] == "20000" and ws[1] == "nil" and ws[2] == "nil" and ws[3] == "nil|nil" and ws[4] == "true" and ws[5] == "nil" and ws[6] == "nil", ws
lua.execute("""
-- alt item counts: per character bags/bank/mail, tooltip line, switch
local FF, A = FlipForever, FlipForever.AltCounts
local chars = FF:DB().chars
local saved = {}
for k, v in pairs(chars) do saved[k] = v.items end
for k, v in pairs(chars) do v.items = nil end
chars.Mainy = chars.Mainy or {}
chars.Alty = chars.Alty or {}
chars.Mainy.items = { bags = { [2589] = 15 }, bank = { [2589] = 5 } }
chars.Alty.items = { mail = { [2589] = 3 }, bags = { [2592] = 1 } }
local r = {}
local c = A:Counts(2589)
r[#r + 1] = #c .. ":" .. c[1].name .. c[1].total .. ":" .. c[2].name .. c[2].total
local l = A:TooltipLine(2589)
r[#r + 1] = l[1] .. "|" .. l[2]
r[#r + 1] = tostring(A:TooltipLine(4242))
FlipForeverDB.settings.altCounts = false
r[#r + 1] = tostring(A:TooltipLine(2589))
FlipForeverDB.settings.altCounts = nil
local found = "none"
for _, x in ipairs(FF.Tooltip:Lines(2589)) do if x[1]:find("you have") then found = x[2] end end
r[#r + 1] = found
FF:DB().names[2589] = "Linen Cloth"
printed = {}
SlashCmdList.FLIPFOREVER("find linen cloth")
r[#r + 1] = #printed .. "|" .. tostring(printed[2])
ALTC = table.concat(r, "#")
chars.Mainy, chars.Alty = nil, nil
for k, v in pairs(chars) do v.items = saved[k] end
""")
print("alt counts:", L("ALTC"))
ac = L("ALTC").split("#")
assert ac[0] == "2:Mainy20:Alty3" and ac[1] == "  you have 23|Mainy 20 (bank 5), Alty 3 (mail 3)", ac
assert ac[2] == "nil" and ac[3] == "nil" and ac[4].startswith("Mainy 20"), ac
assert ac[5].startswith("3|") and "Mainy: 20 (bags 15, bank 5)" in ac[5], ac

# deposit in tooltips (switch depositTooltip): only at the auction house; own posts first, else the usual rate
lua.execute("""
local FF, TT = FlipForever, FlipForever.Tooltip
local r = {}
local function dep() for _, x in ipairs(TT:Lines(2589)) do if x[1]:find("deposit") then return x[2] end end return "none" end
local oldAH, oldVP, oldCAH = TT.AHOpen, FF.VendorPrice, C_AuctionHouse
TT.AHOpen = function() return false end
r[#r + 1] = dep()                                   -- closed: nothing
TT.AHOpen = function() return true end
C_AuctionHouse = nil
FF.VendorPrice = function(_, id) return 100 end
local d, src = TT:Deposits(987654)
r[#r + 1] = d[1] .. "," .. d[2] .. "," .. d[3] .. "," .. src
local log = FF:DB().log
log[#log + 1] = { e = "post", id = 987654, q = 4, dep = 160, dur = 2 }
d, src = TT:Deposits(987654)
r[#r + 1] = d[1] .. "," .. d[2] .. "," .. d[3] .. "," .. src
table.remove(log)
r[#r + 1] = dep() ~= "none" and "line" or "noline"
FlipForeverDB.settings.depositTooltip = false
r[#r + 1] = dep()
FlipForeverDB.settings.depositTooltip = nil
TT.AHOpen, FF.VendorPrice, C_AuctionHouse = oldAH, oldVP, oldCAH
DEPT = table.concat(r, "#")
""")
print("deposit tooltip:", L("DEPT"))
assert L("DEPT") == "none#5,20,60,vendor#10,40,120,own#line#none", L("DEPT")

# sell-now signal (switch sellNow / app sell_now): held items whose cheapest listing is 25%+ above usual
lua.execute("""
local FF, P = FlipForever, FlipForever.Planner
local oldModel, oldPlan = P.Model, FF.Plan
local T = time()
P.Model = function() return {
  [501] = { market = 100, cur_min = 140, cur_t = T - 60 },        -- held, 40% above: sell now
  [502] = { market = 100, cur_min = 110, cur_t = T - 60 },        -- held, only 10% above
  [503] = { market = 100, cur_min = 200, cur_t = T - 60 },        -- not held
  [504] = { market = 100, cur_min = 200, cur_t = T - 9 * 3600 },  -- held, old scan
} end
FF.Plan = function() return { sell = { { id = 501, name = "Hot", held = true }, { id = 502, name = "Calm", held = true },
  { id = 503, name = "Market" }, { id = 504, name = "Old", held = true } } } end
local r = {}
for _, id in ipairs({ 501, 502, 503, 504 }) do r[#r + 1] = tostring(P:SellNow(id, T)) end
r[#r + 1] = tostring(P:SellNowNote(T))
local tip = "none"
for _, x in ipairs(FF.Tooltip:Lines(501)) do if x[1]:find("sell now") then tip = x[2] end end
r[#r + 1] = tip
FlipForeverDB.settings.sellNow = false
r[#r + 1] = tostring(P:SellNow(501, T)) .. "," .. #P:SellNowList(T)
FlipForeverDB.settings.sellNow = nil
P.Model, FF.Plan = oldModel, oldPlan
SELLN = table.concat(r, "#")
""")
print("sell now:", L("SELLN"))
_sn = L("SELLN").split("#")
assert abs(float(_sn[0]) - 0.4) < 1e-9 and _sn[1:4] == ["nil", "nil", "nil"], _sn
assert "Hot (+40%)" in _sn[4] and "Calm" not in _sn[4] and _sn[5] == "listed 40% above usual" and _sn[6] == "nil,0", _sn
_sm = {1: _engine.Market(1, 100, 140, 140, 10, int(NOW) - 60, 5, 2, 0.1, 1.0, 0.0),
       2: _engine.Market(2, 100, 110, 110, 10, int(NOW) - 60, 5, 2, 0.1, 1.0, 0.0)}
_sl = _engine.Ledger({1: _engine.ItemLedger(1, "Hot"), 2: _engine.ItemLedger(2, "Calm")}, [], [])
for _led in _sl.items.values():
    _led.inventory.append([3, 80, None, NOW - 3600])
_hot = _engine.sell_now(_sl, _sm, now=NOW)
assert list(_hot) == [1] and abs(_hot[1] - 0.4) < 1e-9, _hot

# falling price warning (switch fallingPrice / app falling_warning): held, 5+ scans on 2+ days, trend <= -15%
_sm[1].trend, _sm[2].trend = -0.2, -0.05
_fall = _engine.falling_prices(_sl, _sm)
assert list(_fall) == [1], _fall
_sm[1].nscans = 3
assert _engine.falling_prices(_sl, _sm) == {}
# rising markets (app setting rising_markets): +15% in 3 days, 3+ sales a day, 5+ scans on 2+ days
_rm = {i: _engine.Market(i, 1000, 1000, 1000, 10, int(NOW), 6, 3, 0.1, v, tr)
       for i, v, tr in ((11, 5.0, 0.30), (12, 5.0, 0.20), (13, 1.0, 0.50), (14, 5.0, 0.05))}
_rise = _engine.rising_markets(_rm, {11: "Up30", 12: "Up20"})
assert [r["name"] for r in _rise] == ["Up30", "Up20"] and _rise[0]["price"] == 1300, _rise
lua.execute("""
local FF, P = FlipForever, FlipForever.Planner
local oldModel, oldPlan = P.Model, FF.Plan
P.Model = function() return {
  [601] = { market = 100, cur_min = 80, cur_t = 0, nscans = 6, days_seen = 3, trend = -0.2 },
  [602] = { market = 100, cur_min = 95, cur_t = 0, nscans = 6, days_seen = 3, trend = -0.05 },
  [603] = { market = 100, cur_min = 80, cur_t = 0, nscans = 6, days_seen = 3, trend = -0.3 },
} end
FF.Plan = function() return { sell = { { id = 601, held = true }, { id = 602, held = true }, { id = 603 } } } end
local r = { tostring(P:Falling(601)), tostring(P:Falling(602)), tostring(P:Falling(603)) }
local tip = "none"
for _, x in ipairs(FF.Tooltip:Lines(601)) do if x[1]:find("price falling") then tip = x[2] end end
r[#r + 1] = tip
FlipForeverDB.settings.fallingPrice = false
r[#r + 1] = tostring(P:Falling(601))
FlipForeverDB.settings.fallingPrice = nil
P.Model, FF.Plan = oldModel, oldPlan
FALLN = table.concat(r, "#")
""")
# materials shopping list (switch matsList): the top recipe's missing mats join the shopping list at the AH
lua.execute("""
local FF, PR = FlipForever, FlipForever.Professions
local oldPlan, oldBuy, oldCur, oldMode = FF.Plan, PR.BuyList, PR.current, PR.mode
local plan = { buy = { { id = 2589, qty = 5, max = 60 }, { id = 900, qty = 1, max = 1, mats = true } } }
FF.Plan = function() return plan end
PR.current, PR.mode = "Tailoring", "skill"
PR.BuyList = function() return { { id = 2589, qty = 3, max = 70 }, { id = 2320, qty = 4, max = 125 } } end
local r = { PR:AddMatsToPlan() }
local ids = {}
for _, b in ipairs(plan.buy) do ids[#ids + 1] = b.id .. (b.mats and "m" or "") end
r[#r + 1] = table.concat(ids, ",")
r[#r + 1] = PR:AddMatsToPlan() .. ":" .. #plan.buy          -- refreshed, not doubled
FlipForeverDB.settings.matsList = false
r[#r + 1] = PR:AddMatsToPlan() .. ":" .. #plan.buy          -- off: old mats entries removed
FlipForeverDB.settings.matsList = nil
FF.Plan, PR.BuyList, PR.current, PR.mode = oldPlan, oldBuy, oldCur, oldMode
MATSL = table.concat(r, "#")
""")
print("mats list:", L("MATSL"))
assert L("MATSL") == "1#2589,2320m#1:2#0:1", L("MATSL")

# profitable recipe alert (switch profitAlert): only recipes that became profitable since the last scan are named
lua.execute("""
local FF, PR = FlipForever, FlipForever.Professions
local oldList, oldPrint = PR.ProfitList, FF.Print
local store = FF.Advisor:CharStore()
local oldSet = store.profitAlerted
store.profitAlerted = nil
local said = {}
FF.Print = function(_, msg) said[#said + 1] = msg end
local list = { { recipe = { id = 1, out = 2589, name = "A" }, profit = 500 } }
PR.ProfitList = function() return list end
local r = { tostring(PR:ProfitAlert()) }                        -- first scan: remembered only
list = { list[1], { recipe = { id = 2, name = "Bolt" }, profit = 12000 } }
r[#r + 1] = tostring(PR:ProfitAlert())                          -- recipe 2 is new
r[#r + 1] = tostring(PR:ProfitAlert())                          -- nothing new
FlipForeverDB.settings.profitAlert = false
list = { { recipe = { id = 3, name = "C" }, profit = 1 } }
r[#r + 1] = tostring(PR:ProfitAlert())                          -- off
FlipForeverDB.settings.profitAlert = nil
r[#r + 1] = #said .. ":" .. tostring(said[1] and said[1]:find("Bolt") ~= nil)
PR.ProfitList, FF.Print, store.profitAlerted = oldList, oldPrint, oldSet
PROFAL = table.concat(r, "#")
""")
print("profit alert:", L("PROFAL"))
assert L("PROFAL") == "0#1#0#nil#1:true", L("PROFAL")

# speak in dialect (switch chatDialect): translation, links kept, sending, window, /ff talk and /fft
lua.execute("""
local FF, D = FlipForever, FlipForever.Dialect
local T = function(d, s) return (D:Translate(d, s)) end
local link = "|cff1eff00|Hitem:2589::::::::|h[Linen Cloth]|h|r"
DLG = table.concat({
  T("troll", "Hello my friend, this is the best " .. link .. "!"),
  T("troll", "Thank you"),
  T("dwarf", "I don't know, little boy."),
  T("orc", "Yes, thank you."),
  T("pirate", "Hello friend, the gold is mine"),
  T("goblin", "How much for the gold, friend?"),
  T("troll", ""),
}, "#")
local sent = {}
local oldSend = SendChatMessage
SendChatMessage = function(msg, kind, lang, target) sent[#sent + 1] = kind .. ":" .. tostring(target) .. ":" .. msg end
local r = {}
r[#r + 1] = D:Send("troll", "you are", "GUILD")
r[#r + 1] = D:Send("dwarf", "hi", "WHISPER")                         -- no target: not sent
r[#r + 1] = D:Send("dwarf", "hi", "WHISPER", "Bob")
r[#r + 1] = D:Send("goblin", string.rep("word ", 80), "SAY")          -- 400 letters: two lines
D:SetCurrent("orc")
SlashCmdList.FLIPFOREVER("talk dwarf yes please")                     -- sets dwarf, sends in Say
SLASH_RES = D:Current()
SlashCmdList.FLIPFOREVERTALK("hello there")
local w = D:Open()
r[#r + 1] = tostring(w ~= nil and w:IsShown())
FlipForeverDB.settings.chatDialect = false
SlashCmdList.FLIPFOREVER("talk troll hey")                             -- off: falls through to help, nothing sent
FlipForeverDB.settings.chatDialect = nil
SendChatMessage = oldSend
ChatFrame1 = ChatFrame1 or CreateFrame("Frame")
local b = D:UpdateChatButton()
r[#r + 1] = tostring(b ~= nil and b:IsShown())
FlipForeverDB.settings.dialectChatButton = false
D:UpdateChatButton()
r[#r + 1] = tostring(b:IsShown())
FlipForeverDB.settings.dialectChatButton = nil
D:UpdateChatButton()
r[#r + 1] = SLASH_RES
DLS = table.concat(r, "#") .. "|" .. table.concat(sent, "/")
""")
lua.execute("""
-- dialects in other languages: picked language, the game's language (auto), UTF-8 words
local FF, D = FlipForever, FlipForever.Dialect
local oldLocale = GetLocale
local r = {}
r[#r + 1] = (D:Translate("troll", "Hallo mein Freund, das ist gut", "de"))
r[#r + 1] = (D:Translate("dwarf", "Ja, Tschüss!", "de"))
r[#r + 1] = (D:Translate("orc", "Merci, au revoir", "fr"))
r[#r + 1] = (D:Translate("goblin", "Sí, adiós amigo", "es"))
r[#r + 1] = (D:Translate("pirate", "Ciao amico", "it"))
r[#r + 1] = (D:Translate("orc", "Olá, obrigado", "pt"))
GetLocale = function() return "deDE" end
r[#r + 1] = D:Lang()
D:SetLang("fr")
r[#r + 1] = D:Lang()
D:SetLang("auto")
r[#r + 1] = D:Lang() .. "," .. tostring(FlipForeverDB.settings.dialectLang)
GetLocale = function() return "ruRU" end
r[#r + 1] = D:Lang()
GetLocale = oldLocale
r[#r + 1] = #D.LANGS
DLANG = table.concat(r, "#")
""")
lua.execute("""
-- autocorrect (switch dialectAutocorrect): typos and shorthand fixed before the dialect, per language
local FF, D = FlipForever, FlipForever.Dialect
local r = {}
r[#r + 1] = (D:Correct("teh gold is mine, i dont know u", "en"))
r[#r + 1] = (D:Correct("Dont SELL IT", "en"))
r[#r + 1] = (D:Translate("troll", "thx friend", "en"))
r[#r + 1] = (D:Correct("ca va tres bien", "fr"))
r[#r + 1] = (D:Correct("vc nao sabe", "pt"))
r[#r + 1] = (D:Translate("goblin", "q tal |cff1eff00|Hitem:2589::::::::|h[q]|h|r", "es"))
r[#r + 1] = (D:Correct("hi there. how are u? fine... ok", "en"))
r[#r + 1] = (D:Correct("ich habe gold für die gilde. wo ist der händler? über sturmwind", "de"))
r[#r + 1] = (D:Correct("thrall and silvanas met in orgrimar near booty bay, for the horde", "en"))
r[#r + 1] = (D:Correct("pour la horde, à hurlevent et lune-d'argent", "fr"))
r[#r + 1] = (D:Correct("THRALL Thrall", "en"))
FlipForeverDB.settings.dialectAutocorrect = false
r[#r + 1] = (D:Translate("orc", "teh", "en"))
FlipForeverDB.settings.dialectAutocorrect = nil
local w = D:Open()
r[#r + 1] = tostring(w.autocorrect ~= nil)
DFIX = table.concat(r, "#")
""")
lua.execute("""
-- more voices (switch dialectVoices) and the Emote channel (switch dialectEmote)
local FF, D = FlipForever, FlipForever.Dialect
local r = {}
r[#r + 1] = (D:Translate("forsaken", "hello friend, thank you", "en"))
r[#r + 1] = (D:Translate("tauren", "goodbye brother", "en"))
r[#r + 1] = (D:Translate("nightelf", "hallo freund", "de"))
r[#r + 1] = (D:Translate("tauren", "merci", "fr"))
r[#r + 1] = (D:Translate("skyborne", "hello friend, thank you", "en")) .. "~" .. (D:Translate("skyborne", "danke freund", "de"))
D:SetCurrent("tauren")
r[#r + 1] = D:Current()
FlipForeverDB.settings.dialectVoices = false
r[#r + 1] = D:Current()                         -- tauren not available: falls back
D:SetCurrent("nightelf")
r[#r + 1] = tostring(D:Available("nightelf")) .. "," .. tostring(D:Available("draenei"))
FlipForeverDB.settings.dialectVoices = nil
local sent = {}
local oldSend = SendChatMessage
SendChatMessage = function(msg, kind) sent[#sent + 1] = kind .. ":" .. msg end
SlashCmdList.FLIPFOREVER("talk undead yes")
r[#r + 1] = D:Current()
r[#r + 1] = table.concat(D:Channels(), ",")
FlipForeverDB.settings.dialectEmote = false
r[#r + 1] = table.concat(D:Channels(), ",")
FlipForeverDB.settings.dialectEmote = nil
r[#r + 1] = tostring(D:Send("forsaken", "waves hello", "EMOTE"))
SendChatMessage = oldSend
-- "Put in chat box": only the text goes to the chat box, with a real chat frame (a boolean broke it in game)
local opened = {}
local oldOpen, oldDefault = ChatFrame_OpenChat, DEFAULT_CHAT_FRAME
DEFAULT_CHAT_FRAME = DEFAULT_CHAT_FRAME or CreateFrame("Frame")
ChatFrame_OpenChat = function(text, frame) opened[#opened + 1] = tostring(text) .. "~" .. type(frame) end
D:SetCurrent("troll")
local w = D:Open("hello")
w.input.GetText = function() return "hello" end
w.put.OnClick(w.put)
ChatFrame_OpenChat, DEFAULT_CHAT_FRAME = oldOpen, oldDefault
r[#r + 1] = table.concat(opened, ",")
DVOICE = table.concat(r, "#") .. "|" .. table.concat(sent, "/")
""")
print("dialect voices:", L("DVOICE"))
_dv, _dvs = L("DVOICE").split("|", 1)
_dv = _dv.split("#")
assert _dv[0] == "Greetings, mortal fellow Forsaken, my thanks, such as they are", _dv[0]
assert _dv[1] == "Walk with the Earth Mother brother", _dv[1]
assert _dv[2] == "Ishnu-alah Gefährte", _dv[2]
assert _dv[3] == "La Terre-Mère te remercie", _dv[3]
assert _dv[4] == "Fair winds wind-sibling, the winds thank you~Die Winde danken dir Windgeschwister", _dv[4]
assert _dv[5:] == ["tauren", "troll", "false,false", "forsaken", "SAY,YELL,PARTY,RAID,INSTANCE_CHAT,GUILD,WHISPER,EMOTE", "SAY,YELL,PARTY,RAID,INSTANCE_CHAT,GUILD,WHISPER", "1", "Hey dere, mon~table"], _dv
assert _dvs == "SAY:Indeed/EMOTE:waves Greetings, mortal", _dvs
print("dialect autocorrect:", L("DFIX"))
_df = L("DFIX").split("#")
assert _df[0] == "The gold is mine, I don't know you", _df[0]
assert _df[1] == "Don't SELL IT", _df[1]
assert _df[2] == "Tanks mon", _df[2]
assert _df[3] == "Ça va très bien", _df[3]
assert _df[4] == "Você não sabe", _df[4]
assert "|h[q]|h|r" in _df[5] and not _df[5].startswith("q "), _df[5]
assert _df[6] == "Hi there. How are you? Fine... ok", _df[6]
assert _df[7] == "Ich habe Gold für die Gilde. Wo ist der Händler? Über Sturmwind", _df[7]
assert _df[8] == "Thrall and Sylvanas met in Orgrimmar near Booty Bay, for the Horde", _df[8]
assert _df[9] == "Pour la Horde, à Hurlevent et Lune-d'Argent", _df[9]
assert _df[10] == "THRALL Thrall", _df[10]
assert _df[11] == "teh", _df[11]
assert _df[12] == "true", _df
print("dialect languages:", L("DLANG"))
_dg = L("DLANG").split("#")
assert _dg[0] == "Hey Mon mei Mon, dat sein gut", _dg[0]
assert _dg[1] == "Jo, Pfiat di!", _dg[1]
assert _dg[2] == "Aka'magosh, Lok'tar", _dg[2]
assert _dg[3] == "Trato hecho, El tiempo es oro, amigo colega", _dg[3]
assert _dg[4] == "Arr, ahoy mozzo", _dg[4]
assert _dg[5] == "Throm-ka, Aka'magosh", _dg[5]
assert _dg[6:] == ["de", "fr", "de,nil", "en", "6"], _dg
print("dialect:", L("DLG"))
print("dialect send:", L("DLS")[:300])
_dl = L("DLG").split("#")
assert _dl[0] == "Hey dere me mon, dis be da best |cff1eff00|Hitem:2589::::::::|h[Linen Cloth]|h|r!", _dl[0]
assert _dl[1] == "Tanks, mon", _dl[1]
assert _dl[2] == "I dinnae ken, wee lad.", _dl[2]
assert _dl[3] == "Zug zug, Aka'magosh.", _dl[3]
assert _dl[4] == "Arr, ahoy matey, th' doubloons be mine", _dl[4]
assert _dl[5] == "What's it gonna cost me for the moolah, pal?", _dl[5]
assert _dl[6] == "", _dl
_dr, _ds = L("DLS").split("|", 1)
assert _dr == "1#0#1#2#true#true#false#dwarf", _dr
_dsl = _ds.split("/")
assert _dsl[0] == "GUILD:nil:Ya be, mon" and _dsl[1] == "WHISPER:Bob:Well met", _dsl
assert len(_dsl[2]) <= 4 + 4 + 255 and _dsl[4] == "SAY:nil:Aye please" and not _dsl[3].endswith(" ") and _dsl[5].startswith("SAY:nil:"), _dsl
assert len(_dsl) == 6, _dsl

# best day to buy (app setting best_day): cheapest weekday over the last 4 weeks
import time  # noqa: E402
_bc = _sqlite3.connect(":memory:")
_bc.executescript(_store.SCHEMA)
_bnow = int(time.mktime((2026, 11, 23, 12, 0, 0, 0, 0, -1)))   # a Monday, local time
for _k in range(21):
    _bt = _bnow - _k * 86400
    _wd = time.localtime(_bt).tm_wday
    _bc.execute("INSERT INTO prices (realm, t, id, min, p25, qty, n, full) VALUES ('R', ?, 7, 80, ?, 50, 5, 1)",
                (_bt, 80 if _wd == 1 else 100))                        # Tuesdays 20% cheaper
    _bc.execute("INSERT INTO prices (realm, t, id, min, p25, qty, n, full) VALUES ('R', ?, 8, 98, 100, 50, 5, 1)", (_bt,))
_bd = _engine.best_days(_bc, "R", now=_bnow + 3600)
print("best day:", _bd, _engine.best_day_text(_bd.get(7)))
assert list(_bd) == [7] and _bd[7][0] == 1 and abs(_bd[7][1] - 0.2) < 1e-9
assert _engine.best_day_text(_bd[7]) == "cheapest on Tuesdays (~20% below usual)"
# fees report (app setting fees_report): AH cut per week and item, deposits lost on expired auctions
_bc.row_factory = _sqlite3.Row
for _u, _t, _e, _id, _q, _p, _dep, _g, _cut, _ch in (
        ("a", _bnow - 2 * 86400, "post", 7, 1, 1000, 50, None, None, "A"),
        ("b", _bnow - 1 * 86400, "invoice", 7, 1, None, None, 1000, 50, "A"),
        ("c", _bnow - 9 * 86400, "post", 8, 1, 500, 200, None, None, "A"),
        ("d", _bnow - 8 * 86400, "expired", 8, 1, None, None, None, None, "A"),
        ("e", _bnow - 3 * 86400, "invoice", 7, 1, None, None, 400, 20, "B"),
        ("f", _bnow - 40 * 86400, "invoice", 7, 1, None, None, 9000, 450, "A")):
    _bc.execute("INSERT INTO events (uniq, realm, t, e, id, name, q, p, dep, gross, cut, char) VALUES (?,'R',?,?,?,?,?,?,?,?,?,?)",
                (_u, _t, _e, _id, f"Item{_id}", _q, _p, _dep, _g, _cut, _ch))
_fr = _engine.fees_report(_bc, "R", _engine.build_ledger(_bc, "R", "A"), "A", now=_bnow)
print("fees:", _fr["cut"], _fr["lost"], [(w["cut"], w["lost"]) for w in _fr["weeks"]], _fr["items"])
assert _fr["cut"] == 50 and _fr["lost"] == 200 and [(w["cut"], w["lost"]) for w in _fr["weeks"]] == [(50, 0), (0, 200), (0, 0), (0, 0)]
assert [(r["name"], r["total"]) for r in _fr["items"]] == [("Item8", 200), ("Item7", 50)], _fr["items"]
assert _engine.fees_report(_bc, "R", _engine.build_ledger(_bc, "R"), now=_bnow)["cut"] == 70
print("falling price:", L("FALLN"))
assert L("FALLN") == "-0.2#nil#nil#-20% in 3 days, sell soon#nil", L("FALLN")
# --- healer helper (switches healHelper, healDispel, healWarnings, healTips)
lua.execute("""
local H = FlipForever.Heal
local s = FlipForeverDB.settings
local old = { UnitClass, UnitExists, UnitHealth, UnitHealthMax, UnitName, UnitIsUnit, UnitPower, UnitPowerMax, KNOWN, UnitDebuff, UnitThreatSituation, UnitGroupRolesAssigned }
UnitClass = function() return "Priest", "PRIEST" end
KNOWN = { "Lesser Heal", "Heal", "Renew", "Greater Heal", "Dispel Magic", "Cure Disease" }
HPS = { player = 90, party1 = 30, party2 = 75 }
UnitExists = function(u) return HPS[u] ~= nil end
UnitHealth = function(u) return HPS[u] or 0 end
UnitHealthMax = function() return 100 end
UnitName = function(u) return ({ player = "Tester", party1 = "Thrall", party2 = "Jaina" })[u] end
UnitIsUnit = function(a, b) return a == b end
MANA = 80
UnitPower = function() return MANA end
UnitPowerMax = function() return 100 end
DEBUFFS = {}
UnitDebuff = function(u, i) local d = DEBUFFS[u] and DEBUFFS[u][i] if d then return d[1], nil, 1, d[2] end end
s.combatHealer = nil
HEAL_NOT_MAGE = tostring(H:IsHealer())
s.combatHealer = true
local sp = H:Spells()
HEAL_SPELLS = table.concat({ sp.small, sp.normal, sp.big, sp.dispel1, sp.dispel2 }, ",")
HEAL_SIZES = table.concat({ H:Size(10, 80), H:Size(40, 80), H:Size(70, 80), H:Size(70, 20) }, ",")
HEAL_LOW = H:Lowest()
HEAL_ADVICE = H:Advice() or ""
MANA = 15
HEAL_ADVICE_LOWMANA = H:Advice() or ""
HEAL_WARN_MANA = H:Warnings() or ""
MANA = 80
UnitGroupRolesAssigned = function(u) return u == "party1" and "TANK" or "NONE" end
HEAL_WARN_TANK = H:Warnings() or ""
UnitGroupRolesAssigned = nil
UnitThreatSituation = function() return 3 end
HEAL_WARN_AGGRO = H:Warnings() or ""
UnitThreatSituation = nil
DEBUFFS = { party2 = { { "Shadow Word: Pain", "Magic" } } }
HEAL_DISPEL = H:DispelAlert() or ""
s.healDispel = false
HEAL_DISPEL_OFF = H:DispelAlert() or ""
s.healDispel = nil
DEBUFFS = {}
-- the rows: secure unit buttons with the click spells
s.combat = true
H:Apply()
local r2 = _G.FlipForeverHealRow2
HEAL_ROW = table.concat({ r2:GetAttribute("unit"), r2:GetAttribute("spell1"), r2:GetAttribute("shift-spell1"), r2:GetAttribute("spell2"), r2:GetAttribute("ctrl-spell1"), r2:GetAttribute("alt-spell1") }, ",")
HEAL_SHOWN = tostring(_G.FlipForeverHealFrame:IsShown())
s.healHelper = false
H:Apply()
HEAL_HIDDEN = tostring(_G.FlipForeverHealFrame:IsShown())
s.healHelper = nil
-- after-fight tips
H:FightStart()
H:OnHealCast(true) H:OnHealCast(true) H:OnHealCast(false)
MANA = 10
HEAL_TIPS = table.concat(H:Tips(), " | ")
MANA = 80
H:FightStart()
H:OnHealCast(false) H:OnHealCast(false) H:OnHealCast(false)
HEAL_IS = tostring(H:IsHeal('Greater Heal')) .. tostring(H:IsHeal('Frostbolt'))
HEAL_TIPS_GOOD = #H:Tips()
s.combat, s.combatHealer = false, nil
H:Apply()
UnitClass, UnitExists, UnitHealth, UnitHealthMax, UnitName, UnitIsUnit, UnitPower, UnitPowerMax, KNOWN, UnitDebuff, UnitThreatSituation, UnitGroupRolesAssigned = table.unpack(old)
""")
print("healer:", L("HEAL_SPELLS"), "|", L("HEAL_SIZES"), "|", L("HEAL_ADVICE"), "|", L("HEAL_ADVICE_LOWMANA"))
print("healer warnings:", L("HEAL_WARN_MANA"), "|", L("HEAL_WARN_TANK"), "|", L("HEAL_WARN_AGGRO"), "|", L("HEAL_DISPEL"))
print("healer row:", L("HEAL_ROW"), "| tips:", L("HEAL_TIPS"))
assert L("HEAL_NOT_MAGE") == "false"
assert L("HEAL_SPELLS") == "Renew,Heal,Greater Heal,Dispel Magic,Cure Disease", L("HEAL_SPELLS")
assert L("HEAL_SIZES") == "small,normal,big,normal"
assert L("HEAL_LOW") == "party1" and "Heal Thrall (30%)" in L("HEAL_ADVICE") and "Shift-click: Greater Heal" in L("HEAL_ADVICE")
assert "Click: Heal" in L("HEAL_ADVICE_LOWMANA")
assert "Low mana (15%)" in L("HEAL_WARN_MANA") and "Tank Thrall at 30%" in L("HEAL_WARN_TANK") and "Fade" in L("HEAL_WARN_AGGRO")
assert "Jaina has Magic (Shadow Word: Pain)" in L("HEAL_DISPEL") and "Ctrl-click: Dispel Magic" in L("HEAL_DISPEL") and L("HEAL_DISPEL_OFF") == ""
assert L("HEAL_ROW") == "party1,Heal,Greater Heal,Renew,Dispel Magic,Cure Disease", L("HEAL_ROW")
assert L("HEAL_SHOWN") == "true" and L("HEAL_HIDDEN") == "false"
assert L("HEAL_IS") == "truefalse"
# this client blocks the combat log for addons (registering it stops the addon): never use it
assert not [f for f in files if "COMBAT_LOG_EVENT" in (ADDON / f.replace("\\", "/")).read_text(encoding="utf-8")], "an addon file registers the combat log"
assert "67% of your heals landed when everyone was above 90% health" in L("HEAL_TIPS") and "cost 70% of your mana" in L("HEAL_TIPS") and L("HEAL_TIPS_GOOD") == 0
# --- relist helper (switch relistHelper): expired auctions back in the bags are posted again
lua.execute("""
local T = FlipForever.Trader
local log = FlipForever:DB().log
local now = time()
local oldBags, oldInfo, oldSlots = BAGS, C_Container.GetContainerItemInfo, C_Container.GetContainerNumSlots
C_Container.GetContainerItemInfo = function(bag, slot) return BAGS[bag] and BAGS[bag][slot] end
C_Container.GetContainerNumSlots = function(bag) return BAGS[bag] and 4 or 0 end
table.insert(log, { e = "post", id = 2589, p = 60, q = 20, t = now - 3000, char = "Tester" })
table.insert(log, { e = "expired", id = 2589, t = now - 1000, char = "Tester" })
table.insert(log, { e = "post", id = 2770, p = 120, q = 5, t = now - 3000, char = "Tester" })
table.insert(log, { e = "expired", id = 2770, t = now - 2000, char = "Tester" })
table.insert(log, { e = "post", id = 2770, p = 110, q = 5, t = now - 500, char = "Tester" })  -- already relisted
table.insert(log, { e = "expired", id = 4306, t = now - 1000, char = "Tester" })             -- not in the bags
table.insert(log, { e = "expired", id = 2592, t = now - 1000, char = "Someone" })            -- another character
BAGS = { [0] = { [1] = { itemID = 2589, stackCount = 20 }, [2] = { itemID = 2770, stackCount = 5 }, [3] = { itemID = 2592, stackCount = 5 } } }
local ex = T:Expired()
RL_EXPIRED = tostring(ex[2589]) .. "," .. tostring(ex[2770]) .. "," .. tostring(ex[4306]) .. "," .. tostring(ex[2592])
local list = T:RelistList()
RL_LIST = #list .. ":" .. (list[1] and (list[1].id .. "/" .. list[1].normal .. "/" .. list[1].ceil) or "")
T:Stop()
T:StartRelist()
RL_MODE = tostring(T.mode) .. ":" .. tostring(T.target and T.target.id)
T:Stop()
FlipForeverDB.settings.relistHelper = false
T:StartRelist()
RL_OFF = tostring(T.mode)
FlipForeverDB.settings.relistHelper = nil
BAGS = {}
T:StartRelist()
RL_EMPTY = tostring(FlipForever.status)
BAGS, C_Container.GetContainerItemInfo, C_Container.GetContainerNumSlots = oldBags, oldInfo, oldSlots
for i = #log, 1, -1 do if log[i].t and log[i].t >= now - 3000 and (log[i].id == 2589 or log[i].id == 2770 or log[i].id == 4306 or log[i].id == 2592) then table.remove(log, i) end end
""")
print("relist:", L("RL_EXPIRED"), "|", L("RL_LIST"), "|", L("RL_MODE"), "|", L("RL_EMPTY"))
assert L("RL_EXPIRED") == "60,nil,false,nil", L("RL_EXPIRED")
assert L("RL_LIST") == "1:2589/60/120", L("RL_LIST")
assert L("RL_MODE") == "sell:2589" and L("RL_OFF") == "nil" and "take them from the mailbox" in L("RL_EMPTY")
# --- group buffs (switch groupBuffs): group members missing a buff you can give, click to buff
lua.execute("""
local G = FlipForever.GroupBuffs
local s = FlipForeverDB.settings
local old = { UnitClass, UnitExists, UnitName, UnitIsUnit, KNOWN, UnitBuff, IsInRaid }
local CLS = { player = "PRIEST", party1 = "WARRIOR", party2 = "MAGE", party3 = "ROGUE" }
UnitClass = function(u) return CLS[u], CLS[u] end
UnitExists = function(u) return CLS[u] ~= nil end
UnitName = function(u) return ({ party1 = "Thrall", party2 = "Jaina", party3 = "Valeera" })[u] end
UnitIsUnit = function(a, b) return a == b end
IsInRaid = function() return false end
UB = { party1 = {}, party2 = { "Prayer of Fortitude" }, party3 = { "Power Word: Fortitude" } }
UnitBuff = function(u, i) return UB[u] and UB[u][i] end
KNOWN = { "Power Word: Fortitude" }
local m = G:Missing()
GB_PRIEST = #m .. ":" .. (m[1] and (m[1].unit .. "/" .. m[1].spell) or "")
G:Apply()
local r1 = _G.FlipForeverBuffRow1
GB_ROW = tostring(r1:GetAttribute("type1")) .. "," .. tostring(r1:GetAttribute("spell1")) .. "," .. tostring(r1:GetAttribute("unit"))
GB_SHOWN = tostring(_G.FlipForeverBuffFrame:IsShown())
-- mage: no Intellect for warriors and rogues
CLS.player = "MAGE"
KNOWN = { "Arcane Intellect" }
UB.party2 = {}
m = G:Missing()
GB_MAGE = #m .. ":" .. (m[1] and m[1].unit or "")
-- paladin: Wisdom for mana users, Might for warriors and rogues, any Blessing counts
CLS.player = "PALADIN"
KNOWN = { "Blessing of Might", "Blessing of Wisdom" }
UB = { party1 = {}, party2 = {}, party3 = { "Blessing of Kings" } }
m = G:Missing()
local parts = {}
for _, e in ipairs(m) do parts[#parts + 1] = e.unit .. "/" .. e.spell end
GB_PALA = table.concat(parts, ",")
-- everyone buffed: the list hides; switch off: nothing
UB = { party1 = { "Blessing of Might" }, party2 = { "Blessing of Wisdom" }, party3 = { "Blessing of Kings" } }
G:Apply()
GB_DONE = tostring(_G.FlipForeverBuffFrame:IsShown())
UB = { party1 = {}, party2 = {}, party3 = {} }
s.groupBuffs = false
GB_OFF = #G:Missing()
s.groupBuffs = nil
-- hidden auras: that player is left out
UnitBuff = function() error("Auras cannot be accessed when secret") end
GB_SECRET = #G:Missing()
G:Apply()
UnitClass, UnitExists, UnitName, UnitIsUnit, KNOWN, UnitBuff, IsInRaid = table.unpack(old)
""")
print("group buffs:", L("GB_PRIEST"), "|", L("GB_ROW"), "|", L("GB_MAGE"), "|", L("GB_PALA"))
assert L("GB_PRIEST") == "1:party1/Power Word: Fortitude", L("GB_PRIEST")
assert L("GB_ROW") == "spell,Power Word: Fortitude,party1" and L("GB_SHOWN") == "true", L("GB_ROW")
assert L("GB_MAGE") == "1:party2", L("GB_MAGE")
assert L("GB_PALA") == "party1/Blessing of Might,party2/Blessing of Wisdom", L("GB_PALA")
assert L("GB_DONE") == "false" and L("GB_OFF") == 0 and L("GB_SECRET") == 0
# --- resurrect helper (switch resurrectHelper): dead group members, click to resurrect
lua.execute("""
local R = FlipForever.Resurrect
local s = FlipForeverDB.settings
local old = { UnitClass, UnitExists, UnitName, UnitIsUnit, KNOWN, UnitIsDeadOrGhost, UnitIsGhost, UnitHasIncomingResurrection, IsInRaid }
UnitClass = function() return "Priest", "PRIEST" end
local DEAD = { party1 = true, party2 = true, party3 = true }
UnitExists = function(u) return u == "player" or u == "party1" or u == "party2" or u == "party3" or u == "party4" end
UnitName = function(u) return ({ party1 = "Thrall", party2 = "Jaina", party3 = "Anduin", party4 = "Valeera" })[u] end
UnitIsUnit = function(a, b) return a == b end
UnitIsDeadOrGhost = function(u) return DEAD[u] or false end
UnitIsGhost = function(u) return u == "party2" end
UnitHasIncomingResurrection = function(u) return u == "party3" end
IsInRaid = function() return false end
KNOWN = {}
RS_UNKNOWN = #R:Dead()
KNOWN = { "Resurrection" }
local d = R:Dead()
local parts = {}
for _, e in ipairs(d) do parts[#parts + 1] = e.unit end
RS_ORDER = table.concat(parts, ",")
RS_LABEL = R:Label(d[2]) .. "|" .. R:Label(d[3])
R:Apply()
local r1 = _G.FlipForeverResRow1
RS_ROW = tostring(r1:GetAttribute("type1")) .. "," .. tostring(r1:GetAttribute("spell1")) .. "," .. tostring(r1:GetAttribute("unit"))
RS_SHOWN = tostring(_G.FlipForeverResFrame:IsShown())
DEAD.player = true
RS_SELFDEAD = #R:Dead()
DEAD = {}
R:Apply()
RS_HIDDEN = tostring(_G.FlipForeverResFrame:IsShown())
DEAD = { party1 = true }
s.resurrectHelper = false
RS_OFF = #R:Dead()
s.resurrectHelper = nil
UnitClass, UnitExists, UnitName, UnitIsUnit, KNOWN, UnitIsDeadOrGhost, UnitIsGhost, UnitHasIncomingResurrection, IsInRaid = table.unpack(old)
""")
print("resurrect:", L("RS_ORDER"), "|", L("RS_LABEL"), "|", L("RS_ROW"))
assert L("RS_UNKNOWN") == 0 and L("RS_ORDER") == "party1,party2,party3", L("RS_ORDER")
assert "(released - at their body)" in L("RS_LABEL") and "(being resurrected)" in L("RS_LABEL")
assert L("RS_ROW") == "spell,Resurrection,party1" and L("RS_SHOWN") == "true" and L("RS_HIDDEN") == "false"
assert L("RS_SELFDEAD") == 0 and L("RS_OFF") == 0
# --- durability alert (switch durabilityAlert): warn below 20%, arrow to a visited repair merchant
lua.execute("""
local D = FlipForever.Durability
local A = FlipForever.Arrow
local s = FlipForeverDB.settings
local old = { GetInventoryItemDurability, CanMerchantRepair, UnitName, A.PlayerPos, A.manual }
DUR = { [1] = { 50, 100 }, [5] = { 15, 100 } }
GetInventoryItemDurability = function(slot) local d = DUR[slot] if d then return d[1], d[2] end end
POS = { 1429, 0.40, 0.60 }
A.PlayerPos = function() return POS[1], POS[2], POS[3] end
FlipForeverDB.repairers = nil
A.manual = nil
DU_NONE = D:Check() or ""
D.warned = false
-- visit two repair merchants on this map and one elsewhere
CanMerchantRepair = function() return true end
UnitName = function() return "Smith A" end
POS = { 1429, 0.10, 0.10 } D:OnMerchant()
UnitName = function() return "Smith B" end
POS = { 1429, 0.45, 0.62 } D:OnMerchant()
UnitName = function() return "Smith C" end
POS = { 1411, 0.40, 0.60 } D:OnMerchant()
CanMerchantRepair = function() return false end
UnitName = function() return "Not a smith" end
D:OnMerchant()
local n = 0 for _ in pairs(FlipForeverDB.repairers) do n = n + 1 end
DU_PLACES = n
POS = { 1429, 0.40, 0.60 }
DU_LOW = D:Lowest()
DU_MSG = D:Check() or ""
DU_ARROW = tostring(A.manual and A.manual.label) .. "," .. tostring(A.manual and A.manual.x)
DU_AGAIN = D:Check() or ""
DUR[5] = { 0, 100 }
DU_BROKEN = D:Check() or ""
-- repaired: the next drop warns again; at the merchant the repair arrow is dropped
CanMerchantRepair = function() return true end
D:OnMerchant()
DU_CLEARED = tostring(A.manual)
DUR = { [1] = { 100, 100 }, [5] = { 100, 100 } }
DU_OK = D:Check() or ""
DUR[5] = { 10, 100 }
s.durabilityAlert = false
DU_OFF = D:Check() or ""
s.durabilityAlert = nil
DU_REWARN = (D:Check() or ""):find("10%%") and "yes" or "no"
GetInventoryItemDurability, CanMerchantRepair, UnitName, A.PlayerPos, A.manual = table.unpack(old, 1, 5)
FlipForeverDB.repairers = nil
D.warned, D.broken = false, false
""")
print("durability:", L("DU_LOW"), "|", L("DU_MSG"), "|", L("DU_ARROW"), "|", L("DU_BROKEN"))
assert "No repair merchant you have visited" in L("DU_NONE") and L("DU_PLACES") == 3
assert L("DU_LOW") == 15 and "down to 15% durability" in L("DU_MSG") and "Smith B" in L("DU_MSG"), L("DU_MSG")
assert L("DU_ARROW") == "Repair: Smith B,0.45" and L("DU_AGAIN") == "" and "broken" in L("DU_BROKEN")
assert L("DU_CLEARED") == "nil" and L("DU_OK") == "" and L("DU_OFF") == "" and L("DU_REWARN") == "yes"
# --- fishing log (switch fishingLog): catches per zone, value, best place for the skill
lua.execute("""
local F = FlipForever.Fishing
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { IsFishingLoot, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, GetRealZoneText, GetNumSkillLines, GetSkillLineInfo, FF.PriceOf, GetItemInfo }
FF:DB().fishing = nil
ZONE = "Stranglethorn Vale"
GetRealZoneText = function() return ZONE end
LOOT = { { 6362, 1 } }
IsFishingLoot = function() return true end
GetNumLootItems = function() return #LOOT end
GetLootSlotLink = function(i) return "|cffffffff|Hitem:" .. LOOT[i][1] .. "::::|h[x]|h|r" end
GetLootSlotInfo = function(i) return nil, "x", LOOT[i][2] end
FF.PriceOf = function(_, id) return ({ [6362] = 100, [13422] = 500 })[id] end
GetItemInfo = function(id) return ({ [6362] = "Raw Rockscale Cod", [13422] = "Stonescale Eel" })[id] end
for i = 1, 4 do F:OnLoot() end
LOOT = { { 13422, 2 } }
F:OnLoot()
IsFishingLoot = function() return false end
F:OnLoot()                -- not fishing: not counted
local z = FF:DB().fishing[ZONE]
local total, per = F:Value(z)
FI_ZONE = z.n .. ":" .. total .. ":" .. per
GetNumSkillLines = function() return 2 end
GetSkillLineInfo = function(i) if i == 1 then return "Professions", true end return "Fishing", nil, nil, 180 end
FI_SKILL = F:Skill()
FI_LINES = table.concat(F:Lines(), " | ")
-- STV needs 225: with 180 the best logged zone is not used, the 150 zones are named
FI_SPOT = F:BestSpot(180)
FI_SPOT2 = F:BestSpot(240)
FI_NONE = F:BestSpot(nil)
ZONE = "Durotar"
FI_EMPTY = F:Lines()[1]
s.fishingLog = false
IsFishingLoot = function() return true end
F:OnLoot()
FI_OFF = tostring(FF:DB().fishing["Durotar"])
s.fishingLog = nil
FF:DB().fishing = nil
IsFishingLoot, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, GetRealZoneText, GetNumSkillLines, GetSkillLineInfo, FF.PriceOf, GetItemInfo = table.unpack(old, 1, 9)
""")
print("fishing:", L("FI_ZONE"), "|", L("FI_LINES"), "|", L("FI_SPOT"), "|", L("FI_SPOT2"))
assert L("FI_ZONE") == "5:1400:280" and L("FI_SKILL") == 180, L("FI_ZONE")
assert "Stranglethorn Vale: 5 catches" in L("FI_LINES") and "Stonescale Eel x2" in L("FI_LINES") and "Your best zones per catch: Stranglethorn Vale" in L("FI_LINES")
assert "Redridge Mountains" in L("FI_SPOT") and "Stranglethorn Vale" in L("FI_SPOT2") and "per catch" in L("FI_SPOT2")
assert "Learn Fishing" in L("FI_NONE") and "No fish caught in Durotar" in L("FI_EMPTY") and L("FI_OFF") == "nil"
# --- mob value (switch mobValue): average loot value per enemy in its tooltip
lua.execute("""
local M = FlipForever.MobValue
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { IsFishingLoot, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, GetLootSourceInfo, UnitExists, UnitName, UnitGUID, UnitIsPlayer, GetMoney, FF.PriceOf, GetItemInfo }
FF:DB().mobs = nil
M.seen = {}
IsFishingLoot = function() return false end
LOOT = { { 2589, 2 }, { 4865, 1 } }
GetNumLootItems = function() return #LOOT end
GetLootSlotLink = function(i) return "|Hitem:" .. LOOT[i][1] .. "::|h[x]|h" end
GetLootSlotInfo = function(i) return nil, "x", LOOT[i][2] end
FF.PriceOf = function(_, id) return ({ [2589] = 30 })[id] end
GetItemInfo = function(id) if id == 4865 then return "Ruined Pelt", nil, 0, nil, nil, nil, nil, nil, nil, nil, 5 end end
MONEY = 1000
GetMoney = function() return MONEY end
UnitExists = function(u) return u == "target" or u == "mouseover" end
UnitName = function() return "Defias Thug" end
UnitIsPlayer = function() return false end
for k = 1, 3 do
  local guid = "Creature-0-1-2-3-38-" .. k
  GetLootSourceInfo = function() return guid end
  M:OnLootOpened()
  MONEY = MONEY + 40
  M:OnLootClosed()
end
-- the same corpse again: not counted twice
M:OnLootOpened()
M:OnLootClosed()
local e = FF:DB().mobs[38]
MV_LOG = e.n .. ":" .. e.v
MV_AVG = M:Average(38)
UnitGUID = function() return "Creature-0-1-2-3-38-99" end
MV_LINE = M:Line("mouseover") or ""
UnitGUID = function() return "Creature-0-1-2-3-40-1" end
MV_UNKNOWN = M:Line("mouseover") or ""
UnitGUID = function() return "Player-1-0ABC" end
UnitIsPlayer = function() return true end
MV_PLAYER = M:Line("mouseover") or ""
MV_NPCID = tostring(M:NpcID("Creature-0-4170-0-12-1234-000ABC")) .. "," .. tostring(M:NpcID("Player-1-0ABC"))
UnitIsPlayer = function() return false end
UnitGUID = function() return "Creature-0-1-2-3-38-99" end
s.mobValue = false
MV_OFF = M:Line("mouseover") or ""
s.mobValue = nil
FF:DB().mobs = nil
M.seen = {}
IsFishingLoot, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, GetLootSourceInfo, UnitExists, UnitName, UnitGUID, UnitIsPlayer, GetMoney, FF.PriceOf, GetItemInfo = table.unpack(old, 1, 12)
""")
print("mob value:", L("MV_LOG"), "|", L("MV_AVG"), "|", L("MV_LINE"))
assert L("MV_LOG") == "3:315" and L("MV_AVG") == 105, L("MV_LOG")
assert "Drops for you:" in L("MV_LINE") and "(3 kills)" in L("MV_LINE") and L("MV_UNKNOWN") == "" and L("MV_PLAYER") == ""
assert L("MV_NPCID") == "1234,nil" and L("MV_OFF") == ""
# --- loot roll values (switch lootRollValues): value and upgrade on Need/Greed rolls
lua.execute("""
local R = FlipForever.LootRoll
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetLootRollItemLink, FF.PriceOf, FF.VendorPrice, FF.Tooltip.Upgrade, _G.GroupLootFrame1 }
FF.PriceOf = function(_, id) return ({ [1001] = 12000 })[id] end
FF.VendorPrice = function(_, id) return ({ [1002] = 350 })[id] end
FF.Tooltip.Upgrade = function(_, id) if id == 1001 then return { "  upgrade for you", "+12% Chest" } end end
LR_A = R:Text(1001)
LR_B = R:Text(1002)
LR_C = R:Text(1003)
GetLootRollItemLink = function(id) return "|Hitem:" .. (1000 + id) .. "::|h[x]|h" end
local f = CreateFrame("Frame", "GroupLootFrame1")
f.rollID = 1
LR_FRAME = R:OnRoll(1) or ""
LR_HAS = tostring(R.labels[f] ~= nil)
s.lootRollValues = false
LR_OFF = tostring(R:OnRoll(1))
s.lootRollValues = nil
GetLootRollItemLink, FF.PriceOf, FF.VendorPrice, FF.Tooltip.Upgrade, _G.GroupLootFrame1 = table.unpack(old, 1, 5)
""")
print("loot roll:", L("LR_A"), "|", L("LR_B"), "|", L("LR_C"))
assert "(auction)" in L("LR_A") and "Upgrade for you" in L("LR_A") and "+12% Chest" in L("LR_A")
assert "(vendor)" in L("LR_B") and "not an upgrade" in L("LR_B") and "No price known" in L("LR_C")
assert L("LR_FRAME") == L("LR_A") and L("LR_HAS") == "true" and L("LR_OFF") == "nil"
# --- quest reward picker (switch questRewardPicker): marks the upgrade and the best value
lua.execute("""
local Q = FlipForever.QuestReward
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetNumQuestChoices, GetQuestItemLink, GetQuestItemInfo, FF.PriceOf, FF.VendorPrice, FF.Tooltip.Upgrade, _G.QuestRewardItem1, _G.QuestRewardItem2, _G.QuestRewardItem3 }
FF.PriceOf = function(_, id) return ({ [2001] = 5000 })[id] end
FF.VendorPrice = function(_, id) return ({ [2002] = 900, [2003] = 400 })[id] end
FF.Tooltip.Upgrade = function(_, id) if id == 2002 then return { "x", "+4% Legs" } elseif id == 2003 then return { "x", "+9.5% Legs" } end end
local up, val = Q:Pick({ { id = 2001, count = 1 }, { id = 2002, count = 1 }, { id = 2003, count = 1 } })
QR_PICK = tostring(up) .. "," .. tostring(val)
GetNumQuestChoices = function() return 3 end
GetQuestItemLink = function(_, i) return "|Hitem:" .. (2000 + i) .. "::|h[x]|h" end
GetQuestItemInfo = function() return "x", nil, 1 end
local f1 = CreateFrame("Button", "QuestRewardItem1")
local f3 = CreateFrame("Button", "QuestRewardItem3")
local a, b = Q:OnComplete()
QR_DONE = tostring(a) .. "," .. tostring(b)
QR_MARKS = tostring(Q.labels[f1] ~= nil) .. "," .. tostring(Q.labels[f3] ~= nil)
GetNumQuestChoices = function() return 1 end
QR_ONE = tostring(Q:OnComplete())
GetNumQuestChoices = function() return 3 end
s.questRewardPicker = false
QR_OFF = tostring(Q:OnComplete())
s.questRewardPicker = nil
GetNumQuestChoices, GetQuestItemLink, GetQuestItemInfo, FF.PriceOf, FF.VendorPrice, FF.Tooltip.Upgrade, _G.QuestRewardItem1, _G.QuestRewardItem2, _G.QuestRewardItem3 = table.unpack(old, 1, 9)
""")
print("quest reward:", L("QR_PICK"), L("QR_DONE"), L("QR_MARKS"))
assert L("QR_PICK") == "3,1" and L("QR_DONE") == "3,1" and L("QR_MARKS") == "true,true"
assert L("QR_ONE") == "nil" and L("QR_OFF") == "nil"
# --- reagent and ammo alert (switch reagentAlert): low ammo and reagents, merchant reminder
lua.execute("""
local A = FlipForever.Reagents
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitClass, GetInventoryItemID, GetInventoryItemCount, GetItemCount, GetMerchantNumItems, GetMerchantItemLink, GetItemInfo }
local bag = { [17030] = 4 }
UnitClass = function() return "Shaman", "SHAMAN" end
GetInventoryItemID = function(_, slot) if slot == 0 then return 2512 end end
GetInventoryItemCount = function() return 150 end
GetItemCount = function(id) return bag[id] or 0 end
GetItemInfo = function(id) return ({ [2512] = "Rough Arrow", [17030] = "Ankh" })[id] end
A.warned = {}
RA_FIRST = A:Check() or ""
RA_AGAIN = tostring(A:Check())
bag[17030] = 1
RA_ANKH = A:Check() or ""
GetMerchantNumItems = function() return 2 end
GetMerchantItemLink = function(i) return ({ "|Hitem:17030::|h[Ankh]|h", "|Hitem:4540::|h[Bread]|h" })[i] end
RA_SHOP = A:AtMerchant() or ""
GetInventoryItemCount = function() return 900 end
GetItemCount = function() return 0 end
UnitClass = function() return "Priest", "PRIEST" end
RA_NEW = tostring(A:Check())
s.reagentAlert = false
RA_OFF = tostring(A:Check()) .. "," .. tostring(A:AtMerchant())
s.reagentAlert = nil
UnitClass, GetInventoryItemID, GetInventoryItemCount, GetItemCount, GetMerchantNumItems, GetMerchantItemLink, GetItemInfo = table.unpack(old, 1, 7)
""")
print("reagents:", L("RA_FIRST"), "|", L("RA_ANKH"), "|", L("RA_SHOP"))
assert "Rough Arrow (150 left)" in L("RA_FIRST") and "Ankh" not in L("RA_FIRST") and L("RA_AGAIN") == "nil"
assert "Ankh (1 left)" in L("RA_ANKH") and "Rough Arrow" not in L("RA_ANKH")
assert "[Ankh]" in L("RA_SHOP") and "Bread" not in L("RA_SHOP")
assert L("RA_NEW") == "nil" and L("RA_OFF") == "nil,nil"
# --- food and water helper (switch foodHelper): best food/water for your level, low warning, merchant
lua.execute("""
local F = FlipForever.Food
local s = FlipForeverDB.settings
local old = { UnitLevel, GetItemCount, UnitPowerType, UnitPowerMax, UnitPower, UnitHealth, UnitHealthMax, InCombatLockdown, GetMerchantNumItems, GetMerchantItemLink }
local bag = { [4540] = 3, [4541] = 2, [1113] = 4, [1179] = 10, [8952] = 5 }
UnitLevel = function() return 12 end
GetItemCount = function(id) return bag[id] or 0 end
UnitPowerType = function() return 0 end
UnitPowerMax = function() return 500 end
UnitPower = function() return 100 end
UnitHealth = function() return 900 end
UnitHealthMax = function() return 1000 end
InCombatLockdown = function() return false end
local food, fn = F:Best(F.FOOD)
local water, wn = F:Best(F.WATER)
FO_BEST = food .. ":" .. fn .. "," .. water .. ":" .. wn
local a, b = F:Offer()
FO_OFFER = tostring(a) .. "," .. tostring(b) .. "," .. tostring(FlipForeverFooddrink and FlipForeverFooddrink:GetAttribute("type"))
F.warned = {}
FO_LOW = tostring(F:CheckLow())
bag = { [4540] = 2 }
FO_LOW2 = F:CheckLow() or ""
FO_LOW3 = tostring(F:CheckLow())
GetMerchantNumItems = function() return 3 end
GetMerchantItemLink = function(i) return ({ "|Hitem:4541::|h[Freshly Baked Bread]|h", "|Hitem:1179::|h[Ice Cold Milk]|h", "|Hitem:4542::|h[Moist Cornbread]|h" })[i] end
FO_SHOP = F:AtMerchant() or ""
s.foodHelper = false
FO_OFF = tostring(F:Offer()) .. "," .. tostring(F:CheckLow()) .. "," .. tostring(F:AtMerchant())
s.foodHelper = nil
UnitLevel, GetItemCount, UnitPowerType, UnitPowerMax, UnitPower, UnitHealth, UnitHealthMax, InCombatLockdown, GetMerchantNumItems, GetMerchantItemLink = table.unpack(old, 1, 10)
""")
print("food:", L("FO_BEST"), "|", L("FO_OFFER"), "|", L("FO_LOW2"), "|", L("FO_SHOP"))
assert L("FO_BEST") == "1113:9,1179:10", L("FO_BEST")
assert L("FO_OFFER") == "nil,1179,item" and L("FO_LOW") == "nil"
assert "food (2 left)" in L("FO_LOW2") and "water (0 left)" in L("FO_LOW2") and L("FO_LOW3") == "nil"
assert "Freshly Baked Bread" in L("FO_SHOP") and "Ice Cold Milk" in L("FO_SHOP") and "Cornbread" not in L("FO_SHOP")
assert L("FO_OFF") == "nil,nil,nil"
# --- rested XP tracker (switch restedXP; app setting rested_xp)
lua.execute("""
local R = FlipForever.Rested
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitLevel, UnitXPMax, GetXPExhaustion, IsResting, UnitName }
UnitLevel = function() return 20 end
UnitXPMax = function() return 10000 end
GetXPExhaustion = function() return 5000 end
IsResting = function() return true end
UnitName = function() return "Restalt" end
local e = R:Save()
RS_SAVE = e.xp .. "," .. e.max .. "," .. tostring(e.resting)
local share, full = R:Now(e, e.t + 8 * 3600)
RS_NOW = string.format("%.2f,%d", share, full)
local cs = FF:DB().chars
cs.Maxed = { rested = { xp = 0, max = 1, level = 60, t = e.t } }
cs.Fullalt = { rested = { xp = 15000, max = 10000, level = 30, resting = false, t = e.t } }
local list = R:List(e.t)
RS_LIST = #list .. ":" .. list[1].char .. ":" .. list[2].char
RS_LINE = R:Line()
s.restedXP = false
RS_OFF = tostring(R:Save()) .. "," .. R:Line()
s.restedXP = nil
cs.Maxed, cs.Fullalt, cs.Restalt = nil, nil, nil
UnitLevel, UnitXPMax, GetXPExhaustion, IsResting, UnitName = table.unpack(old, 1, 5)
""")
print("rested:", L("RS_SAVE"), L("RS_NOW"), L("RS_LIST"), "|", L("RS_LINE"))
assert L("RS_SAVE") == "5000,10000,true" and L("RS_NOW") == "0.55,547200", L("RS_NOW")
assert L("RS_LIST") == "2:Fullalt:Restalt" and "Fullalt 150% (full)" in L("RS_LINE") and "Restalt 50%" in L("RS_LINE")
assert L("RS_OFF") == "nil,"
_rc = _sqlite3.connect(":memory:")
_rc.executescript(_store.SCHEMA)
_engine.set_param(_rc, "R", "chars", {"A": {"level": 20, "rested": {"xp": 5000.0, "max": 10000.0, "level": 20, "resting": True, "t": 1000}},
                                      "B": {"level": 60, "rested": {"xp": 0.0, "max": 1.0, "level": 60, "resting": False, "t": 1000}},
                                      "C": {"level": 10, "rested": {"xp": 0.0, "max": 2000.0, "level": 10, "resting": False, "t": 1000}},
                                      "D": {"level": 5}})
_rx = _engine.rested_xp(_rc, now=1000 + 8 * 3600)
print("rested app:", _rx)
assert [r["char"] for r in _rx] == ["A", "C"], _rx
assert round(_rx[0]["share"], 3) == 0.55 and round(_rx[1]["share"], 4) == 0.0125, _rx
assert round(_rx[0]["full"] - (1000 + 8 * 3600)) == 547200, _rx
# --- weapon skill tracker (switch weaponSkill): worn weapon skills behind, weapons still to learn
lua.execute("""
local W = FlipForever.WeaponSkill
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitClass, IsSpellKnown, GetSpellInfo, GetNumSkillLines, GetSkillLineInfo, GetInventoryItemID, GetItemInfoInstant, UnitFactionGroup, UnitLevel, UnitName }
local spells = { [1180] = "Daggers", [201] = "One-Handed Swords", [227] = "Staves" }
UnitClass = function() return "Mage", "MAGE" end
IsSpellKnown = function(id) return id == 1180 or id == 227 end
GetSpellInfo = function(id) return spells[id] end
local lines = { { "Weapon Skills", true }, { "Daggers", false, nil, 120 , nil, nil, 150 }, { "Staves", false, nil, 100, nil, nil, 150 } }
GetNumSkillLines = function() return #lines end
GetSkillLineInfo = function(i) return table.unpack(lines[i], 1, 7) end
GetInventoryItemID = function(_, slot) if slot == 16 then return 3001 end end
GetItemInfoInstant = function(id) if id == 3001 then return id, nil, nil, nil, nil, 2, 10 end end
UnitFactionGroup = function() return "Horde" end
UnitLevel = function() return 30 end
UnitName = function() return "Wpnmage" end
local b = W:Behind()
WS_BEHIND = #b .. ":" .. (b[1] and (b[1].name .. b[1].rank) or "")
local k, m = W:Learnable()
WS_LEARN = table.concat(k, ",") .. "|" .. table.concat(m, ",")
W.warned = {}
FF.Advisor:CharStore().weaponTip = nil
WS_CHECK = W:Check(true) or ""
WS_AGAIN = tostring(W:Check(true))
s.weaponSkill = false
WS_OFF = tostring(W:Check(true))
s.weaponSkill = nil
FF.Advisor:CharStore().weaponTip = nil
FF:DB().chars.Wpnmage = nil
UnitClass, IsSpellKnown, GetSpellInfo, GetNumSkillLines, GetSkillLineInfo, GetInventoryItemID, GetItemInfoInstant, UnitFactionGroup, UnitLevel, UnitName = table.unpack(old, 1, 10)
""")
print("weapon skill:", L("WS_BEHIND"), "|", L("WS_LEARN"), "|", L("WS_CHECK"))
assert L("WS_BEHIND") == "1:Staves100", L("WS_BEHIND")   # daggers are behind too, but not worn
assert L("WS_LEARN") == "sword1|Archibald (Undercity)", L("WS_LEARN")
assert "Staves 100/150" in L("WS_CHECK") and "One-Handed Swords" in L("WS_CHECK") and L("WS_AGAIN") == "nil" and L("WS_OFF") == "nil"
# --- mail expiry warning (switch mailExpiry; app setting mail_expiry)
lua.execute("""
local M = FlipForever.MailExpiry
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetInboxNumItems, GetInboxHeaderInfo, UnitName }
local mail = {
  { nil, nil, "Trader", "Sold", 0, 0, 1.5, 2, true, false },
  { nil, nil, "Alix", "Hi", 0, 0, 0.5, 0, true, false },            -- no items or gold: skipped
  { nil, nil, "Bank", "Back", 5000, 0, 10, 0, true, false },        -- runs out later
  { nil, nil, "Mom", "Back", 0, 0, 0.25, 1, true, true },           -- returned once: deleted
}
UnitName = function() return "Mailalt" end
GetInboxNumItems = function() return #mail end
GetInboxHeaderInfo = function(i) return table.unpack(mail[i], 1, 10) end
local list = M:Read()
MX_READ = #list
local soon = M:Soon()
MX_SOON = #soon .. ":" .. soon[1].from .. ":" .. tostring(soon[1].deleted) .. ":" .. soon[2].from
MX_WARN = M:Warn() or ""
s.mailExpiry = false
MX_OFF = tostring(M:Read()) .. "," .. tostring(M:Warn())
s.mailExpiry = nil
FF:DB().chars.Mailalt = nil
GetInboxNumItems, GetInboxHeaderInfo, UnitName = table.unpack(old, 1, 3)
""")
print("mail expiry:", L("MX_READ"), L("MX_SOON"), "|", L("MX_WARN"))
assert L("MX_READ") == 3 and L("MX_SOON") == "2:Mom:true:Trader", L("MX_SOON")
assert "Mailalt: 1 items from Mom (deleted in 6 h)" in L("MX_WARN") and "returned in 2 days" in L("MX_WARN") and L("MX_OFF") == "nil,nil"
_mc = _sqlite3.connect(":memory:")
_mc.executescript(_store.SCHEMA)
_engine.set_param(_mc, "R", "chars", {"A": {"mail": [{"exp": 1000 + 3600, "from": "X", "items": 2, "money": 0, "returned": False},
                                                     {"exp": 1000 + 5 * 86400, "from": "Y", "items": 1, "money": 0, "returned": False},
                                                     {"exp": 500, "from": "Z", "items": 1, "money": 0, "returned": True}]},
                                      "B": {"mail": [{"exp": 1000 + 600, "from": "W", "items": 0, "money": 900, "returned": True}]}})
_mx = _engine.mail_expiry(_mc, now=1000)
print("mail expiry app:", _mx)
assert [(r["char"], r["from"], r["deleted"]) for r in _mx] == [("B", "W", True), ("A", "X", False)], _mx
# --- dungeon and raid consumables (switch consumables): list per build, missing ones to the shopping list
lua.execute("""
local C = FlipForever.Consumables
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitLevel, GetItemCount, FF.PriceOf, C.Kind, FF.Plan, UnitName }
UnitLevel = function() return 60 end
UnitName = function() return "Consalt" end
local bag = { [13446] = 7, [13444] = 1 }
GetItemCount = function(id) return bag[id] or 0 end
FF.PriceOf = function(_, id) return ({ [13446] = 3000, [13444] = 5000, [13454] = 20000, [13512] = 0 })[id] end
C.Kind = function() return "caster", "MAGE" end
local n, top, raid = C:Place("molten")
CS_PLACE = n .. ":" .. top .. ":" .. tostring(raid)
local list = C:List(top, raid)
local ids = {}
for _, e in ipairs(list) do ids[#ids + 1] = e.id .. "x" .. e.want end
CS_LIST = table.concat(ids, ",")
local _, lines, shop = C:Command("molten core")
CS_SHOP = #shop .. ":" .. shop[1].id .. ":" .. shop[1].qty
local plan = { buy = { { id = 13444, qty = 1, max = 1 } } }
FF.Plan = function() return plan end
bag[13444] = 3
CS_ADD = C:AddToPlan() .. ":" .. #plan.buy
C.Kind = function() return "physical", "ROGUE" end
local l2 = C:List(60, false)
local i2 = {}
for _, e in ipairs(l2) do i2[#i2 + 1] = e.id end
CS_ROGUE = table.concat(i2, ",")
CS_NONE = tostring(C:Place("nowhere"))
s.consumables = false
CS_OFF = tostring(C:Command("molten")) .. "," .. C:AddToPlan() .. ":" .. #plan.buy
s.consumables = nil
FF:DB().chars.Consalt = nil
UnitLevel, GetItemCount, FF.PriceOf, C.Kind, FF.Plan, UnitName = table.unpack(old, 1, 6)
""")
print("consumables:", L("CS_PLACE"), "|", L("CS_LIST"), "|", L("CS_SHOP"), "|", L("CS_ADD"), "|", L("CS_ROGUE"))
assert L("CS_PLACE") == "Molten Core:60:true" and L("CS_LIST") == "13446x10,13444x10,13454x4,13512x1,18254x10,10308x2", L("CS_LIST")
assert L("CS_SHOP") == "3:13446:3", L("CS_SHOP")          # flask, food and scroll have no price: listed, not bought
assert L("CS_ADD") == "2:3", L("CS_ADD")                    # mana potion already on the list
assert L("CS_ROGUE") == "13446,13452,20452,10309" and L("CS_NONE") == "nil" and L("CS_OFF") == "nil,0:1", L("CS_OFF")
# --- reputation tracker (switch reputationTracker; app setting reputation)
lua.execute("""
local R = FlipForever.Reputation
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetNumFactions, GetFactionInfo }
local facs = {
  { "Alliance", nil, 0, 0, 0, 0, false, false, true, false, false, false, false, nil },
  { "Argent Dawn", nil, 5, 3000, 9000, 7500, false, false, false, false, false, false, false, 529 },
  { "Stormwind", nil, 8, 42000, 42999, 42999, false, false, false, false, false, false, false, 72 },
  { "Timbermaw Hold", nil, 4, 0, 3000, 600, false, false, false, false, false, false, false, nil },
}
GetNumFactions = function() return #facs end
GetFactionInfo = function(i) return table.unpack(facs[i], 1, 14) end
local e = R:Save()
RP_SAVE = #e.list .. ":" .. e.list[1].f .. ":" .. e.list[1].v .. "/" .. e.list[1].m
local open = R:Open(e.list)
RP_OPEN = #open .. ":" .. open[1].f .. ":" .. open[2].f
RP_WAYS = tostring(R:Ways(open[2])) .. "|" .. tostring(R:Ways({ f = "Nobody" }))
RP_LINE = R:Line()
local lines = {}
local oldPrint = FF.Print
FF.Print = function(_, t) lines[#lines + 1] = t end
R:Command()
FF.Print = oldPrint
RP_CMD = table.concat(lines, "\\n")
s.reputationTracker = false
RP_OFF = tostring(R:Save()) .. "," .. R:Line()
s.reputationTracker = nil
FF.Advisor:CharStore().reps = nil
GetNumFactions, GetFactionInfo = old[1], old[2]
""")
print("reputation:", L("RP_SAVE"), "|", L("RP_OPEN"), "|", L("RP_LINE"))
assert L("RP_SAVE") == "3:Argent Dawn:4500/6000", L("RP_SAVE")
assert L("RP_OPEN") == "2:Argent Dawn:Timbermaw Hold", L("RP_OPEN")
assert "furbolgs" in L("RP_WAYS") and L("RP_WAYS").endswith("|nil")
assert L("RP_LINE") == "Reputation: Argent Dawn Friendly, 75% to Honored", L("RP_LINE")
assert "Argent Dawn: Friendly 4500/6000 (1500 to Honored) - Scourgestones" in L("RP_CMD") and "Stormwind: Exalted" in L("RP_CMD"), L("RP_CMD")
assert L("RP_OFF") == "nil,"
_pc = _sqlite3.connect(":memory:")
_pc.executescript(_store.SCHEMA)
_engine.set_param(_pc, "R", "chars", {"A": {"reps": [{"f": "Argent Dawn", "s": 5, "v": 4500, "m": 6000},
                                                     {"f": "Stormwind", "s": 8, "v": 999, "m": 999},
                                                     {"f": "Timbermaw Hold", "s": 4, "v": 600, "m": 3000}]},
                                      "B": {"level": 5}})
_px = _engine.reputations(_pc)
print("reputation app:", _px)
assert [r["faction"] for r in _px] == ["Argent Dawn", "Timbermaw Hold"], _px
assert _px[0]["standing"] == "Friendly" and _px[0]["next"] == "Honored" and _px[0]["share"] == 0.75, _px
# --- hunter pet care (switch petCare)
lua.execute("""
local P = FlipForever.PetCare
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitClass, UnitExists, UnitIsDead, GetPetHappiness, GetPetFoodTypes, GetItemCount, GetMerchantNumItems, GetMerchantItemLink, InCombatLockdown }
local happy, cls = 2, "HUNTER"
UnitClass = function() return "Hunter", cls end
UnitExists = function(u) return u == "pet" end
UnitIsDead = function() return false end
GetPetHappiness = function() return happy end
GetPetFoodTypes = function() return "Meat", "Fish" end
local bags = { [2672] = 4, [4540] = 10, [6289] = 3 }
GetItemCount = function(id) return bags[id] or 0 end
InCombatLockdown = function() return false end
local food, n = P:Best()
PC_BEST = tostring(food) .. "," .. n
local lines = {}
local oldPrint = FF.Print
FF.Print = function(_, t) lines[#lines + 1] = t end
P.last = 3
PC_WARN = tostring(P:Check())
PC_AGAIN = tostring(P:Check())
happy = 1
PC_WORSE = tostring(P:Check())
PC_OFFER = tostring(P:Offer())
happy = 3
P.last = nil
PC_HAPPY = tostring(P:Check()) .. "," .. tostring(P:Offer())
happy = 2
GetMerchantNumItems = function() return 2 end
GetMerchantItemLink = function(i) return i == 1 and "|Hitem:4540|h[Tough Hunk of Bread]|h" or "|Hitem:2287|h[Haunch of Meat]|h" end
PC_SHOP = tostring(P:AtMerchant())
cls = "MAGE"
PC_MAGE = tostring(P:Check()) .. "," .. tostring(P:AtMerchant())
cls = "HUNTER"
s.petCare = false
PC_OFF = tostring(P:Check()) .. "," .. tostring(P:Offer())
s.petCare = nil
FF.Print = oldPrint
P.last = nil
UnitClass, UnitExists, UnitIsDead, GetPetHappiness, GetPetFoodTypes, GetItemCount, GetMerchantNumItems, GetMerchantItemLink, InCombatLockdown = table.unpack(old, 1, 9)
""")
print("pet care:", L("PC_BEST"), "|", L("PC_WARN"), "|", L("PC_WORSE"), "|", L("PC_SHOP"))
assert L("PC_BEST") == "6289,7", L("PC_BEST")
assert "getting hungry" in L("PC_WARN") and "(7 food in your bags)" in L("PC_WARN") and L("PC_AGAIN") == "nil"
assert "unhappy" in L("PC_WORSE") and L("PC_OFFER") == "6289" and L("PC_HAPPY") == "nil,nil"
assert "Haunch of Meat" in L("PC_SHOP") and "Bread" not in L("PC_SHOP"), L("PC_SHOP")
assert L("PC_MAGE") == "nil,nil" and L("PC_OFF") == "nil,nil"
# --- bag and bank space record (app setting space_overview)
lua.execute("""
local S = FlipForever.Space
local FF = FlipForever
local oldC = C_Container
local bags = { [0] = { 2589, 2589, false, 4306 }, [1] = { false, false }, [-1] = { 2589, false, false } }
local counts = { [2589] = 20, [4306] = 5 }
C_Container = {
  GetContainerNumSlots = function(b) return bags[b] and #bags[b] or 0 end,
  GetContainerItemInfo = function(b, s) local id = bags[b] and bags[b][s]; if id then return { itemID = id, stackCount = counts[id] } end end,
}
local b = S:ReadBags()
SP_BAGS = b.free .. "/" .. b.total .. ":" .. b.slots[2589] .. ":" .. b.counts[2589] .. ":" .. b.counts[4306]
local k = S:ReadBank()
SP_BANK = k.free .. "/" .. k.total .. ":" .. tostring(FF.Advisor:CharStore().space.bank == k) .. ":" .. tostring(FF.Advisor:CharStore().space.bags == b)
FF.Advisor:CharStore().space = nil
C_Container = oldC
""")
print("space:", L("SP_BAGS"), L("SP_BANK"))
assert L("SP_BAGS") == "3/6:2:40:5", L("SP_BAGS")
assert L("SP_BANK") == "2/3:true:true", L("SP_BANK")
_sc = _sqlite3.connect(":memory:")
_sc.executescript(_store.SCHEMA)
_engine.set_param(_sc, "R", "chars", {
    "A": {"space": {"bags": {"free": 1, "total": 16, "t": 1, "slots": {2589: 4, 4306: 1}, "counts": {2589: 60, 4306: 15}}}},
    "B": {"space": {"bags": {"free": 9, "total": 16, "t": 1, "slots": {14047: 1}, "counts": {14047: 20}},
                    "bank": {"free": 20, "total": 24, "t": 1, "slots": {2589: 2}, "counts": {2589: 40}}}},
    "C": {"level": 5}})
class _M:
    def __init__(self, market): self.market = market
_sm = {2589: _M(10), 4306: _M(500), 14047: _M(2000)}
_schars, _sitems = _engine.bag_space(_sc, "R", _sm, {2589: "Linen Cloth", 4306: "Silk Cloth"})
print("space app:", _schars, _sitems)
assert [c["char"] for c in _schars] == ["A", "B"] and _schars[0]["bank_free"] is None and _schars[1]["bank_free"] == 20, _schars
assert _sitems[0]["name"] == "Linen Cloth" and _sitems[0]["per_slot"] == 150 and _sitems[0]["slots"] == 4, _sitems
assert [r["where"] for r in _sitems[:2]] == ["bags", "bank"] and _sitems[-1]["id"] == 14047 and _sitems[-1]["name"] == "item 14047", _sitems
# --- flight path finder (switch flightFinder)
lua.execute("""
local FP = FlipForever.FlightPaths
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { NumTaxiNodes, TaxiNodeName, TaxiNodeGetType, UnitLevel, UnitFactionGroup, C_Map }
UnitLevel = function() return 12 end
UnitFactionGroup = function() return "Alliance" end
local nodes = { { "Stormwind, Elwynn", "REACHABLE" }, { "Thelsamar, Loch Modan", "CURRENT" }, { "Lakeshire, Redridge", "DISTANT" } }
NumTaxiNodes = function() return #nodes end
TaxiNodeName = function(i) return nodes[i][1] end
TaxiNodeGetType = function(i) return nodes[i][2] end
FF.Advisor:CharStore().flights = nil
FL_READ = FP:ReadTaxi()
local names = {}
for _, n in ipairs(FP:Missing()) do names[#names + 1] = n.name end
FL_MISS = table.concat(names, ",")
local n = FP:Nearest(1433, 0.3, 0.6)
FL_NEAR = n.name
FL_NEAR2 = FP:Nearest(nil).name
local spots = FP:MapSpots()
FL_SPOT = #spots .. ":" .. spots[1].kind
local qs = 0
for _, sp in ipairs(FF.QuestHelper:MapSpots()) do if sp.kind == "flight" then qs = qs + 1 end end
FL_QH = qs
C_Map = { GetBestMapForUnit = function() return 1436 end }
local lines = {}
local oldPrint = FF.Print
FF.Print = function(_, t) lines[#lines + 1] = t end
FL_ZONE = tostring(FP:OnZone()) .. "|" .. tostring(FP:OnZone())
FF.Print = oldPrint
UnitFactionGroup = function() return "Horde" end
names = {}
for _, n in ipairs(FP:Missing()) do names[#names + 1] = n.name end
FL_HORDE = table.concat(names, ",")
s.flightFinder = false
FL_OFF = #FP:MapSpots() .. "," .. tostring(FP:OnZone())
s.flightFinder = nil
FP.told = {}
FF.Advisor:CharStore().flights = nil
NumTaxiNodes, TaxiNodeName, TaxiNodeGetType, UnitLevel, UnitFactionGroup, C_Map = old[1], old[2], old[3], old[4], old[5], old[6]
""")
print("flights:", L("FL_READ"), "|", L("FL_MISS"), "|", L("FL_NEAR"), L("FL_NEAR2"), "|", L("FL_ZONE"), "|", L("FL_HORDE"))
assert L("FL_READ") == 2
assert L("FL_MISS") == "Sentinel Hill,Auberdine,Lakeshire,Stonetalon Peak,Ratchet", L("FL_MISS")
assert L("FL_NEAR") == "Lakeshire" and L("FL_NEAR2") == "Sentinel Hill"
assert L("FL_SPOT") == "5:flight" and L("FL_QH") == 5
assert "Sentinel Hill" in L("FL_ZONE") and L("FL_ZONE").endswith("|nil")
assert "Crossroads" in L("FL_HORDE") and "Thelsamar" not in L("FL_HORDE") and "Ratchet" in L("FL_HORDE")
assert L("FL_OFF") == "0,nil"
# --- leftover quest items (switch leftoverQuestItems)
lua.execute("""
local LO = FlipForever.Leftovers
local FF = FlipForever
local s = FlipForeverDB.settings
local oldC, oldI, oldG, oldLog = C_Container, GetItemInfoInstant, GetItemInfo, FF.QuestHelper.Log
local bag = { { 900, 3 }, { 901, 1 }, { 902, 1 }, { 903, 1 }, { 2589, 5 }, { 900, 2 } }
local items = { [900] = { "Gnoll Paw", 12, 25 }, [901] = { "Scroll of Orders", 12, 0 }, [902] = { "Murloc Fin", 12, 10 },
                [903] = { "Old Letter", 12, 0 }, [2589] = { "Linen Cloth", 7, 13 } }
C_Container = {
  GetContainerNumSlots = function(b) return b == 0 and #bag or 0 end,
  GetContainerItemInfo = function(b, i) local e = bag[i]; return e and { itemID = e[1], stackCount = e[2] } end,
  GetContainerItemQuestInfo = function(b, i) if bag[i][1] == 903 then return { isQuestItem = true, questID = 77, isActive = false } end return { isQuestItem = bag[i][1] ~= 2589 } end,
}
GetItemInfoInstant = function(id) return id, nil, nil, nil, nil, items[id][2] end
GetItemInfo = function(id) local e = items[id]; return e[1], nil, nil, nil, nil, nil, nil, nil, nil, nil, e[3] end
FF.QuestHelper.Log = function() return { { objectives = { { text = "Murloc Fin: 1/8" } } } } end
local list = LO:Find()
local parts = {}
for _, e in ipairs(list) do parts[#parts + 1] = e.id .. "x" .. e.count .. "@" .. e.sell end
LO_FIND = table.concat(parts, ",")
local lines = {}
local oldPrint = FF.Print
FF.Print = function(_, t) lines[#lines + 1] = t end
LO.told = {}
LO_CHECK = tostring(LO:Check())
LO_AGAIN = tostring(LO:Check())
LO_SHOP = tostring(LO:AtMerchant())
LO.told = {}
s.leftoverQuestItems = false
LO_OFF = tostring(LO:Check()) .. "," .. tostring(LO:AtMerchant())
s.leftoverQuestItems = nil
FF.Print = oldPrint
LO.told = {}
C_Container, GetItemInfoInstant, GetItemInfo, FF.QuestHelper.Log = oldC, oldI, oldG, oldLog
""")
print("leftovers:", L("LO_FIND"), "|", L("LO_CHECK"), "|", L("LO_SHOP"))
assert L("LO_FIND") == "900x5@25,901x1@0", L("LO_FIND")
assert "Gnoll Paw x5" in L("LO_CHECK") and "no vendor value" in L("LO_CHECK") and "Murloc" not in L("LO_CHECK") and "Old Letter" not in L("LO_CHECK")
assert L("LO_AGAIN") == "nil" and "Gnoll Paw" in L("LO_SHOP") and "Scroll" not in L("LO_SHOP")
assert L("LO_OFF") == "nil,nil"
# --- hearthstone tracker (switch hearthTracker; app setting hearth_tracker)
lua.execute("""
local HS = FlipForever.Hearth
local FF = FlipForever
local s = FlipForeverDB.settings
local oldB, oldN, oldC, oldT, oldU = GetBindLocation, GetItemCount, C_Container, GetTime, UnitName
GetBindLocation = function() return "Crossroads" end
GetItemCount = function(id) return id == 6948 and 1 or 0 end
GetTime = function() return 1000 end
C_Container = { GetItemCooldown = function(id) return 400, 3600, 1 end }
UnitName = function() return "Zed" end
local e = HS:Save()
HS_LEFT = tostring(e.ready - e.t)
FF:DB().chars["Abe"] = { hearth = { loc = "Orgrimmar", t = 1, ready = 0, has = true } }
FF:DB().chars["Bo"] = { hearth = { loc = "Undercity", t = 1, ready = 0, has = false } }
HS_LINE = HS:Line()
C_Container = { GetItemCooldown = function(id) return 999, 1.5, 1 end }
HS_GCD = tostring(HS:Remaining())
GetItemCount = function() return 0 end
HS_NONE = tostring(HS:Remaining())
s.hearthTracker = false
HS_OFF = tostring(HS:Save()) .. "," .. HS:Line()
s.hearthTracker = nil
FF:DB().chars["Abe"], FF:DB().chars["Bo"], FF.Advisor:CharStore().hearth = nil, nil, nil
GetBindLocation, GetItemCount, C_Container, GetTime, UnitName = oldB, oldN, oldC, oldT, oldU
""")
print("hearth:", L("HS_LEFT"), "|", L("HS_LINE"))
assert L("HS_LEFT") == "3000", L("HS_LEFT")
assert L("HS_LINE").startswith("Hearthstone: Zed Crossroads (in 50 min)") and "Abe Orgrimmar (ready)" in L("HS_LINE") and "Bo Undercity (no stone in bags)" in L("HS_LINE"), L("HS_LINE")
assert L("HS_GCD") == "0" and L("HS_NONE") == "nil" and L("HS_OFF") == "nil,", (L("HS_GCD"), L("HS_NONE"), L("HS_OFF"))
_hc = _sqlite3.connect(":memory:")
_hc.executescript(_store.SCHEMA)
_engine.set_param(_hc, "R", "chars", {"B": {"hearth": {"loc": "Orgrimmar", "ready": 0, "has": True}},
                                       "A": {"hearth": {"loc": "Crossroads", "ready": 5000, "has": False}}, "C": {"level": 3}})
_hr = _engine.hearthstones(_hc)
print("hearth app:", _hr)
assert [r["char"] for r in _hr] == ["A", "B"] and _hr[0]["has"] is False and _hr[1]["loc"] == "Orgrimmar", _hr
# --- rare enemy alert (switch rareAlert)
lua.execute("""
local RA = FlipForever.RareAlert
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitExists, UnitIsPlayer, UnitIsDead, UnitClassification, UnitGUID, UnitName, UnitLevel, GetItemInfo, PlaySound, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, FF.Print }
local units = { np1 = { "rareelite", "Creature-0-1-2-3-5555-AAA", "Old Grizzlegut", 42 },
                np2 = { "normal", "Creature-0-1-2-3-6666-BBB", "Gnoll", 30 },
                np3 = { "rare", "Creature-0-1-2-3-5555-CCC", "Old Grizzlegut", 42 } }
local dead = false
UnitExists = function(u) if units[u] then return true end return old[1](u) end
UnitIsPlayer = function() return false end
UnitIsDead = function() return dead end
UnitClassification = function(u) return units[u] and units[u][1] or "normal" end
UnitGUID = function(u) if units[u] then return units[u][2] end return old[5](u) end
UnitName = function(u) if units[u] then return units[u][3] end return old[6](u) end
UnitLevel = function(u) if units[u] then return units[u][4] end return old[7](u) end
GetItemInfo = function(id) return ({ [4444] = "Grizzled Fang", [5555] = "Bear Cloak" })[id] end
local sounds = 0
PlaySound = function() sounds = sounds + 1 end
FF.Print = function() end
RA.seen, RA.last = {}, {}
RA_FIRST = tostring(RA:Check("np1"))
RA_SAME = tostring(RA:Check("np1"))
RA_NORMAL = tostring(RA:Check("np2"))
RA_KIND = tostring(RA:Check("np3"))
units.target = units.np1
dead = true
GetNumLootItems = function() return 2 end
GetLootSlotLink = function(i) return i == 1 and "|Hitem:4444:0|h" or "|Hitem:5555:0|h" end
GetLootSlotInfo = function(i) return nil, nil, i == 1 and 2 or 1 end
RA:OnLootOpened()
RA:OnLootOpened()
RA_DROPS = RA:Drops(5555)
RA_SOUNDS = tostring(sounds)
dead = false
RA.seen, RA.last = {}, {}
s.rareAlert = false
RA_OFF = tostring(RA:Check("np1"))
s.rareAlert = nil
RA.seen, RA.last, FF:DB().rareLoot = {}, {}, nil
UnitExists, UnitIsPlayer, UnitIsDead, UnitClassification, UnitGUID, UnitName, UnitLevel, GetItemInfo, PlaySound, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, FF.Print = unpack(old, 1, 13)
""")
print("rare:", L("RA_FIRST"), "|", L("RA_DROPS"))
assert "Old Grizzlegut (level 42 rare elite)" in L("RA_FIRST") and "Not looted by you yet" in L("RA_FIRST"), L("RA_FIRST")
assert L("RA_SAME") == "nil" and L("RA_NORMAL") == "nil" and L("RA_KIND") == "nil" and L("RA_SOUNDS") == "1", (L("RA_SAME"), L("RA_KIND"), L("RA_SOUNDS"))
assert L("RA_DROPS") == "Bear Cloak x2, Grizzled Fang x4", L("RA_DROPS")
assert L("RA_OFF") == "nil"
# --- first aid helper (switch firstAidHelper)
lua.execute("""
local A = FlipForever.FirstAid
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetNumSkillLines, GetSkillLineInfo, GetItemCount, UnitHealth, UnitHealthMax, C_UnitAuras, GetItemInfo, FF.Print }
local bag = { [1251] = 10, [3530] = 4, [6450] = 2, [2592] = 7 }
local auras = {}
GetNumSkillLines = function() return 2 end
GetSkillLineInfo = function(i) if i == 1 then return "Professions", true end return "First Aid", false, nil, 90, nil, nil, 150 end
GetItemCount = function(id) return bag[id] or 0 end
UnitHealth = function() return 40 end
UnitHealthMax = function() return 100 end
C_UnitAuras = { GetPlayerAuraBySpellID = function(id) return auras[id] end }
GetItemInfo = function(id) return ({ [3530] = "Wool Bandage" })[id] end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local r, m = A:Skill()
FA_SKILL = r .. "/" .. m
FA_PICK = tostring(A:Pick())
auras[11196] = true
FA_RECENT = tostring(A:Pick())
auras = { [433] = true }
FA_EATING = tostring(A:Pick())
auras = {}
UnitHealth = function() return 90 end
FA_FULL = tostring(A:Pick())
local p = A:Plan(90, 150)
FA_PLAN = p.bandage .. ":" .. p.target .. ":" .. p.need .. ":" .. p.clothName
local q = A:Plan(120, 150)
FA_PLAN2 = q.bandage .. ":" .. q.target .. ":" .. q.need
FA_CAP = tostring(A:Plan(150, 150))
A:Command()
FA_CMD = table.concat(lines, " | ")
s.firstAidHelper = false
UnitHealth = function() return 10 end
FA_OFF = tostring(A:Pick())
s.firstAidHelper = nil
GetNumSkillLines, GetSkillLineInfo, GetItemCount, UnitHealth, UnitHealthMax, C_UnitAuras, GetItemInfo, FF.Print = unpack(old, 1, 8)
""")
print("first aid:", L("FA_SKILL"), L("FA_PLAN"), L("FA_PLAN2"), "|", L("FA_CMD"))
assert L("FA_SKILL") == "90/150" and L("FA_PICK") == "3530", (L("FA_SKILL"), L("FA_PICK"))
assert L("FA_RECENT") == "nil" and L("FA_EATING") == "nil" and L("FA_FULL") == "nil" and L("FA_OFF") == "nil"
assert L("FA_PLAN") == "Wool Bandage:115:25:Wool Cloth", L("FA_PLAN")
assert L("FA_PLAN2") == "Heavy Wool Bandage:150:60", L("FA_PLAN2")
assert L("FA_CAP") == "nil" and "Wool Bandage x4" in L("FA_CMD") and "you carry 7" in L("FA_CMD"), L("FA_CMD")
# --- dungeon loot list (switch dungeonLoot)
lua.execute("""
local LL = FlipForever.LootList
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitLevel, UnitClass, FF.IdFromName, FF.PriceOf, FF.Tooltip.Upgrade, IsInInstance, GetInstanceInfo, FF.Print, GetItemInfo }
UnitLevel = function() return 22 end
UnitClass = function() return "Rogue", "ROGUE" end
local ids = { ["Cruel Barb"] = 5191, ["Blackened Defias Belt"] = 10399, ["Cape of the Brotherhood"] = 5193 }
FF.IdFromName = function(_, n) return ids[n] end
GetItemInfo = function() return nil end
FF.PriceOf = function(_, id) return ({ [5191] = 50000, [10399] = 8000, [5193] = 12000 })[id] end
FF.Tooltip.Upgrade = function(_, id) if id == 10399 then return { "x", "+9% Waist" } end end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
LL_FIND = LL:Find("deadmines")[1] .. "," .. LL:Find("RAGEFIRE")[1] .. "," .. tostring(LL:Find("nowhere"))
local list = LL:Drops(LL:Find("The Deadmines"))
local parts = {}
for _, e in ipairs(list) do parts[#parts + 1] = e.name end
LL_ORDER = table.concat(parts, ",")
IsInInstance = function() return true, "party" end
GetInstanceInfo = function() return "The Deadmines" end
LL.shown = {}
LL_ENTER = tostring(LL:OnEnter() ~= nil) .. "," .. tostring(LL:OnEnter())
LL_TEXT = table.concat(lines, " | ")
s.dungeonLoot = false
LL.shown = {}
LL_OFF = tostring(LL:OnEnter())
s.dungeonLoot = nil
LL.shown = {}
UnitLevel, UnitClass, FF.IdFromName, FF.PriceOf, FF.Tooltip.Upgrade, IsInInstance, GetInstanceInfo, FF.Print, GetItemInfo = unpack(old, 1, 9)
""")
print("loot list:", L("LL_FIND"), "|", L("LL_ORDER"), "|", L("LL_TEXT")[:300])
assert L("LL_FIND") == "The Deadmines,Ragefire Chasm,nil", L("LL_FIND")
assert L("LL_ORDER").startswith("Blackened Defias Belt,Cruel Barb,Cape of the Brotherhood") and "Corsair" not in L("LL_ORDER"), L("LL_ORDER")
assert L("LL_ENTER") == "true,nil" and "+9% Waist" in L("LL_TEXT") and "value unknown" in L("LL_TEXT") and L("LL_OFF") == "nil", L("LL_TEXT")
# --- quest log cleanup (switch questLogCleanup)
lua.execute("""
local QC = FlipForever.QuestClean
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_QuestLog, UnitLevel, GetRealZoneText, FF.Print }
local rows = { { isHeader = true, title = "The Barrens" }, { questID = 1, title = "Raptor Thieves", level = 15 },
               { questID = 2, title = "Fungal Spores", level = 30, done = true },
               { isHeader = true, title = "Durotar" }, { questID = 3, title = "Vile Familiars", level = 4 },
               { isHeader = true, title = "Stonetalon Mountains" }, { questID = 4, title = "Goblin Invaders", level = 26 },
               { questID = 5, title = "Avenge My Village", level = 28 } }
for i = 1, 13 do rows[#rows + 1] = { questID = 100 + i, title = "Q" .. i, level = 29 } end
C_QuestLog = { GetNumQuestLogEntries = function() return #rows end, GetInfo = function(i) return rows[i] end,
               IsComplete = function(id) for _, r in ipairs(rows) do if r.questID == id then return r.done end end end }
UnitLevel = function() return 30 end
GetRealZoneText = function() return "Stonetalon Mountains" end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
QC_GREY = QC:GreyLevel(30) .. "," .. QC:GreyLevel(5) .. "," .. QC:GreyLevel(50)
local list, n = QC:List()
local parts = {}
for _, c in ipairs(list) do parts[#parts + 1] = c.title .. ":" .. c.why end
QC_LIST = n .. "|" .. table.concat(parts, ",")
QC.warnedAt = nil
QC_FIRST = tostring(QC:Check())
QC_AGAIN = tostring(QC:Check())
s.questLogCleanup = false
QC.warnedAt = nil
QC_OFF = tostring(QC:Check())
s.questLogCleanup = nil
QC.warnedAt = nil
C_QuestLog, UnitLevel, GetRealZoneText, FF.Print = unpack(old, 1, 4)
""")
print("quest cleanup:", L("QC_GREY"), "|", L("QC_LIST"), "|", L("QC_FIRST"))
assert L("QC_GREY") == "22,0,39", L("QC_GREY")
assert L("QC_LIST") == "18|Vile Familiars:grey,Raptor Thieves:grey", L("QC_LIST")
assert "Quest log 18/20" in L("QC_FIRST") and "Vile Familiars (level 4, grey)" in L("QC_FIRST") and L("QC_AGAIN") == "nil" and L("QC_OFF") == "nil"
# --- spell rank check (switch spellRankCheck)
lua.execute("""
local SR = FlipForever.SpellRank
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_SpellBook, GetNumSpellTabs, GetSpellTabInfo, GetSpellBookItemName, GetActionInfo, C_Spell, GetSpellInfo, GetSpellSubtext, FF.Print }
C_SpellBook = nil
local book = { { "Fireball", "Rank 3" }, { "Fireball", "Rank 4" }, { "Frostbolt", "Rank 2" }, { "Blink", "" }, { "Arcane Intellect", "Rank 1" } }
GetNumSpellTabs = function() return 1 end
GetSpellTabInfo = function() return "General", nil, 0, #book end
GetSpellBookItemName = function(i) return book[i][1], book[i][2] end
local spells = { [133] = { "Fireball", "Rank 1" }, [143] = { "Fireball", "Rank 2" }, [116] = { "Frostbolt", "Rank 2" },
                 [1953] = { "Blink", nil }, [1459] = { "Arcane Intellect", "Rank 1" } }
local bar = { [1] = 143, [2] = 116, [3] = 1953, [5] = 133, [7] = 1459 }
GetActionInfo = function(slot) if bar[slot] then return "spell", bar[slot] end if slot == 9 then return "macro", 4 end end
C_Spell = nil
GetSpellInfo = function(id) return spells[id] and spells[id][1] end
GetSpellSubtext = function(id) return spells[id] and spells[id][2] end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
SR_RANK = tostring(SR:RankOf("Rank 12")) .. "," .. tostring(SR:RankOf("")) .. "," .. tostring(SR:RankOf(nil))
local known = SR:Known()
SR_KNOWN = known.Fireball .. "," .. known.Frostbolt .. "," .. tostring(known.Blink)
local parts = {}
for _, o in ipairs(SR:Outdated()) do parts[#parts + 1] = o.name .. ":" .. o.rank .. "/" .. o.best .. "@" .. o.slot end
SR_OUT = table.concat(parts, ",")
SR_TEXT = tostring(SR:Check())
bar[1], bar[5] = nil, nil
SR_NONE = tostring(SR:Check())
bar[1] = 143
s.spellRankCheck = false
SR_OFF = tostring(SR:Check())
s.spellRankCheck = nil
C_SpellBook, GetNumSpellTabs, GetSpellTabInfo, GetSpellBookItemName, GetActionInfo, C_Spell, GetSpellInfo, GetSpellSubtext, FF.Print = unpack(old, 1, 9)
""")
print("spell ranks:", L("SR_RANK"), "|", L("SR_KNOWN"), "|", L("SR_OUT"), "|", L("SR_TEXT"))
assert L("SR_RANK") == "12,nil,nil", L("SR_RANK")
assert L("SR_KNOWN") == "4,2,nil", L("SR_KNOWN")
assert L("SR_OUT") == "Fireball:2/4@1", L("SR_OUT")
assert "Fireball (rank 2 of 4)" in L("SR_TEXT") and L("SR_NONE") == "nil" and L("SR_OFF") == "nil", L("SR_TEXT")
# --- class quest tracker (switch classQuestTracker)
lua.execute("""
local CQ = FlipForever.ClassQuests
local FF = FlipForever
local AD, QH = FF.Advisor, FF.QuestHelper
local s = FlipForeverDB.settings
local old = { AD.Player, AD.KnownSpells, AD.Gear, QH.Log, FF.Print }
local lvl = 20
AD.Player = function() return { class = "WARLOCK", race = "Orc", faction = "Horde", level = lvl } end
AD.KnownSpells = function() return { ["Summon Voidwalker"] = true } end
AD.Gear = function() return {}, {} end
local log = {}
QH.Log = function() return log end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local l = CQ:List()
local parts = {}
for _, q in ipairs(l.open) do parts[#parts + 1] = q.level .. ":" .. q.step end
CQ_OPEN = l.done .. "|" .. #l.later .. "|" .. table.concat(parts, ";")
log = { { title = "Devourer of Souls", complete = false, objectives = { { text = "Gakin's Summons: 0/1", done = false } } } }
CQ_LOG = CQ:NextStep({ text = "Devourer of Souls (Succubus)" }, AD.Player(), log[1])
log = {}
CQ_UP = tostring(CQ:LevelUp(20))
CQ_NONE = tostring(CQ:LevelUp(21))
lines = {}
CQ:Command()
CQ_CMD = table.concat(lines, "#")
s.classQuestTracker = false
CQ_OFF = tostring(CQ:LevelUp(20))
s.classQuestTracker = nil
AD.Player, AD.KnownSpells, AD.Gear, QH.Log, FF.Print = unpack(old, 1, 5)
""")
print("class quests:", L("CQ_OPEN"), "|", L("CQ_LOG"), "|", L("CQ_UP"))
assert L("CQ_OPEN").startswith("1|4|20:starts with Gan'rul Bloodeye (Orgrimmar), then Cazul (Cleft of Shadow);20:starts with Doan Karhan (the Barrens)"), L("CQ_OPEN")
assert L("CQ_LOG") == "in your quest log, next: Gakin's Summons: 0/1", L("CQ_LOG")
assert L("CQ_UP").count("New class quest:") == 2 and L("CQ_NONE") == "nil" and L("CQ_OFF") == "nil", L("CQ_UP")
assert "Class quests (1 done):" in L("CQ_CMD") and "At level 30: Felhunter class quest" in L("CQ_CMD") and "Dreadsteed" not in L("CQ_CMD"), L("CQ_CMD")
# --- gathering skill-up guide (switch gatherGuide)
lua.execute("""
local GG = FlipForever.GatherGuide
local FF = FlipForever
local AD = FF.Advisor
local s = FlipForeverDB.settings
local old = { AD.Professions, FF.PriceOf, UnitLevel, FF.Print }
local profs = { { name = "Herbalism", rank = 130 }, { name = "Skinning", rank = 150 }, { name = "Tailoring", rank = 80 } }
AD.Professions = function() return profs end
FF.PriceOf = function(_, id) if id == 3356 then return 4500 end return 0 end
UnitLevel = function() return 24 end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
GG_COL = table.concat({ GG:Color(100, 99) or "nil", GG:Color(100, 110), GG:Color(100, 140), GG:Color(100, 160), GG:Color(100, 200) }, ",")
GG_REQ = GG:SkinReq(8) .. "," .. GG:SkinReq(15) .. "," .. GG:SkinReq(30)
local parts = {}
for _, t in ipairs(GG:Targets("Herbalism", 130, 24)) do parts[#parts + 1] = t.name .. ":" .. t.color .. ":" .. t.zones[1] .. ":" .. tostring(t.value) end
GG_TGT = table.concat(parts, ";")
local sk = GG:Skinning(150, 24)
GG_SKIN = sk.lo .. "-" .. sk.hi .. ":" .. sk.leather
GG_LINES = table.concat(GG:Lines(24), "#")
GG.best = {}
GG_FIRST = tostring(GG:Check())
profs[1].rank = 150
GG_NEW = tostring(GG:Check())
GG_SAME = tostring(GG:Check())
s.gatherGuide = false
profs[1].rank = 170
GG_OFF = tostring(GG:Check())
s.gatherGuide = nil
GG.best = {}
AD.Professions, FF.PriceOf, UnitLevel, FF.Print = unpack(old, 1, 4)
""")
print("gather guide:", L("GG_COL"), "|", L("GG_REQ"), "|", L("GG_TGT"), "|", L("GG_SKIN"), "|", L("GG_NEW"))
assert L("GG_COL") == "nil,orange,yellow,green,grey", L("GG_COL")
assert L("GG_REQ") == "1,50,150", L("GG_REQ")
assert L("GG_TGT") == "Kingsblood:orange:Ashenvale:4500;Grave Moss:orange:Duskwood:nil;Wild Steelbloom:orange:Duskwood:nil", L("GG_TGT")
assert L("GG_SKIN") == "16-30:Medium Leather", L("GG_SKIN")
assert "Herbalism 130:" in L("GG_LINES") and "Skinning 150: beasts level 16-30" in L("GG_LINES") and "Tailoring" not in L("GG_LINES"), L("GG_LINES")
assert L("GG_FIRST") == "nil" and "Liferoot now gives skill-ups" in L("GG_NEW") and L("GG_SAME") == "nil" and L("GG_OFF") == "nil", L("GG_NEW")
# --- mount savings goal (switch mountGoal)
lua.execute("""
local MG = FlipForever.MountGoal
local FF = FlipForever
local R = FF.Reputation
local s = FlipForeverDB.settings
local old = { UnitLevel, UnitClass, UnitRace, GetMoney, GetNumSkillLines, GetSkillLineInfo, R.Read }
local lvl, cls, money, honored, rides = 32, "WARRIOR", 400000, false, false
UnitLevel = function() return lvl end
UnitClass = function() return "Warrior", cls end
UnitRace = function() return "Orc", "Orc" end
GetMoney = function() return money end
GetNumSkillLines = function() return 1 end
GetSkillLineInfo = function() if rides then return "Riding", nil end return "Swords", nil end
R.Read = function() return { { f = "Orgrimmar", s = honored and 6 or 5 } } end
local g = MG:Read()
MG_GOAL = g.cost .. "," .. g.need .. "," .. tostring(g.disc)
MG_LINE = MG:Line()
honored = true
g = MG:Read()
MG_DISC = g.cost .. "," .. g.need .. "|" .. MG:Line()
money = 1000000
lvl = 40
MG_DONE = MG:Line()
local cs = FF.Advisor:CharStore()
MG:Save()
MG_SAVED = cs.mount and (cs.mount.cost .. "," .. cs.mount.need) or "nil"
rides = true
MG:Save()
MG_RIDES = tostring(cs.mount) .. "," .. MG:Line()
rides = false
lvl = 15
MG_LOW = MG:Line()
lvl, cls = 30, "PALADIN"
MG_FREE = MG:Line()
cls = "WARRIOR"
s.mountGoal = false
MG_OFF = MG:Line()
s.mountGoal = nil
cs.mount = nil
UnitLevel, UnitClass, UnitRace, GetMoney, GetNumSkillLines, GetSkillLineInfo, R.Read = unpack(old, 1, 7)
""")
print("mount goal:", L("MG_GOAL"), "|", L("MG_LINE"), "|", L("MG_DISC"), "|", L("MG_DONE"))
assert L("MG_GOAL") == "1000000,600000,false", L("MG_GOAL")
assert L("MG_LINE").startswith("Mount: 40% saved") and "for level 40" in L("MG_LINE"), L("MG_LINE")
assert L("MG_DISC").startswith("900000,500000|Mount: 44% saved") and "Honored discount" in L("MG_DISC"), L("MG_DISC")
assert "see your riding trainer" in L("MG_DONE") and L("MG_SAVED") == "900000,0", (L("MG_DONE"), L("MG_SAVED"))
assert L("MG_RIDES") == "nil," and L("MG_LOW") == "" and L("MG_FREE") == "" and L("MG_OFF") == "", (L("MG_RIDES"), L("MG_LOW"), L("MG_FREE"))
_mc = _sqlite3.connect(":memory:")
_mc.executescript(_store.SCHEMA)
_engine.set_param(_mc, "R", "chars", {"B": {"mount": {"cost": 1000000, "need": 600000, "level": 32}},
                                      "A": {"mount": {"cost": 900000, "need": 0, "level": 40}}, "C": {"level": 3}})
_mr = _engine.mount_goals(_mc)
print("mount app:", _mr)
assert [(r["char"], r["pct"]) for r in _mr] == [("A", 100), ("B", 40)], _mr
# --- group quest helper (switch groupQuestHelper)
lua.execute("""
local GQ = FlipForever.GroupQuests
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_QuestLog, UnitLevel, UnitClass, ChatFrame_OpenChat, ChatEdit_GetActiveWindow, GetChannelName, FF.Print }
local rows = { { isHeader = true, title = "The Barrens" }, { questID = 1, title = "Raptor Thieves", level = 15 },
               { questID = 2, title = "The Angry Scytheclaws", level = 21, suggestedGroup = 3 },
               { isHeader = true, title = "Wailing Caverns" }, { questID = 3, title = "Leaders of the Fang", level = 22 },
               { questID = 4, title = "Done Elite", level = 20, suggestedGroup = 2, done = true } }
C_QuestLog = { GetNumQuestLogEntries = function() return #rows end, GetInfo = function(i) return rows[i] end,
               IsComplete = function(id) return id == 4 end,
               GetQuestTagInfo = function(id) if id == 3 then return { tagName = "Dungeon" } end end }
UnitLevel = function() return 20 end
UnitClass = function() return "Shaman", "SHAMAN" end
local opened, attrs = nil, {}
ChatFrame_OpenChat = function(t) opened = t end
ChatEdit_GetActiveWindow = function() return { SetAttribute = function(_, k, v) attrs[k] = v end } end
GetChannelName = function(n) if n == "General" then return 1 end return 0 end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local parts = {}
for _, q in ipairs(GQ:List()) do parts[#parts + 1] = q.title .. ":" .. q.size .. ":" .. tostring(q.tag) .. ":" .. tostring(q.zone) end
GQ_LIST = table.concat(parts, ",")
GQ_LINE = GQ:LfgLine(GQ:List()[1])
GQ_OPEN = tostring(GQ:Lfg("2")) .. "|" .. tostring(opened) .. "|" .. tostring(attrs.chatType) .. "," .. tostring(attrs.channelTarget)
GQ_ACC = tostring(GQ:Accepted(2))
GQ_NOT = tostring(GQ:Accepted(1))
s.groupQuestHelper = false
GQ_OFF = tostring(GQ:Accepted(2))
s.groupQuestHelper = nil
C_QuestLog, UnitLevel, UnitClass, ChatFrame_OpenChat, ChatEdit_GetActiveWindow, GetChannelName, FF.Print = unpack(old, 1, 7)
""")
print("group quests:", L("GQ_LIST"), "|", L("GQ_LINE"), "|", L("GQ_OPEN"), "|", L("GQ_ACC"))
assert L("GQ_LIST") == "The Angry Scytheclaws:3:nil:The Barrens,Leaders of the Fang:0:Dungeon:Wailing Caverns", L("GQ_LIST")
assert L("GQ_LINE") == "LFG The Angry Scytheclaws (level 21, 3 players) - level 20 Shaman, happy to help others with it too", L("GQ_LINE")
assert L("GQ_OPEN").startswith("LFG Leaders of the Fang (level 22) - level 20 Shaman") and L("GQ_OPEN").endswith("|CHANNEL,1"), L("GQ_OPEN")
assert "Group quest: The Angry Scytheclaws (level 21, 3 players). /ff lfg 1" in L("GQ_ACC") and L("GQ_NOT") == "nil" and L("GQ_OFF") == "nil", L("GQ_ACC")
# --- key and attunement tracker (switch keyTracker)
lua.execute("""
local KT = FlipForever.Keys
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_Container, C_Item, C_QuestLog, UnitLevel, UnitFactionGroup, FF.Print }
local bags = { [-2] = { 7146 }, [0] = { 2589 }, [1] = { 11000 } }
local names = { [7146] = "The Scarlet Key", [2589] = "Linen Cloth", [11000] = "Shadowforge Key" }
C_Container = { GetContainerNumSlots = function(b) return bags[b] and #bags[b] or 0 end,
                GetContainerItemInfo = function(b, i) return bags[b] and bags[b][i] and { itemID = bags[b][i] } end }
C_Item = { GetItemNameByID = function(id) return names[id] end }
local doneQ = {}
C_QuestLog = { IsQuestFlaggedCompleted = function(id) return doneQ[id] end }
local lvl = 52
UnitLevel = function() return lvl end
UnitFactionGroup = function() return "Horde" end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local r = KT:Read()
local miss = {}
for _, m in ipairs(r.missing) do miss[#miss + 1] = m.name end
KT_A = table.concat(r.have, ",") .. "|" .. table.concat(miss, ",")
doneQ[7848] = true
lvl = 60
r = KT:Read()
miss = {}
for _, m in ipairs(r.missing) do miss[#miss + 1] = m.name .. (m.how:find("Goretooth") and "(H)" or "") end
KT_B = table.concat(r.have, ",") .. "|" .. table.concat(miss, ",")
KT:Save()
local k = FF.Advisor:CharStore().keys
KT_SAVED = #k.have .. "," .. #k.miss
lines = {}
KT:Command()
KT_CMD = table.concat(lines, "#")
s.keyTracker = false
KT_OFF = tostring(KT:Save())
s.keyTracker = nil
FF.Advisor:CharStore().keys = nil
C_Container, C_Item, C_QuestLog, UnitLevel, UnitFactionGroup, FF.Print = unpack(old, 1, 6)
""")
print("keys:", L("KT_A"), "|", L("KT_B"), "|", L("KT_SAVED"))
assert L("KT_A") == "Scarlet Key,Shadowforge Key|Molten Core attunement,Seal of Ascension,Key to the City,Skeleton Key,Crescent Key", L("KT_A")
assert L("KT_B") == "Scarlet Key,Shadowforge Key,Molten Core attunement|Seal of Ascension,Key to the City,Skeleton Key,Crescent Key,Onyxia attunement(H)", L("KT_B")
assert L("KT_SAVED") == "3,5" and "Keys and attunements: Scarlet Key" in L("KT_CMD") and L("KT_OFF") == "nil", L("KT_CMD")
_kc = _sqlite3.connect(":memory:")
_kc.executescript(_store.SCHEMA)
_engine.set_param(_kc, "R", "chars", {"B": {"keys": {"have": ["Scarlet Key"], "miss": []}},
                                      "A": {"keys": {"have": [], "miss": ["Workshop Key"]}}, "C": {"keys": {"have": [], "miss": []}}})
_kr = _engine.key_status(_kc)
print("keys app:", _kr)
assert [r["char"] for r in _kr] == ["A", "B"] and _kr[1]["have"] == ["Scarlet Key"], _kr
# --- dungeon set tracker (switch dungeonSetTracker)
lua.execute("""
local DS = FlipForever.DungeonSet
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_Container, C_Item, GetItemInfo, GetInventoryItemID, UnitClass, UnitLevel, FF.IdFromName, FF.PriceOf, FF.Print }
local items = { [16733] = { "Spaulders of Valor", 3, "INVTYPE_SHOULDER" }, [16731] = { "Helm of Valor", 3, "INVTYPE_HEAD" },
                [16735] = { "Bracers of Valor", 3, "INVTYPE_WRIST" }, [999] = { "Valorous Sword", 3, "INVTYPE_WEAPON" },
                [998] = { "Belt of Valor", 2, "INVTYPE_WAIST" } }
local worn = { [1] = 16731 }
local bags = { [0] = { 16733, 999, 998 } }
GetInventoryItemID = function(_, slot) return worn[slot] end
C_Container = { GetContainerNumSlots = function(b) return bags[b] and #bags[b] or 0 end,
                GetContainerItemInfo = function(b, i) return bags[b] and bags[b][i] and { itemID = bags[b][i] } end }
C_Item = nil
GetItemInfo = function(id) local e = items[id]; if e then return e[1], nil, e[2], nil, nil, nil, nil, nil, e[3] end end
UnitClass = function() return "Warrior", "WARRIOR" end
UnitLevel = function() return 58 end
FF.IdFromName = function(_, n) if n == "Belt of Valor" then return 16736 end end
FF.PriceOf = function(_, id) if id == 16736 then return 2500000 end return 0 end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local st = DS:Status("WARRIOR")
local parts = {}
for _, p in ipairs(st.pieces) do parts[#parts + 1] = p.label .. "=" .. (p.name or ("-" .. tostring(p.price))) end
DS_ST = st.set .. ":" .. st.have .. "|" .. table.concat(parts, ",")
DS.lastHave = nil
DS_FIRST = tostring(DS:Check())
bags[0][4] = 16735
DS_NEW = tostring(DS:Check())
DS_SAME = tostring(DS:Check())
lines = {}
DS:Command()
DS_CMD = table.concat(lines, "#")
s.dungeonSetTracker = false
DS.lastHave = 0
DS_OFF = tostring(DS:Check())
s.dungeonSetTracker = nil
DS.lastHave = nil
C_Container, C_Item, GetItemInfo, GetInventoryItemID, UnitClass, UnitLevel, FF.IdFromName, FF.PriceOf, FF.Print = unpack(old, 1, 9)
""")
print("dungeon set:", L("DS_ST"), "|", L("DS_NEW"))
assert L("DS_ST") == "Valor:2|Head=Helm of Valor,Shoulders=Spaulders of Valor,Chest=-nil,Wrist=-nil,Waist=-2500000,Hands=-nil,Legs=-nil,Feet=-nil", L("DS_ST")
assert L("DS_FIRST") == "nil" and L("DS_NEW") == "Dungeon set Valor: 3 of 8 pieces." and L("DS_SAME") == "nil" and L("DS_OFF") == "nil", L("DS_NEW")
assert "Legs: Baron Rivendare, Stratholme" in L("DS_CMD") and "Belt of Valor - world drop (auction house) - 250g" in L("DS_CMD"), L("DS_CMD")
# --- bag upgrade finder (switch bagUpgrade)
lua.execute("""
local BU = FlipForever.BagUpgrade
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_Container, FF.IdFromName, FF.PriceOf, FF.Print }
local sizes = { 16, 10, 14, 16 }
C_Container = { GetContainerNumSlots = function(b) return sizes[b] or 16 end }
local ids = { ["Woolen Bag"] = 1, ["Runecloth Bag"] = 2, ["Mageweave Bag"] = 3, ["Traveler's Backpack"] = 4 }
local prices = { [1] = 5000, [2] = 40000, [3] = 12000, [4] = 120000 }
FF.IdFromName = function(_, n) return ids[n] end
FF.PriceOf = function(_, id) return prices[id] end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local list, small = BU:Options()
local parts = {}
for _, o in ipairs(list) do parts[#parts + 1] = o.name .. ":" .. o.gain .. ":" .. o.per end
BU_OPT = small .. "|" .. table.concat(parts, ",")
BU_NOTE = tostring(BU:Check())
sizes[2] = 0
BU_EMPTY = BU:Options()[1].name
sizes[2], sizes[3] = 16, 16
BU_NONE = #BU:Options()
s.bagUpgrade = false
sizes[2] = 10
BU_OFF = tostring(BU:Check())
s.bagUpgrade = nil
C_Container, FF.IdFromName, FF.PriceOf, FF.Print = unpack(old, 1, 4)
""")
print("bag upgrade:", L("BU_OPT"), "|", L("BU_NOTE"))
assert L("BU_OPT") == "10|Mageweave Bag:2:6000,Runecloth Bag:4:10000,Traveler's Backpack:6:20000", L("BU_OPT")
assert L("BU_NOTE").startswith("Bag upgrade for your 10-slot bag: Mageweave Bag (12 slots, +2)") and L("BU_EMPTY") == "Woolen Bag", L("BU_NOTE")
assert L("BU_NONE") == 0 and L("BU_OFF") == "nil", (L("BU_NONE"), L("BU_OFF"))
# --- cooking skill-up guide (switch cookingGuide)
lua.execute("""
local CK = FlipForever.Cooking
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetNumSkillLines, GetSkillLineInfo, FF.Professions.Store, C_Item.GetItemCount, FF.Print, FF.PriceOf, C_Item.GetItemNameByID }
local rank = 130
GetNumSkillLines = function() return 2 end
GetSkillLineInfo = function(i) if i == 1 then return "Professions", true end return "Cooking", false, nil, rank, nil, nil, 150 end
local store = { Cooking = { skill = 130, max = 150, recipes = {
  { name = "Spice Bread", learned = true, diff = 3, mats = { { 30817, 1 }, { 2678, 1 } } },
  { name = "Crab Cake", learned = true, diff = 2, mats = { { 2674, 1 }, { 2678, 1 } } },
  { name = "Goblin Deviled Clams", learned = true, diff = 0, mats = { { 5504, 1 } } },
  { name = "Roast Raptor", learned = false, diff = 0, mats = {} } } } }
FF.Professions.Store = function() return store end
local bag = { [2674] = 4, [2678] = 2, [5504] = 0 }
C_Item.GetItemCount = function(id) return bag[id] or 0 end
C_Item.GetItemNameByID = function(id) return ({ [5504] = "Tangy Clam Meat" })[id] end
FF.PriceOf = function(_, id) return id == 5504 and 150 or nil end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local k = CK:Known()
local parts = {}
for _, r in ipairs(k) do parts[#parts + 1] = r.name .. ":" .. r.diff .. ":" .. r.make .. ":" .. #r.missing end
CK_KNOWN = table.concat(parts, ",")
local e, now = CK:Next(130, k)
CK_NEXT = e[1] .. ":" .. tostring(now)
e, now = CK:Next(171, k)
CK_LATER = e[1] .. ":" .. tostring(now)
bag[5504] = 3
CK_NOTE = tostring(CK:Note())
bag[5504] = 0
CK:Command()
CK_CMD = table.concat(lines, " / ")
rank = 150
CK_CAP = tostring(CK:Note())
store.Cooking.recipes[3].diff = 3
rank = 150
s.cookingGuide = false
CK_OFF = tostring(CK:Note())
s.cookingGuide = nil
GetNumSkillLines, GetSkillLineInfo, FF.Professions.Store, C_Item.GetItemCount, FF.Print, FF.PriceOf, C_Item.GetItemNameByID = unpack(old, 1, 7)
""")
print("cooking:", L("CK_KNOWN"), "|", L("CK_NEXT"), "|", L("CK_NOTE"))
assert L("CK_KNOWN") == "Goblin Deviled Clams:0:0:1,Crab Cake:2:2:0", L("CK_KNOWN")
assert L("CK_NEXT") == "Curiously Tasty Omelet:true" and L("CK_LATER") == "Roast Raptor:false", (L("CK_NEXT"), L("CK_LATER"))
assert L("CK_NOTE") == "Cooking 130/150: Goblin Deviled Clams still gives skill-ups (orange), you can make 3.", L("CK_NOTE")
assert "Goblin Deviled Clams (orange): missing 1x Tangy Clam Meat" in L("CK_CMD") and "Learn next: Curiously Tasty Omelet from a cooking supply vendor" in L("CK_CMD"), L("CK_CMD")
assert L("CK_CAP").startswith("Cooking 150/150: Goblin") and L("CK_OFF") == "nil", (L("CK_CAP"), L("CK_OFF"))
# --- profession cap reminder (switch profCapReminder)
lua.execute("""
local PC = FlipForever.ProfCap
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetNumSkillLines, GetSkillLineInfo, C_Map, GetNumTrainerServices, GetTrainerServiceSkillLine, UnitName, UnitLevel, FF.Arrow.SetTarget, FF.Print }
local skills = { { "Professions", true }, { "Tailoring", false, nil, 150, nil, nil, 150 }, { "Mining", false, nil, 60, nil, nil, 75 }, { "Cooking", false, nil, 225, nil, nil, 225 } }
GetNumSkillLines = function() return #skills end
GetSkillLineInfo = function(i) return unpack(skills[i], 1, 7) end
local px, py, pm = 0.5, 0.5, 1453
C_Map = { GetBestMapForUnit = function() return pm end,
  GetPlayerMapPosition = function() return { GetXY = function() return px, py end } end,
  GetMapInfo = function(m) return { name = m == 1453 and "Stormwind City" or "Ironforge" } end }
UnitName = function(u) return u == "npc" and NPCNAME or "Me" end
UnitLevel = function() return 18 end
GetNumTrainerServices = function() return 2 end
GetTrainerServiceSkillLine = function() return "Tailoring" end
FlipForeverDB.trainerSpots = nil
NPCNAME = "Far Tailor"; px, py = 0.9, 0.9
local rec = PC:Record()
NPCNAME = "Near Tailor"; px, py = 0.4, 0.4
PC:Record()
NPCNAME = "IF Tailor"; pm = 1455
PC:Record()
pm, px, py = 1453, 0.45, 0.45
PC_REC = tostring(rec and rec.Tailoring)
local capped = PC:Capped()
local parts = {}
for _, p in ipairs(capped) do parts[#parts + 1] = p.name .. ":" .. p.nextRank .. ":" .. p.level end
PC_CAPPED = table.concat(parts, ",")
PC_NEAR = (PC:Nearest("Tailoring"))
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local store = FF.Advisor:CharStore()
store.capNoted = nil
PC_FIRST = #(PC:Check() or {})
PC_AGAIN = tostring(PC:Check())
PC_LINES = table.concat(lines, " / ")
local arrow
FF.Arrow.SetTarget = function(_, m, x, y, label) arrow = label .. "@" .. m end
PC:Command()
PC_ARROW = tostring(arrow)
s.profCapReminder = false
store.capNoted = nil
PC_OFF = tostring(PC:Check())
s.profCapReminder = nil
store.capNoted = nil
FlipForeverDB.trainerSpots = nil
GetNumSkillLines, GetSkillLineInfo, C_Map, GetNumTrainerServices, GetTrainerServiceSkillLine, UnitName, UnitLevel, FF.Arrow.SetTarget, FF.Print = unpack(old, 1, 9)
""")
print("prof cap:", L("PC_CAPPED"), "|", L("PC_LINES"))
assert L("PC_REC") == "true" and L("PC_CAPPED") == "Tailoring:Expert:20,Cooking:Artisan:35" and L("PC_NEAR") == "Near Tailor", (L("PC_REC"), L("PC_CAPPED"), L("PC_NEAR"))
assert L("PC_FIRST") == 2 and L("PC_AGAIN") == "nil" and L("PC_OFF") == "nil", (L("PC_FIRST"), L("PC_AGAIN"))
assert "Tailoring 150/150: train Expert (up to 225) from level 20 - nearest trainer you met: Near Tailor, Stormwind City (40, 40)." in L("PC_LINES"), L("PC_LINES")
assert "Cooking 225/225: train Artisan (up to 300) from level 35 - from Dirge Quikcleave's quest in Gadgetzan." in L("PC_LINES") and "Gadgetzan. (/ff" not in L("PC_LINES") and L("PC_ARROW") == "Near Tailor@1453", (L("PC_LINES"), L("PC_ARROW"))
# --- lockout tracker (switch lockoutTracker)
lua.execute("""
local LO = FlipForever.Lockouts
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetNumSavedInstances, GetSavedInstanceInfo, RequestRaidInfo, FF.Print }
local inst = { { "Molten Core", 111, 3 * 86400 + 5 * 3600, 1, true, false, 0, true, 40, "Normal", 10, 4 } }
GetNumSavedInstances = function() return #inst end
GetSavedInstanceInfo = function(i) return unpack(inst[i], 1, 12) end
RequestRaidInfo = function() end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local store = FF.Advisor:CharStore()
store.lockouts = nil
LO_FIRST = tostring(LO:Save())
inst[2] = { "Zul'Gurub", 222, 2 * 3600 + 600, 1, true, false, 0, true, 20, "Normal", 10, 1 }
inst[3] = { "Old Raid", 333, 100, 1, false, false, 0, true, 20, "Normal", 0, 0 }
LO_NEW = table.concat(LO:Save() or {}, ",")
LO_NOTE = table.concat(lines, " / ")
LO_ORDER = store.lockouts.list[1].name .. "," .. store.lockouts.list[2].name .. "," .. #store.lockouts.list
local chars = FF:DB().chars
chars["Aalt"] = { lockouts = { list = { { name = "Onyxia's Lair", reset = time() + 4 * 86400, done = 1, total = 1 },
                                        { name = "Gone", reset = time() - 10 } } } }
local all = LO:All()
LO_ALL = #all .. ":" .. (all[1].char == UnitName("player") and "me" or all[1].char) .. ":" .. all[2].char .. ":" .. #all[2].list
lines = {}
LO:Command()
LO_CMD = table.concat(lines, " / ")
s.lockoutTracker = false
LO_OFF = tostring(LO:Save())
s.lockoutTracker = nil
chars["Aalt"] = nil
store.lockouts = nil
GetNumSavedInstances, GetSavedInstanceInfo, RequestRaidInfo, FF.Print = unpack(old, 1, 4)
""")
print("lockouts:", L("LO_NEW"), "|", L("LO_CMD"))
assert L("LO_FIRST") == "nil" and L("LO_NEW") == "Zul'Gurub" and L("LO_ORDER") == "Zul'Gurub,Molten Core,2", (L("LO_FIRST"), L("LO_NEW"), L("LO_ORDER"))
assert L("LO_NOTE").startswith("Saved to Zul'Gurub - it resets in 2 h ") and L("LO_NOTE").endswith(" min (/ff lockouts)."), L("LO_NOTE")
assert L("LO_ALL") == "2:me:Aalt:1" and L("LO_OFF") == "nil", L("LO_ALL")
assert "Zul'Gurub (1/10 bosses): resets in 2 h" in L("LO_CMD") and "Molten Core (4/10 bosses): resets in 3 d 5 h" in L("LO_CMD") and "Aalt: Onyxia's Lair (1/1 bosses): resets in " in L("LO_CMD"), L("LO_CMD")
_lc = _sqlite3.connect(":memory:")
_lc.executescript(_store.SCHEMA)
_engine.set_param(_lc, "R", "chars", {"B": {"lockouts": [{"name": "Molten Core", "reset": 2000, "done": 4, "total": 10}]},
                                      "A": {"lockouts": [{"name": "Zul'Gurub", "reset": 1500, "done": 0, "total": 10},
                                                         {"name": "Gone", "reset": 900}]}, "C": {}})
_lr = _engine.lockouts(_lc, now=1000)
print("lockouts app:", _lr)
assert [(r["char"], r["name"]) for r in _lr] == [("A", "Zul'Gurub"), ("B", "Molten Core")] and _lr[1]["done"] == 4, _lr
# --- honor tracker (switch honorTracker)
lua.execute("""
local HO = FlipForever.Honor
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetPVPThisWeekStats, GetPVPSessionStats, GetPVPLastWeekStats, UnitPVPRank, GetPVPRankInfo, GetPVPRankProgress, C_DateAndTime, FF.Print }
local rank = 6
GetPVPThisWeekStats = function() return 42, 1830 end
GetPVPSessionStats = function() return 7, 0 end
GetPVPLastWeekStats = function() return 30, 1, 900, 6 end
UnitPVPRank = function() return rank end
GetPVPRankInfo = function(id) return ({ [6] = "Corporal", [7] = "Sergeant" })[id], id - 4 end
GetPVPRankProgress = function() return 0.375 end
C_DateAndTime = { GetSecondsUntilWeeklyReset = function() return 2 * 86400 + 3 * 3600 end }
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local store = FF.Advisor:CharStore()
store.honor = nil
HO_FIRST = tostring(HO:Save())
rank = 7
HO_UP = tostring(HO:Save())
HO_NOTE = table.concat(lines, " / ")
local chars = FF:DB().chars
chars["Aalt"] = { honor = { hk = 3, honor = 50, rank = 0, progress = 0, reset = time() - 60 } }
chars["Bnone"] = { honor = { hk = 0, honor = 0, rank = 0, progress = 0 } }
local all = HO:All()
HO_ALL = #all .. ":" .. (all[1].char == UnitName("player") and "me" or all[1].char) .. ":" .. all[2].char
lines = {}
HO:Command()
HO_CMD = table.concat(lines, " / ")
s.honorTracker = false
HO_OFF = tostring(HO:Save())
s.honorTracker = nil
chars["Aalt"], chars["Bnone"] = nil, nil
store.honor = nil
GetPVPThisWeekStats, GetPVPSessionStats, GetPVPLastWeekStats, UnitPVPRank, GetPVPRankInfo, GetPVPRankProgress, C_DateAndTime, FF.Print = unpack(old, 1, 8)
""")
print("honor:", L("HO_CMD"))
assert L("HO_FIRST") == "nil" and L("HO_UP") == "Sergeant" and L("HO_NOTE") == "New PvP rank: Sergeant (/ff honor).", (L("HO_FIRST"), L("HO_UP"), L("HO_NOTE"))
assert L("HO_ALL") == "2:me:Aalt" and L("HO_OFF") == "nil", L("HO_ALL")
assert ": Sergeant, 37% to the next rank; this week 42 honorable kills, 1830 honor; reset in 2 d " in L("HO_CMD") and "Aalt: no rank yet; new week since " in L("HO_CMD"), L("HO_CMD")
_hc = _sqlite3.connect(":memory:")
_hc.executescript(_store.SCHEMA)
_engine.set_param(_hc, "R", "chars", {"B": {"honor": {"hk": 5, "honor": 100, "rank": 0, "rank_name": "", "progress": 0.1, "reset": 500, "last_hk": 0}},
                                      "A": {"honor": {"hk": 40, "honor": 1800, "rank": 7, "rank_name": "Sergeant", "progress": 0.5, "reset": 5000, "last_hk": 9}},
                                      "C": {"honor": {"hk": 0, "honor": 0, "rank": 0, "progress": 0, "last_hk": 0}}})
_hr = _engine.honor_status(_hc, now=1000)
print("honor app:", _hr)
assert [(r["char"], r["rank"], r["pct"], r["honor"]) for r in _hr] == [("A", "Sergeant", 50, 1800), ("B", "", 10, 0)] and _hr[1]["new_week"] and not _hr[0]["new_week"], _hr
# --- reputation turn-in finder (switch repTurnIn)
lua.execute("""
local RT = FlipForever.RepTurnIn
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetItemCount, UnitFactionGroup, FF.Reputation.Read, FF.PriceOf, FF.Print }
local have = { [14047] = 45, [12840] = 25, [21377] = 7, [2592] = 3 }
GetItemCount = function(id, bank) return bank and have[id] or 0 end
UnitFactionGroup = function() return "Alliance", "Alliance" end
FF.Reputation.Read = function() return { { f = "Stormwind", s = 8 }, { f = "Timbermaw Hold", s = 8 }, { f = "Argent Dawn", s = 5 } } end
FF.PriceOf = function(_, id) return id == 14047 and 100 or nil end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local list = RT:Find()
local parts = {}
for _, e in ipairs(list) do parts[#parts + 1] = e.name .. ":" .. e.turns .. ":" .. e.rep .. ":" .. tostring(e.exalted) end
RT_FIND = table.concat(parts, ",")
RT_CLOTH = list[1].faction
RT.noted = nil
RT_NOTE = tostring(RT:BankNote())
RT_AGAIN = tostring(RT:BankNote())
lines = {}
RT:Command()
RT_CMD = table.concat(lines, " / ")
s.repTurnIn = false
RT.noted = nil
RT_OFF = tostring(RT:BankNote())
s.repTurnIn = nil
RT.noted = nil
GetItemCount, UnitFactionGroup, FF.Reputation.Read, FF.PriceOf, FF.Print = unpack(old, 1, 5)
""")
print("rep turn-ins:", L("RT_FIND"), "|", L("RT_CMD"))
assert L("RT_FIND") == "Runecloth:2:700:false,Minion's Scourgestone:1:25:false,Deadwood Headdress Feather:1:150:true", L("RT_FIND")
assert L("RT_CLOTH") == "Ironforge, Darnassus, Gnomeregan Exiles", L("RT_CLOTH")
assert L("RT_NOTE") == "Reputation turn-ins you carry: Runecloth, Minion's Scourgestone (/ff turnins)." and L("RT_AGAIN") == "nil" and L("RT_OFF") == "nil", (L("RT_NOTE"), L("RT_AGAIN"))
assert "Runecloth x45: 2 turn-in(s), 700 reputation with Ironforge, Darnassus, Gnomeregan Exiles at the cloth quartermaster in each capital (repeatable) - they would sell for " in L("RT_CMD"), L("RT_CMD")
assert "Deadwood Headdress Feather x7: 1 turn-in(s), 150 reputation with Timbermaw Hold at Nafien at Timbermaw Hold's Felwood entrance - you are already Exalted, sell them instead." in L("RT_CMD"), L("RT_CMD")
# --- Darkmoon Faire helper (switch darkmoonHelper)
lua.execute("""
local DM = FlipForever.Darkmoon
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetItemCount, FF.PriceOf, FF.Print }
local function at(m, d) return time({ year = 2026, month = m, day = d, hour = 10 }) end
local a = DM:Schedule(at(12, 2))
local b = DM:Schedule(at(12, 8))
local c = DM:Schedule(at(12, 20))
DM_A = tostring(a.up) .. ":" .. date("%d %b", a.start) .. ":" .. a.place
DM_B = tostring(b.up) .. ":" .. date("%d %b", b.finish)
DM_C = tostring(c.up) .. ":" .. date("%d %b %Y", c.start) .. ":" .. c.place
local have = { [5134] = 12, [11590] = 6, [4363] = 4, [19182] = 3 }
GetItemCount = function(id, bank) return bank and have[id] or 0 end
FF.PriceOf = function(_, id) return ({ [5134] = 50, [11590] = 2000, [4363] = 300, [3240] = 10 })[id] end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local parts = {}
for _, e in ipairs(DM:Carried()) do parts[#parts + 1] = e.name .. ":" .. e.turns .. ":" .. e.tickets end
DM_CARRIED = table.concat(parts, ",")
parts = {}
for _, e in ipairs(DM:Cheapest(3)) do parts[#parts + 1] = e.name .. ":" .. e.per end
DM_CHEAP = table.concat(parts, ",")
local store = FF.Advisor:CharStore()
store.faireNoted = nil
DM_NOTE = tostring(DM:Note(at(12, 8)))
DM_AGAIN = tostring(DM:Note(at(12, 8)))
store.faireNoted = nil
DM_CLOSED = tostring(DM:Note(at(12, 20)))
DM:Command()
DM_CMD = table.concat(lines, " / ")
s.darkmoonHelper = false
DM_OFF = tostring(DM:Note(at(12, 9)))
s.darkmoonHelper = nil
store.faireNoted = nil
GetItemCount, FF.PriceOf, FF.Print = unpack(old, 1, 3)
""")
print("darkmoon:", L("DM_A"), "|", L("DM_C"), "|", L("DM_CHEAP"))
assert L("DM_A") == "false:06 Dec:Mulgore, near Thunder Bluff" and L("DM_B") == "true:13 Dec" and L("DM_C") == "false:03 Jan 2027:Elwynn Forest, south of Goldshire", (L("DM_A"), L("DM_B"), L("DM_C"))
assert L("DM_CARRIED") == "Mechanical Repair Kit:1:10,Small Furry Paw:2:2", L("DM_CARRIED")
assert L("DM_CHEAP") == "Coarse Weightstone:100,Small Furry Paw:250,Mechanical Repair Kit:1200", L("DM_CHEAP")
assert L("DM_NOTE") == "The Darkmoon Faire is up in Mulgore, near Thunder Bluff until 13 Dec (estimate). Your turn-ins are worth 12 ticket(s) (/ff faire)." and L("DM_AGAIN") == "nil" and L("DM_CLOSED") == "nil" and L("DM_OFF") == "nil", (L("DM_NOTE"), L("DM_AGAIN"))
assert "Turn-ins worth 12 ticket(s); you hold 3 ticket(s) already." in L("DM_CMD") and "Cheapest tickets: Coarse Weightstone, 10 for 1 ticket(s) - " in L("DM_CMD"), L("DM_CMD")
# --- alt profession overview (app setting alt_professions; the addon saves each character's skills)
lua.execute("""
local PC = FlipForever.ProfCap
local FF = FlipForever
local old = { GetNumSkillLines, GetSkillLineInfo }
local skills = { { "Professions", true }, { "Tailoring", false, nil, 150, nil, nil, 225 }, { "Skinning", false, nil, 80, nil, nil, 150 }, { "Swords", false, nil, 50, nil, nil, 100 } }
GetNumSkillLines = function() return #skills end
GetSkillLineInfo = function(i) return unpack(skills[i], 1, 7) end
local store = FF.Advisor:CharStore()
store.skills = nil
local list = PC:SaveSkills()
local parts = {}
for _, p in ipairs(store.skills or {}) do parts[#parts + 1] = p.n .. ":" .. p.r .. ":" .. p.m end
AP_SAVED = table.concat(parts, ",")
GetNumSkillLines = function() return 0 end
AP_EMPTY = tostring(PC:SaveSkills()) .. ":" .. #store.skills
store.skills = nil
GetNumSkillLines, GetSkillLineInfo = unpack(old, 1, 2)
""")
assert L("AP_SAVED") == "Tailoring:150:225,Skinning:80:150" and L("AP_EMPTY") == "nil:2", (L("AP_SAVED"), L("AP_EMPTY"))
_ac = _sqlite3.connect(":memory:")
_ac.executescript(_store.SCHEMA)
_engine.set_param(_ac, "R", "chars", {
    "Main": {"level": 60, "skills": [{"name": "Tailoring", "rank": 300, "max": 300}, {"name": "Alchemy", "rank": 250, "max": 300}]},
    "Alt": {"level": 30, "skills": [{"name": "Skinning", "rank": 150, "max": 150}, {"name": "First Aid", "rank": 100, "max": 150}]},
    "Bank": {"level": 5}})
_ap = _engine.alt_professions(_ac)
print("alt professions:", _ap)
assert len(_ap) == 1 and [c["char"] for c in _ap[0]["chars"]] == ["Main", "Alt"], _ap
assert [p["name"] for p in _ap[0]["chars"][1]["profs"]] == ["Skinning", "First Aid"], _ap
_g = {g["gap"]: g["fill"] for g in _ap[0]["gaps"]}
assert _g == {"Alchemy (Main) has no herbalism character": "learn Herbalism on Alt (free slot), or buy herbs at the auction house",
              "Skinning (Alt) feeds no crafter": "learn Leatherworking on Alt (free slot), or sell the goods at the auction house",
              "Tailoring with no enchanter to disenchant": "learn Enchanting on Alt (free slot)"}, _g
_engine.set_param(_ac, "R", "chars", {"Main": {"level": 60, "skills": [{"name": "Herbalism", "rank": 300, "max": 300}, {"name": "Alchemy", "rank": 300, "max": 300}]}})
assert _engine.alt_professions(_ac)[0]["gaps"] == [], _engine.alt_professions(_ac)
# --- world buff tracker (switch worldBuffs)
lua.execute("""
local WB = FlipForever.WorldBuffs
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitAura, GetTime, FF.Print }
local auras = { { "Power Word: Fortitude", nil, 0, nil, 1800, 1500, nil, nil, nil, 10938 },
                { "Rallying Cry of the Dragonslayer", nil, 0, nil, 7200, 1000 + 7000, nil, nil, nil, 22888 },
                { "Songflower Serenade", nil, 0, nil, 3600, 1000 + 200, nil, nil, nil, nil },
                { "Spirit of Zandalar", nil, 0, nil, 0, 0, nil, nil, nil, 24425 } }
UnitAura = function(_, i) if auras[i] then return unpack(auras[i], 1, 10) end end
GetTime = function() return 1000 end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local store = FF.Advisor:CharStore()
local list = WB:Read()
local parts = {}
for _, e in ipairs(list) do parts[#parts + 1] = e.name .. ":" .. (e.ends - time()) end
WB_READ = table.concat(parts, ",")
WB.warned = nil
WB_WARN = table.concat(WB:Check(time()) or {}, ",")
WB_AGAIN = tostring(WB:Check(time()))
WB_NOTE = table.concat(lines, " / ")
FF:DB().chars["Aalt"] = { worldBuffs = { list = { { name = "Warchief's Blessing", ends = time() + 3000 }, { name = "Gone", ends = time() - 5 } } } }
local all = WB:All()
WB_ALL = #all .. ":" .. (all[1].char == UnitName("player") and "me" or all[1].char) .. ":" .. all[2].char .. ":" .. #all[2].list
lines = {}
WB:Command()
WB_CMD = table.concat(lines, " / ")
s.worldBuffs = false
WB_OFF = tostring(WB:Save())
s.worldBuffs = nil
FF:DB().chars["Aalt"] = nil
store.worldBuffs = nil
WB.warned = nil
UnitAura, GetTime, FF.Print = unpack(old, 1, 3)
""")
print("world buffs:", L("WB_READ"), "|", L("WB_CMD"))
assert L("WB_READ") == "Songflower Serenade:200,Rallying Cry of the Dragonslayer:7000", L("WB_READ")
assert L("WB_WARN") == "Songflower Serenade" and L("WB_AGAIN") == "nil" and L("WB_NOTE") == "Songflower Serenade runs out in 3 min.", (L("WB_WARN"), L("WB_NOTE"))
assert L("WB_ALL") == "2:me:Aalt:1" and L("WB_OFF") == "nil", L("WB_ALL")
assert "Songflower Serenade (3 min left), Rallying Cry of the Dragonslayer (1 h 56 min left)" in L("WB_CMD") and "Aalt: Warchief's Blessing (50 min left)" in L("WB_CMD"), L("WB_CMD")
_wc = _sqlite3.connect(":memory:")
_wc.executescript(_store.SCHEMA)
_engine.set_param(_wc, "R", "chars", {"B": {"world_buffs": [{"name": "Songflower Serenade", "ends": 1500}]},
                                      "A": {"world_buffs": [{"name": "Rallying Cry of the Dragonslayer", "ends": 1200}, {"name": "Gone", "ends": 900}]}})
_wr = _engine.world_buffs(_wc, now=1000)
assert [(r["char"], r["name"]) for r in _wr] == [("A", "Rallying Cry of the Dragonslayer"), ("B", "Songflower Serenade")], _wr
# --- unknown recipe finder (switch recipeFinder)
lua.execute("""
local RF = FlipForever.RecipeFinder
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { C_Item, GetItemInfo, FF.ScannedPrices, FF.ProfCap.Professions, FF.Professions.Store, RF.Requirement, FF.PriceOf, FF.Print, FF.HasPrices }
local items = { [5771] = { "Pattern: Red Linen Bag", 2 }, [5772] = { "Pattern: Red Woolen Bag", 2 }, [4355] = { "Pattern: Icy Cloak", 2 },
                [7092] = { "Pattern: Hands of Darkness", 2 }, [2406] = { "Pattern: Fine Leather Gloves", 1 }, [2589] = { "Linen Cloth" } }
C_Item = {}
GetItemInfo = function(id)
  local e = items[id]
  if e then return e[1], nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, e[2] and 9 or 7, e[2] end
end
FF.ScannedPrices = function() return { [5771] = 300, [5772] = 1200, [4355] = 9000, [7092] = 500, [2406] = 100, [2589] = 10 } end
FF.ProfCap.Professions = function() return { { name = "Tailoring", rank = 120, max = 150 } } end
FF.Professions.Store = function() return { Tailoring = { recipes = { { name = "Red Linen Bag", learned = true } } } } end
local req = { [5772] = { 70 }, [4355] = { 200 }, [7092] = { 145 }, [5771] = { 70 } }
RF.Requirement = function(_, id) local r = req[id]; if r then return r[1], r[2] end end
local names = FF:DB().names
local oldName = names[5764]
names[5764] = "Red Woolen Bag"
FF.PriceOf = function(_, id) return id == 5764 and 2500 or nil end
FF.HasPrices = function() return true end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local parts = {}
for _, e in ipairs(RF:Find()) do parts[#parts + 1] = e.name .. ":" .. tostring(e.skill) .. ":" .. tostring(e.makesPrice) end
RF_FIND = table.concat(parts, ",")
RF.noted = nil
RF_NOTE = tostring(RF:Note())
RF_AGAIN = tostring(RF:Note())
lines = {}
RF:Command()
RF_CMD = table.concat(lines, " / ")
RF_TEACH = tostring(RF:Teaches("Recipe: Elixir of Wisdom")) .. ":" .. tostring(RF:Teaches("Linen Cloth"))
s.recipeFinder = false
RF.noted = nil
RF_OFF = tostring(RF:Note())
s.recipeFinder = nil
RF.noted = nil
names[5764] = oldName
C_Item, GetItemInfo, FF.ScannedPrices, FF.ProfCap.Professions, FF.Professions.Store, RF.Requirement, FF.PriceOf, FF.Print, FF.HasPrices = unpack(old, 1, 9)
""")
print("recipe finder:", L("RF_FIND"), "|", L("RF_CMD"))
assert L("RF_FIND") == "Pattern: Red Woolen Bag:70:2500", L("RF_FIND")
assert L("RF_NOTE").startswith("1 recipe(s) you can learn are in your latest scan, from ") and L("RF_AGAIN") == "nil" and L("RF_OFF") == "nil", (L("RF_NOTE"), L("RF_AGAIN"))
assert L("RF_CMD").startswith("Pattern: Red Woolen Bag for ") and "(Tailoring 70) - Red Woolen Bag sells for " in L("RF_CMD"), L("RF_CMD")
assert L("RF_TEACH") == "Elixir of Wisdom:nil", L("RF_TEACH")
lua.execute("""
local RF = FlipForever.RecipeFinder
local old = C_TooltipInfo
C_TooltipInfo = { GetItemByID = function(id)
  if id == 1 then return { lines = { { leftText = "Pattern: Red Woolen Bag" }, { leftText = "Requires Tailoring (70)" } } } end
  return { lines = { { leftText = "Recipe: Elixir" }, { leftText = "Requires First Aid (150)" }, { leftText = "Already known" } } }
end }
RF.cache = {}
local a, ak = RF:Requirement(1, "Tailoring")
local b, bk = RF:Requirement(2, "First Aid")
RF_REQ = tostring(a) .. ":" .. tostring(ak) .. "," .. tostring(b) .. ":" .. tostring(bk)
RF.cache = {}
C_TooltipInfo = old
""")
assert L("RF_REQ") == "70:nil,150:true", L("RF_REQ")
# --- pre-raid gear list (switch preRaidList)
lua.execute("""
local PR = FlipForever.PreRaid
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { UnitClass, FF.DungeonSet.Status, FF.DungeonSet.Items, C_Item, GetItemInfo, FF.IdFromName, FF.PriceOf, FF.Print }
UnitClass = function() return "Warrior", "WARRIOR" end
FF.DungeonSet.Status = function() return { set = "Valor", have = 1, pieces = {
  { label = "Head", name = "Helm of Valor", from = "Darkmaster Gandling, Scholomance" },
  { label = "Wrist", want = "Bracers of Valor", price = 5000, from = "world drop (auction house)" } } } end
FF.DungeonSet.Items = function() return { 1, 2 } end
C_Item = {}
GetItemInfo = function(id) return ({ [1] = "Hand of Justice", [2] = "Linen Cloth" })[id] end
FF.IdFromName = function(_, n) return n == "Lionheart Helm" and 99 or nil end
FF.PriceOf = function(_, id) return id == 99 and 3000000 or nil end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local store = FF.Advisor:CharStore()
store.preRaidRole = nil
local l = PR:List()
PR_LIST = l.role .. ":" .. l.set .. ":" .. l.have .. "/" .. l.total
PR:Command("")
PR_CMD = table.concat(lines, " / ")
lines = {}
PR:Command("healer")
PR_HEAL = PR:Role() .. ":" .. table.concat(lines, " / ")
lines = {}
PR:Command("tank")
PR_BAD = table.concat(lines, " / ") .. ":" .. PR:Role()
s.preRaidList = false
lines = {}
PR:Command("")
PR_OFF = table.concat(lines, " / ")
s.preRaidList = nil
store.preRaidRole = nil
UnitClass, FF.DungeonSet.Status, FF.DungeonSet.Items, C_Item, GetItemInfo, FF.IdFromName, FF.PriceOf, FF.Print = unpack(old, 1, 8)
""")
print("pre-raid:", L("PR_LIST"), "|", L("PR_CMD"))
assert L("PR_LIST") == "physical:Valor:2/9", L("PR_LIST")
assert L("PR_CMD").startswith("Pre-raid gear (physical, Valor set): you have 2 of 9.") and "  Wrist: Bracers of Valor - world drop (auction house) (" in L("PR_CMD"), L("PR_CMD")
assert "  Head: Lionheart Helm - crafted by blacksmiths (instead of the set helm) (300g" in L("PR_CMD") and "You have: Helm of Valor, Hand of Justice." in L("PR_CMD"), L("PR_CMD")
assert L("PR_HEAL").startswith("healer:Pre-raid gear (healer, Valor set): you have 1 of 5.") and "Truefaith Vestments" in L("PR_HEAL"), L("PR_HEAL")
assert L("PR_BAD") == "Roles: physical, caster, healer.:healer" and L("PR_OFF") == "The pre-raid gear list is off (Settings, Features).", (L("PR_BAD"), L("PR_OFF"))
# --- dungeon run profit tracker (switch dungeonRuns)
lua.execute("""
local DR = FlipForever.DungeonRuns
local FF = FlipForever
local s = FlipForeverDB.settings
local old = { GetInstanceInfo, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, GetMoney, FF.PriceOf, FF.VendorPrice, FF.Print }
local where, kind = "Stratholme", "party"
GetInstanceInfo = function() return where, kind end
local money = 10000
GetMoney = function() return money end
local slots = { { "|Hitem:12811:0|h[Righteous Orb]|h", 1 }, { "|Hitem:14047:0|h[Runecloth]|h", 3 } }
GetNumLootItems = function() return #slots end
GetLootSlotLink = function(i) return slots[i][1] end
GetLootSlotInfo = function(i) return nil, nil, slots[i][2] end
FF.PriceOf = function(_, id) return id == 12811 and 50000 or nil end
FF.VendorPrice = function(_, id) return id == 14047 and 100 or nil end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local runs = FF:DB().runs
FF:DB().runs = {}
DR.cur = nil
DR:Update(1000)
DR:LootOpened()
money = 13000
DR:SlotCleared(1)
DR:SlotCleared(2)
DR:SlotCleared(2)
DR:LootClosed()
where, kind = "Eastern Plaguelands", "none"
DR:Update(1000 + 1500)
DR_LEFT = tostring(DR.cur and DR.cur.left)
where, kind = "Stratholme", "party"
DR:Update(1000 + 1700)
DR_RESUMED = tostring(DR.cur and DR.cur.left)
where, kind = "Eastern Plaguelands", "none"
DR:Update(1000 + 2400)
DR:Update(1000 + 2400 + 901)
DR_NOTE = table.concat(lines, " / ")
local r = FF:DB().runs[1]
DR_RUN = r.d .. ":" .. r.secs .. ":" .. r.gold .. ":" .. r.loot .. ":" .. r.items
FF:DB().runs[2] = { d = "Scholomance", c = "Me", t = 1, secs = 3600, gold = 100000, loot = 0, items = 0 }
local parts = {}
for _, e in ipairs(DR:Summary()) do parts[#parts + 1] = e.d .. ":" .. e.runs .. ":" .. e.perHour end
DR_SUM = table.concat(parts, ",")
lines = {}
DR:Command()
DR_CMD = table.concat(lines, " / ")
DR.cur = nil
where, kind = "Scholomance", "party"
DR:Update(5000)
where, kind = "Stratholme", "party"
DR:Update(5030)
DR_SHORT = #FF:DB().runs .. ":" .. DR.cur.d
DR.cur = nil
FF:DB().runs = runs
GetInstanceInfo, GetNumLootItems, GetLootSlotLink, GetLootSlotInfo, GetMoney, FF.PriceOf, FF.VendorPrice, FF.Print = unpack(old, 1, 8)
""")
print("dungeon runs:", L("DR_RUN"), "|", L("DR_SUM"), "|", L("DR_NOTE"))
assert L("DR_LEFT") == "2500" and L("DR_RESUMED") == "nil", (L("DR_LEFT"), L("DR_RESUMED"))
assert L("DR_RUN") == "Stratholme:2400:3000:50300:4", L("DR_RUN")
assert L("DR_NOTE").startswith("Stratholme run: 40 min, ") and " per hour (/ff runs)." in L("DR_NOTE"), L("DR_NOTE")
assert L("DR_SUM") == "Scholomance:1:100000,Stratholme:1:79950", L("DR_SUM")
assert "Stratholme: 1 run(s), 40 min on average, " in L("DR_CMD") and L("DR_SHORT") == "2:Stratholme", (L("DR_CMD"), L("DR_SHORT"))
_dc = _sqlite3.connect(":memory:")
_dc.executescript(_store.SCHEMA)
_engine.set_param(_dc, "R", "chars", {"Me": {}})
_engine.set_param(_dc, "R", "dungeon_runs", [{"d": "Stratholme", "secs": 1800, "gold": 10000, "loot": 20000},
                                             {"d": "Stratholme", "secs": 3600, "gold": 0, "loot": 30000},
                                             {"d": "Scholomance", "secs": 3600, "gold": 100000, "loot": 0}])
_dr = _engine.dungeon_runs(_dc)
assert [(r["dungeon"], r["runs"], r["per_hour"], r["secs"]) for r in _dr] == [("Scholomance", 1, 100000, 3600), ("Stratholme", 2, 40000, 2700)], _dr

# --- experience per hour (switch xpPerHour)
lua.execute("""
local XR, LV, FF = FlipForever.XpRate, FlipForever.Leveling, FlipForever
local old = { UnitLevel, NOW, FF.Print }
local XP, XPMAX, LVL = 1000, 10000, 20
UnitXP = function() return XP end
UnitXPMax = function() return XPMAX end
UnitLevel = function() return LVL end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
NOW = 1000
LV:Start()
XR:Reset()
XR_EMPTY = XR:Part()
-- 30 minutes: two quests (1,000 XP each) and ten kills (100 each)
NOW = 2800
Fire("QUEST_TURNED_IN", 101, 1000, 0)
Fire("QUEST_TURNED_IN", 102, 1000, 0)
for i = 1, 10 do Fire("CHAT_MSG_COMBAT_XP_GAIN", "x") end
XP = 4000
Fire("PLAYER_XP_UPDATE")
XR_PART = XR:Part()
XR_LINE = LV:Line()
XR:Command()
XR_CMD = table.concat(lines, " / ")
FlipForeverDB.settings.xpPerHour = false
XR_OFF = XR:Part()
lines = {}
XR:Command()
XR_OFFCMD = lines[1]
FlipForeverDB.settings.xpPerHour = nil
UnitLevel, NOW, FF.Print = old[1], old[2], old[3]
UnitXP, UnitXPMax = nil, nil
XR:Reset()
""")
print("xp per hour:", L("XR_CMD"))
assert L("XR_EMPTY") == "" and L("XR_PART") == "67% from quests" and "67% from quests" in L("XR_LINE"), (L("XR_PART"), L("XR_LINE"))
assert "Experience this session: 3,000 in 30 min - 6,000 per hour." in L("XR_CMD"), L("XR_CMD")
assert "From quests: 2,000 (2 quest(s)); from kills and the rest: 1,000 (10 kill(s))." in L("XR_CMD"), L("XR_CMD")
assert "Level 21: 6,000 XP to go - in 1 h 0 min at this pace, about 60 kills, about 6 quests." in L("XR_CMD"), L("XR_CMD")
assert L("XR_OFF") == "" and "is off" in L("XR_OFFCMD"), L("XR_OFFCMD")

# --- training cost planner (switch trainingPlanner)
lua.execute("""
local TR, FF = FlipForever.Training, FlipForever
local old = { UnitName, UnitLevel, GetMoney, GetNumSkillLines, GetSkillLineInfo, GetNumTrainerServices, GetTrainerServiceInfo,
              GetTrainerServiceCost, GetTrainerServiceLevelReq, IsTradeskillTrainer, FF.Print }
UnitName = function() return "Trainee" end
UnitLevel = function() return 20 end
GetMoney = function() return 100000 end
local skills = { { "Professions", true }, { "Alchemy", false, 140, 150 }, { "Cooking", false, 75, 75 } }
GetNumSkillLines = function() return #skills end
GetSkillLineInfo = function(i) local s = skills[i]; return s[1], s[2], nil, s[3], nil, nil, s[4] end
local svc = { { "Fireball", "Rank 5", "available", 18000, 20 }, { "Frost Nova", "Rank 2", "unavailable", 20000, 26 },
              { "Blink", "", "used", 0, 20 }, { "Flamestrike", "Rank 5", "unavailable", 50000, 40 } }
GetNumTrainerServices = function() return #svc end
GetTrainerServiceInfo = function(i) return svc[i][1], svc[i][2], svc[i][3] end
GetTrainerServiceCost = function(i) return svc[i][4] end
GetTrainerServiceLevelReq = function(i) return svc[i][5] end
IsTradeskillTrainer = function() return false end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local saved = FF:DB().training
FF:DB().training = nil
local p = TR:Plan(30)
TR_EST = p.spells .. ":" .. p.total .. ":" .. tostring(p.exact)
local r = {}
for _, x in ipairs(p.ranks) do r[#r + 1] = x.prof .. " " .. x.rank .. " " .. x.level end
TR_RANKS = table.concat(r, ",")
TR:Record()
p = TR:Plan(30)
TR_EXACT = p.spells .. ":" .. p.total .. ":" .. #TR:Spells() .. ":" .. p.levels[20].cost .. ":" .. p.levels[26].cost
TR:LevelUp(20)
TR_NOTE = lines[1]
lines = {}
TR:Command("10")
TR_CMD = table.concat(lines, " / ")
IsTradeskillTrainer = function() return true end
FF:DB().training = nil
TR:Record()
TR_PROF = tostring(TR:Spells())
FlipForeverDB.settings.trainingPlanner = false
lines = {}
TR:Command("")
TR_OFF = lines[1]
FlipForeverDB.settings.trainingPlanner = nil
FF:DB().training = saved
UnitName, UnitLevel, GetMoney, GetNumSkillLines, GetSkillLineInfo, GetNumTrainerServices, GetTrainerServiceInfo,
  GetTrainerServiceCost, GetTrainerServiceLevelReq, IsTradeskillTrainer, FF.Print = unpack(old, 1, 11)
""")
print("training:", L("TR_CMD"))
assert L("TR_EST") == "171000:321000:false" and L("TR_RANKS") == "Cooking Journeyman 10,Alchemy Expert 20", (L("TR_EST"), L("TR_RANKS"))
assert L("TR_EXACT") == "38000:188000:3:18000:20000", L("TR_EXACT")
assert L("TR_NOTE").startswith("Training at level 20 costs ") and " short (/ff training)." in L("TR_NOTE"), L("TR_NOTE")
assert L("TR_CMD").startswith("Training up to level 30: ") and "Level 20: " in L("TR_CMD") and " - ready now" in L("TR_CMD"), L("TR_CMD")
assert "Level 26: " in L("TR_CMD") and "Alchemy Expert (level 20): " in L("TR_CMD") and "Flamestrike" not in L("TR_CMD"), L("TR_CMD")
assert L("TR_PROF") == "nil" and "is off" in L("TR_OFF"), (L("TR_PROF"), L("TR_OFF"))

# --- dungeon entrance finder (switch entranceFinder)
lua.execute("""
local EN, FF = FlipForever.Entrance, FlipForever
local old = { UnitLevel, FF.Print, FF.Arrow and FF.Arrow.SetTarget }
local lines, target = {}, nil
FF.Print = function(_, t) lines[#lines + 1] = t end
if FF.Arrow then FF.Arrow.SetTarget = function(_, m, x, y, label) target = m .. ":" .. x .. ":" .. y .. ":" .. label end end
UnitLevel = function() return 20 end
EN_FIND = table.concat({ EN:Find("wc")[1], EN:Find("Deadmines")[1], EN:Find("  BRD ")[1], EN:Find("scarlet")[1],
  EN:Find("spire")[1], EN:Find("maul")[1], tostring(EN:Find("zzz")), tostring(EN:Find("")) }, ",")
EN:Command("wc")
EN_CMD, EN_TARGET = lines[1], tostring(target)
lines = {}
EN:Command("")
EN_LIST = lines[1]
lines = {}
EN:Command("nowhere")
EN_NONE = lines[1]
local bad = {}
for _, d in ipairs(EN.LIST) do
  if not EN.MAPS[d[5]] or d[6] <= 0 or d[6] >= 100 or d[7] <= 0 or d[7] >= 100 or d[3] > d[4] then bad[#bad + 1] = d[1] end
end
EN_BAD = table.concat(bad, ",")
FlipForeverDB.settings.entranceFinder = false
lines = {}
EN:Command("wc")
EN_OFF = lines[1]
FlipForeverDB.settings.entranceFinder = nil
UnitLevel, FF.Print = old[1], old[2]
if FF.Arrow then FF.Arrow.SetTarget = old[3] end
""")
print("entrance:", L("EN_CMD"), "|", L("EN_LIST"))
assert L("EN_FIND") == "Wailing Caverns,The Deadmines,Blackrock Depths,Scarlet Monastery,Blackrock Spire,Dire Maul,nil,nil", L("EN_FIND")
assert L("EN_CMD").startswith("Wailing Caverns (levels 17-24): The Barrens, 46, 36. ") and L("EN_TARGET") == "1413:0.46:0.36:Wailing Caverns", (L("EN_CMD"), L("EN_TARGET"))
assert "Wailing Caverns (17-24)" in L("EN_LIST") and "Shadowfang Keep (20-26)" in L("EN_LIST") and "Ragefire" not in L("EN_LIST"), L("EN_LIST")
assert "No dungeon found for 'nowhere'" in L("EN_NONE") and L("EN_BAD") == "" and "is off" in L("EN_OFF"), (L("EN_NONE"), L("EN_BAD"), L("EN_OFF"))

# --- enchant planner (switch enchantPlanner)
lua.execute("""
local EP, FF = FlipForever.EnchantPlanner, FlipForever
local old = { UnitLevel, GetInventoryItemLink, GetItemInfo, FF.PriceOf, FF.Print, FF.Professions.Store }
UnitLevel = function() return 55 end
local gear = { [9] = "|Hitem:100:0:0:0|h[Bracers]|h", [5] = "|Hitem:101:1891:0:0|h[Robe]|h", [16] = "|Hitem:102:0:0:0|h[Axe]|h" }
GetInventoryItemLink = function(_, slot) return gear[slot] end
GetItemInfo = function(link) if link:find("item:102:") then return "Axe", link, 3, 50, 50, "Weapon", "Axe", 1, "INVTYPE_2HWEAPON" end return "x", link, 2, 50, 50, "Armor", "Cloth", 1, "INVTYPE_WRIST" end
local prices = { [11137] = 1000, [11176] = 2000, [11175] = 5000, [16204] = 3000, [7080] = 10000, [11178] = 20000, [14343] = 30000,
  [14344] = 50000, [16203] = 40000, [11083] = 500, [11084] = 2000, [11139] = 3000 }
FF.PriceOf = function(_, id) return prices[id] end
FF.Professions.Store = function() return { Enchanting = { recipes = { { name = "Enchant Bracer - Strength", mats = { { 11137, 3 } } } } } } end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local plan = EP:Plan()
local parts = {}
for i = 1, 4 do parts[#parts + 1] = plan[i].name .. ":" .. tostring(plan[i].perPoint) end
EP_TOP = table.concat(parts, ",")
local slots, last = {}, plan[#plan]
for _, e in ipairs(plan) do slots[e.slot] = true end
EP_SLOTS = tostring(slots.Wrist) .. tostring(slots["Two-hand"]) .. tostring(slots.Weapon) .. tostring(slots.Chest) .. tostring(slots.Feet)
EP_LAST = last.name .. ":" .. tostring(last.enchanted)
EP_AGI = 0
for _, e in ipairs(plan) do if e.name:find("2H Weapon %- Agility") then EP_AGI = 1 end end
EP:Command()
EP_CMD = table.concat(lines, " / ")
UnitLevel = function() return 10 end
lines = {}
EP:Command()
EP_LOW = lines[1]
UnitLevel, GetInventoryItemLink, GetItemInfo, FF.PriceOf, FF.Print, FF.Professions.Store = unpack(old, 1, 6)
""")
print("enchants:", L("EP_CMD")[:300])
assert L("EP_TOP") == "Enchant Bracer - Lesser Strength:333,Enchant 2H Weapon - Lesser Impact:583,Enchant Bracer - Strength:600,Enchant 2H Weapon - Impact:700", L("EP_TOP")
assert L("EP_SLOTS") == "truetruenil" + "truenil", L("EP_SLOTS")
assert L("EP_LAST").endswith(":true") and L("EP_AGI") == 0, (L("EP_LAST"), L("EP_AGI"))
assert L("EP_CMD").startswith("Not enchanted: Two-hand, Wrist. / ") and "Bracer - Lesser Strength, +3 Strength - " in L("EP_CMD"), L("EP_CMD")
assert " (slot already enchanted)" in L("EP_CMD") and "No enchants for your gear at your level yet" in L("EP_LOW"), L("EP_LOW")

# --- battleground marks tracker (switch bgMarks)
lua.execute("""
local BM, FF = FlipForever.BgMarks, FlipForever
local old = { UnitName, UnitLevel, GetItemCount, FF.Print }
local counts = { [20558] = 7, [20559] = 3, [20560] = 0 }
UnitName = function() return "Marker" end
UnitLevel = function() return 45 end
GetItemCount = function(id, bank) return bank and counts[id] or 0 end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local db = FF:DB()
db.chars = db.chars or {}
local keep = { db.chars.Marker, db.chars.Alt, db.chars.Empty }
db.chars.Alt = { marks = { wsg = 1, ab = 2, av = 4, level = 60 } }
db.chars.Empty = { marks = { wsg = 0, ab = 0, av = 0, level = 30 } }
local r = BM:Save()
BM_SAVE = r.wsg .. ":" .. r.ab .. ":" .. r.av .. ":" .. r.level
local function br(l) local t = {} for _, b in ipairs(BM:Brackets(l)) do t[#t + 1] = b.name .. " " .. b.low .. "-" .. b.high end return table.concat(t, ",") end
BM_BR = br(5) .. "|" .. br(45) .. "|" .. br(55) .. "|" .. br(60)
local per, sets = BM:TurnIns(db.chars.Alt.marks)
BM_TURN = per.wsg .. per.ab .. per.av .. ":" .. sets
BM:Command()
BM_CMD = table.concat(lines, " / ")
FlipForeverDB.settings.bgMarks = false
lines = {}
BM:Command()
BM_OFF = lines[1]
FlipForeverDB.settings.bgMarks = nil
db.chars.Marker, db.chars.Alt, db.chars.Empty = keep[1], keep[2], keep[3]
UnitName, UnitLevel, GetItemCount, FF.Print = unpack(old, 1, 4)
""")
print("bg marks:", L("BM_CMD"))
assert L("BM_SAVE") == "7:3:0:45" and L("BM_TURN") == "001:1", (L("BM_SAVE"), L("BM_TURN"))
assert L("BM_BR") == "|Warsong Gulch 40-49,Arathi Basin 40-49|Warsong Gulch 50-59,Arathi Basin 50-59,Alterac Valley 51-60|Warsong Gulch 60-60,Arathi Basin 60-60,Alterac Valley 60-60", L("BM_BR")
assert L("BM_CMD").startswith("Your battlegrounds: Warsong Gulch 40-49, Arathi Basin 40-49. /   Marker (45): Warsong 7, Arathi 3, Alterac 0 - turn-ins of 3: 2 Warsong Gulch, 1 Arathi Basin / "), L("BM_CMD")
assert "Alt (60): Warsong 1, Arathi 2, Alterac 4 - turn-ins of 3: 1 Alterac Valley; 1 set(s) of one of each" in L("BM_CMD") and "Empty" not in L("BM_CMD"), L("BM_CMD")
assert "is off" in L("BM_OFF"), L("BM_OFF")

# --- elixir and flask timer (switch elixirTimer)
lua.execute("""
local EL, FF = FlipForever.Elixirs, FlipForever
local old = { UnitAura, GetTime, IsInInstance, FF.Print }
local T = 1000
GetTime = function() return T end
local auras = { { "Power Word: Fortitude", 1800 }, { "Flask of the Titans", 7000 }, { "Elixir of the Mongoose", 100 },
                { "Well Fed", 900 }, { "Health II", 3000 }, { "Shadowform", 0 } }
UnitAura = function(_, i) local a = auras[i]; if not a then return nil end; return a[1], nil, nil, nil, 0, a[2] > 0 and (T + a[2]) or 0 end
local inst = false
IsInInstance = function() return inst, inst and "raid" or "none" end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local parts = {}
for _, e in ipairs(EL:Read()) do parts[#parts + 1] = e.name .. ":" .. e.kind .. ":" .. e.left end
EL_READ = table.concat(parts, ",")
EL.warned = nil
EL_OUTSIDE = tostring(EL:Check())
inst = true
EL_IN = table.concat(EL:Check() or {}, ",")
EL_AGAIN = tostring(EL:Check())
EL_NOTE = lines[1]
lines = {}
EL:Command()
EL_CMD = lines[1]
auras = {}
lines = {}
EL:Command()
EL_NONE = lines[1]
UnitAura, GetTime, IsInInstance, FF.Print = unpack(old, 1, 4)
""")
print("elixirs:", L("EL_CMD"))
assert L("EL_READ") == "Elixir of the Mongoose:elixir:100,Well Fed:food:900,Health II:elixir:3000,Flask of the Titans:flask:7000", L("EL_READ")
assert L("EL_OUTSIDE") == "nil" and L("EL_IN") == "Elixir of the Mongoose" and L("EL_AGAIN") == "nil", (L("EL_OUTSIDE"), L("EL_IN"), L("EL_AGAIN"))
assert L("EL_NOTE") == "Elixir of the Mongoose runs out in 1 min - time to drink or eat again.", L("EL_NOTE")
assert L("EL_CMD").startswith("Active: Elixir of the Mongoose (elixir, 1 min left), Well Fed (food, 15 min left)") and "Flask of the Titans (flask, 1 h 56 min left)" in L("EL_CMD"), L("EL_CMD")
assert L("EL_NONE") == "No elixir, flask or food buff on you.", L("EL_NONE")

# --- crafting skill-up planner (switch skillUpPlanner)
lua.execute("""
local SU, FF, P = FlipForever.SkillUp, FlipForever, FlipForever.Professions
local old = { P.Store, P.Plan, FF.Print }
local store = { Tailoring = { skill = 130, max = 150, recipes = {} }, Alchemy = { skill = 75, max = 75, recipes = {} },
                Cooking = { skill = 10, max = 75, recipes = {} } }
P.Store = function() return store end
P.Plan = function(_, name)
  local d = store[name]
  if name ~= "Tailoring" then return {}, d end
  return {
    { recipe = { name = "Azure Silk Hood" }, chance = 0.5, perPoint = 1500, unknown = false, learnable = false },
    { recipe = { name = "Bolt of Silk Cloth" }, chance = 1, perPoint = 500, unknown = false, learnable = false },
    { recipe = { name = "Silk Headband" }, chance = 1, perPoint = 1000, unknown = false, learnable = true },
    { recipe = { name = "Mystery" }, chance = 1, perPoint = 1, unknown = true, learnable = false },
  }, d
end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local r = SU:Route("Tailoring")
SU_ROUTE = r.points .. ":" .. r.low .. ":" .. r.high .. ":" .. r.top[1].name .. ":" .. r.top[3].crafts .. ":" .. tostring(r.top[2].learn)
local n = 0
for _ in pairs(SU:Saved()) do n = n + 1 end
SU_SAVED = n
SU:Command("")
SU_ALL = table.concat(lines, " / ")
lines = {}
SU:Command("tail")
SU_TAIL = table.concat(lines, " / ")
-- three points from the cap: crafts for three points
store.Tailoring.skill = 147
r = SU:Route("Tailoring")
SU_NEAR = r.next .. ":" .. r.top[3].crafts
-- a German client names the professions in German
local oldTS = C_TradeSkillUI
C_TradeSkillUI = { GetTradeSkillDisplayName = function(id) return ({ [197] = "Schneiderei", [185] = "Kochkunst" })[id] end }
store = { Schneiderei = store.Tailoring, Kochkunst = store.Cooking }
SU_DE = ""
for name in pairs(SU:Saved()) do SU_DE = SU_DE .. name end
local oldSkill = { GetNumSkillLines, GetSkillLineInfo }
GetNumSkillLines = function() return 2 end
GetSkillLineInfo = function(i) return i == 1 and "Schneiderei" or "Schwerter", false, nil, 150, nil, nil, 150 end
local pc = FF.ProfCap:Capped()
PC_DE = #pc .. ":" .. pc[1].name .. ":" .. FF.ProfCap:Line(pc[1])
GetNumSkillLines, GetSkillLineInfo = oldSkill[1], oldSkill[2]
C_TradeSkillUI = oldTS
store = {}
lines = {}
SU:Command("")
SU_NONE = lines[1]
P.Store, P.Plan, FF.Print = old[1], old[2], old[3]
""")
print("skill-up:", L("SU_ALL"))
assert L("SU_ROUTE") == "20:10000:20000:Bolt of Silk Cloth:20:true" and L("SU_SAVED") == 2, (L("SU_ROUTE"), L("SU_SAVED"))
assert L("SU_ALL").startswith("Alchemy 75/75: at the cap of this rank") and "Tailoring 130/150: 20 points to 150, about " in L("SU_ALL"), L("SU_ALL")
assert "Silk Headband (learn at the trainer): " in L("SU_ALL") and "Mystery" not in L("SU_ALL") and "Cooking" not in L("SU_ALL"), L("SU_ALL")
assert L("SU_TAIL").startswith("Tailoring 130/150") and "Alchemy" not in L("SU_TAIL"), L("SU_TAIL")
assert L("SU_NEAR") == "3:6" and L("SU_DE") == "Schneiderei", (L("SU_NEAR"), L("SU_DE"))
assert L("PC_DE").startswith("1:Tailoring:Schneiderei 150/150"), L("PC_DE")
assert "Open your crafting profession's window once" in L("SU_NONE"), L("SU_NONE")

# --- talent reset cost tracker (switch talentResetCost)
lua.execute("""
local RS, FF = FlipForever.Respec, FlipForever
local old = { UnitName, UnitCharacterPoints, FF.Print }
local pts = 0
UnitName = function() return "Resetter" end
UnitCharacterPoints = function() return pts end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local db = FF:DB()
db.chars = db.chars or {}
local keep = { db.chars.Resetter, db.chars.OldAlt }
db.chars.Resetter = nil
db.chars.OldAlt = { respec = { price = 300000, t = time() - 65 * 86400 } }
RS_AFTER = RS:After(10000) .. ":" .. RS:After(50000) .. ":" .. RS:After(500000)
RS_DECAY = RS:Decay(200000, 0, 65 * 86400) .. ":" .. RS:Decay(150000, 0, 100 * 86400) .. ":" .. RS:Decay(50000, 0, 400 * 86400)
RS:Dialog(150000)
RS_NOTE = lines[1]
RS_SEEN = db.chars.Resetter.respec.price
pts = 1
RS_SMALL = tostring((RS:PointsChanged()))
pts = 40
RS_DONE = tostring((RS:PointsChanged()))
RS_REC = db.chars.Resetter.respec.price .. ":" .. db.chars.Resetter.respec.paid
-- looking at the dialog again does not restart the month; an unexpected price does
local function days(price, ago)
  db.chars.OldAlt.respec = { price = price, t = time() - ago * 86400, last = 1 }
  UnitName = function() return "OldAlt" end
  RS:Dialog(200000)
  UnitName = function() return "Resetter" end
  return math.floor((time() - db.chars.OldAlt.respec.t) / 86400 + 0.5)
end
RS_KEEP = days(200000, 20) .. ":" .. days(250000, 40) .. ":" .. days(300000, 40)
RS.pending = nil
db.chars.OldAlt = { respec = { price = 300000, t = time() - 65 * 86400 } }
lines = {}
RS:Command()
RS_CMD = table.concat(lines, " / ")
FlipForeverDB.settings.talentResetCost = false
lines = {}
RS:Command()
RS_OFF = lines[1]
FlipForeverDB.settings.talentResetCost = nil
db.chars.Resetter, db.chars.OldAlt = keep[1], keep[2]
UnitName, UnitCharacterPoints, FF.Print = old[1], old[2], old[3]
""")
print("respec:", L("RS_CMD"))
assert L("RS_AFTER") == "50000:100000:500000" and L("RS_DECAY") == "100000:100000:50000", (L("RS_AFTER"), L("RS_DECAY"))
assert L("RS_NOTE").startswith("This talent reset costs ") and L("RS_SEEN") == 150000, (L("RS_NOTE"), L("RS_SEEN"))
assert L("RS_KEEP") == "20:10:0", L("RS_KEEP")
assert L("RS_SMALL") == "nil" and L("RS_DONE") == "true" and L("RS_REC") == "200000:150000", (L("RS_SMALL"), L("RS_DONE"), L("RS_REC"))
assert L("RS_CMD").startswith("  Resetter: about ") and "(last reset today)" in L("RS_CMD") and "OldAlt: about " in L("RS_CMD"), L("RS_CMD")
assert "is off" in L("RS_OFF"), L("RS_OFF")

# --- income and spending breakdown (switch moneyBreakdown)
lua.execute("""
local ML, FF = FlipForever.MoneyLog, FlipForever
local old = { UnitName, GetMoney, FF.Print }
UnitName = function() return "Spender" end
local gold = 100000
GetMoney = function() return gold end
local lines = {}
FF.Print = function(_, t) lines[#lines + 1] = t end
local db = FF:DB()
db.chars = db.chars or {}
local keep = db.chars.Spender
db.chars.Spender = nil
local wed = os.time({ year = 2026, month = 12, day = 2, hour = 12 })
local sun = os.time({ year = 2026, month = 12, day = 6, hour = 12 })
local mon = os.time({ year = 2026, month = 12, day = 7, hour = 12 })
ML_WEEK = ML:WeekKey(wed) .. "," .. ML:WeekKey(sun) .. "," .. ML:WeekKey(mon)
ML.last, ML.ctx, ML.repairAt = gold, nil, nil
ML:Set("auction"); gold = 90000; ML:MoneyChanged()
ML:Set("mail"); gold = 150000; ML:MoneyChanged(); ML:Clear("mail")
-- junk paid out after the repair started is still a sale
ML:Set("vendor"); ML.repairAt = time(); gold = 155000; ML:MoneyChanged()
gold = 145000; ML:MoneyChanged(); ML:Clear("vendor")
gold = 146000; ML:MoneyChanged()
local cur = db.chars.Spender.money.cur
ML_CUR = cur.auction.o .. ":" .. cur.mail.i .. ":" .. cur.repair.o .. ":" .. cur.vendor.i .. ":" .. cur.other.i
local s = ML:Sum(cur)
ML_SUM = s.tin .. ":" .. s.tout .. ":" .. s.rows[1].cat
ML:Command("")
ML_CMD = table.concat(lines, " / ")
lines = {}
ML:Command("last")
ML_NOLAST = lines[1]
db.chars.Spender.money.week = ML:WeekKey(time(), 1)
ML:Rec()
ML_ROLL = tostring(db.chars.Spender.money.last.mail.i) .. ":" .. tostring(next(db.chars.Spender.money.cur))
lines = {}
ML:Command("last")
ML_LAST = lines[1]
db.chars.Spender.money = { week = "2000-01-03", cur = { mail = { i = 5, o = 0 } } }
ML:Rec()
ML_AWAY = tostring(db.chars.Spender.money.last)
-- every hour of a year gives a Monday, clock changes included
ML_MONDAYS = true
for h = 0, 366 * 24 do
  local y, mo, d = ML:WeekKey(wed + h * 3600):match("(%d+)-(%d+)-(%d+)")
  if os.date("%w", os.time({ year = y, month = mo, day = d, hour = 12 })) ~= "1" then ML_MONDAYS = false end
end
FlipForeverDB.settings.moneyBreakdown = false
lines = {}
ML:Command("")
ML_OFF = lines[1]
FlipForeverDB.settings.moneyBreakdown = nil
db.chars.Spender = keep
UnitName, GetMoney, FF.Print = old[1], old[2], old[3]
""")
print("money:", L("ML_CMD"))
assert L("ML_WEEK") == "2026-11-30,2026-11-30,2026-12-07", L("ML_WEEK")
assert L("ML_CUR") == "10000:60000:10000:5000:1000" and L("ML_SUM") == "66000:20000:mail", (L("ML_CUR"), L("ML_SUM"))
assert L("ML_CMD").startswith("Gold this week: ") and "  Mail: " in L("ML_CMD") and "  Repairs: " in L("ML_CMD"), L("ML_CMD")
assert L("ML_ROLL") == "60000:nil" and L("ML_LAST").startswith("Gold last week: "), (L("ML_ROLL"), L("ML_LAST"))
assert "is off" in L("ML_OFF"), L("ML_OFF")
assert "recorded last week yet" in L("ML_NOLAST") and L("ML_AWAY") == "nil" and L("ML_MONDAYS"), (L("ML_NOLAST"), L("ML_AWAY"), L("ML_MONDAYS"))
_mc = _sqlite3.connect(":memory:")
_mc.executescript(_store.SCHEMA)
_engine.set_param(_mc, "R", "chars", {"Spender": {"money": {"week": "2026-11-30", "cur": {"mail": [60000, 0], "repair": [0, 10000], "auction": [0, 20000]}}},
                                     "Quiet": {"money": {"week": "2026-11-30", "cur": {}}}, "Other": {}})
_day = __import__("datetime").date
assert _engine.money_breakdown(_mc, _day(2026, 12, 7)) == []   # an earlier week is not "this week"
_mb = _engine.money_breakdown(_mc, _day(2026, 12, 6))
assert [(r["char"], r["income"], r["spending"], r["net"], r["top_in"], r["top_out"]) for r in _mb] == [("Spender", 60000, 30000, 30000, "Mail", "Auction house")], _mb
# --- expired auctions are read from the mail (this client does not announce them in chat)
lua.execute("""
local FF = FlipForever
local old = { GetInboxNumItems, GetInboxHeaderInfo, GetInboxItem, GetInboxInvoiceInfo, FF.DB, time }
local log = {}
local db = setmetatable({ log = log }, { __index = old[5](FF) })
FF.DB = function() return db end
local base, off = 1800 + math.floor(time() / 3600) * 3600, 0
time = function() return base + off end
local mails = {
  { "Auction expired: Tin Ore (7)", 29.9, "Tin Ore", 2771, 7 },
  { "Auction expired: Silk Cloth", 29.9, "Silk Cloth", 4306, 20 },
  { "Auction cancelled: Wool Cloth", 29.9, "Wool Cloth", 2592, 5 },
  { "Auction expired: Emptied", 29.9 },
}
GetInboxNumItems = function() return #mails end
GetInboxHeaderInfo = function(i) return nil, nil, "Auction House", mails[i][1], 0, 0, mails[i][2], 1 end
GetInboxItem = function(i) return mails[i][3], mails[i][4], nil, mails[i][5] end
GetInboxInvoiceInfo = function() return nil end
log[1] = { e = "expired", id = 4306, t = time() - 8640 }   -- chat did announce the silk
Fire("MAIL_INBOX_UPDATE")
Fire("MAIL_INBOX_UPDATE")
off = 600
Fire("MAIL_INBOX_UPDATE")
EXPM = #log .. ":" .. log[2].e .. ":" .. log[2].id .. ":" .. log[2].q .. ":" .. math.floor((base - log[2].t) / 360 + 0.5)
GetInboxNumItems, GetInboxHeaderInfo, GetInboxItem, GetInboxInvoiceInfo, FF.DB, time = old[1], old[2], old[3], old[4], old[5], old[6]
""")
print("expired by mail:", L("EXPM"))
assert L("EXPM") == "2:expired:2771:7:24", L("EXPM")

# the planner uses the latest posting's deposit: lengths differ 12 times in price
_dc = _sqlite3.connect(":memory:")
_dc.row_factory = _sqlite3.Row
_dc.executescript(_store.SCHEMA)
for _t, _dep in ((1000, 10), (2000, 40)):
    _dc.execute("INSERT INTO events (realm, char, t, e, id, name, q, p, dep) VALUES ('R', 'C', ?, 'post', 1708, 'Sweet Nectar', 4, 107, ?)", (_t, _dep))
_dl = _engine.build_ledger(_dc, "R")
assert _dl.items[1708].dep_unit == 10 and _dl.items[1708].deposits_paid == 50

# --- prices from Blizzard's web API (faked, never the real one)
from flipforever import blizzard_prices as _bp  # noqa: E402
import dataclasses as _dataclasses, os as _os, tempfile as _tempfile  # noqa: E402,E401
from email.utils import formatdate as _formatdate  # noqa: E402
_N, _RP, _T0 = "CAMWOW EU4 Realm 1 PvE - Horde", "RPPvP - Horde", 1800000000
assert [_bp.house(r) for r in (_N, _N.replace("Horde", "Alliance"), _RP, "RPPvP - Alliance")] == [(2, 114), (2, 111), (15, 124), (15, 123)]
assert not any(_bp.house(r) for r in ("PvP - Horde", "Hardcore - Horde", "Ragnaros - Horde", " - Horde", "CAMWOW US1 Realm 1 PvE - Horde", "RPPvP - Neutral"))
_mk = lambda *rows, key="unit_price": [{"id": n, "item": {"id": i}, key: p, "quantity": q} for n, (i, p, q) in enumerate(rows)]
assert _bp.summarize(_mk((1, 50, 1), (1, 10, 1), (1, 20, 6), (2, 7, 3)), "unit_price") == ({1: (10, 20, 8, 3), 2: (7, 7, 3, 1)}, 0)
assert _bp.summarize([{"item": {"id": 5}, "bid": 9, "quantity": 1}, *_mk((5, 900, 1), (5, 100, 4), key="buyout")], "buyout") == ({5: (900, 900, 1, 1)}, 1)
assert list(_bp.listings(_json.dumps({"_links": {"self": "auctions/1"}, "auctions": [{"a": 1}, {"b": [2]}]}, indent=1))) == [{"a": 1}, {"b": [2]}]
assert list(_bp.listings('{"auctions":[]}')) == []

_wow = _tempfile.mkdtemp()
_os.makedirs(_os.path.join(_wow, "WTF"))
def _portal(name):
    with open(_os.path.join(_wow, "WTF", "Config.wtf"), "w") as f:
        f.write(f'SET locale "enUS"\nSET portal "{name}"\n')
_portal("EU")
_api = {"t": _T0, "factor": 1.0, "calls": [], "token": 200, "body": None}
def _fake(url, headers, data=None):
    if "oauth" in url:
        return _api["token"], None, b'{"access_token": "tok"}'
    assert headers["Authorization"] == "Bearer tok" and "s3cret" not in url
    _api["calls"].append(url.split("?")[0].split("/ruleset/")[1])
    if headers.get("If-Modified-Since") == _formatdate(_api["t"], usegmt=True):
        return 304, None, b""
    goods = "commodities" in url
    rows = _mk(*[(i + (1000 if goods else 0), int(1000 * _api["factor"]), 1) for i in range(1, 301)], key="unit_price" if goods else "buyout")
    return 200, _formatdate(_api["t"], usegmt=True), _api["body"] or _json.dumps({"auctions": rows}).encode()
_ac = _sqlite3.connect(":memory:")
_ac.row_factory = _sqlite3.Row
_ac.executescript(_store.SCHEMA)
def _own(t, realm=_RP, price=1000):
    _ac.execute("INSERT INTO scans VALUES (?,?,'full',600)", (realm, t))
    _ac.executemany("INSERT INTO prices VALUES (?,?,?,?,?,1,1,1)", [(realm, t, i, price, price) for i in [*range(1, 301), *range(1001, 1301)]])
_own(_T0 - 3600)
_aset = _store.Settings(wow_path=_wow, api_prices=True, api_client="id", api_secret="s3cret")
_times = lambda src="api-gear", realm=_RP: [r[0] - _T0 for r in _ac.execute("SELECT t FROM scans WHERE src=? AND realm=? ORDER BY t", (src, realm))]
_count = lambda: tuple(_ac.execute("SELECT COALESCE(SUM(full=1),0), COALESCE(SUM(full=2),0), COALESCE(SUM(full=3),0) FROM prices").fetchone())
_run = lambda now=None, **kw: _bp.update(_ac, _dataclasses.replace(_aset, **kw), _fake, now or _api["t"] + 60)
def _fails(text, **kw):
    try:
        _run(**kw)
    except _bp.PriceError as e:
        assert text in str(e) and "s3cret" not in str(e), e
        return
    raise AssertionError("no error: " + text)
_run(api_prices=False)
_run(api_secret="")
assert _api["calls"] == [] and _count() == (600, 0, 0)
_run()
assert _api["calls"] == ["15/auctions/124", "15/auctions/124/commodities"] and _count() == (600, 300, 300), (_api["calls"], _count())
assert _engine.get_param(_ac, _RP, "api_match") == 1.0 and _engine.last_scan(_ac, _RP)["t"] == _T0 - 3600
_run()                                       # nothing new: 304, nothing stored twice
assert _count() == (600, 300, 300)
for _h in range(1, 14):                      # hourly: one kept every 6 hours, plus the newest
    _api["t"] = _T0 + _h * 3600
    _run()
assert _times() == _times("api-goods") == [0, 6 * 3600, 12 * 3600, 13 * 3600], _times()
assert _count() == (600, 1200, 1200)
_m = _engine.market_model(_ac, _RP, _api["t"])[1]
assert _m.cur_t == _api["t"] and _m.vol_day == 0 and _m.nscans == 5, _m
# amounts of the two sources are never compared: 10 against 7 is no sale, 7 to 5 in the same source is
_ac.executemany("INSERT INTO prices VALUES ('M',?,1,5,5,?,1,?)", [(_T0, 10, 1), (_T0 + 3600, 7, 3), (_T0 + 43200, 10, 1), (_T0 + 46800, 7, 3)])
assert _engine.market_model(_ac, "M", _T0 + 46800)[1].vol_day == 0
_ac.execute("UPDATE prices SET qty=5 WHERE realm='M' AND t=?", (_T0 + 46800,))
assert abs(_engine.market_model(_ac, "M", _T0 + 46800)[1].vol_day - 0.7 * 2) < 1e-6
_ac.execute("DELETE FROM prices WHERE realm='M'")
# errors keep what is there
_api["t"] += 3600
_keep = _count()
_api["token"] = 401; _fails("doesn't accept this key"); _api["token"] = 503; _fails("answer 503"); _api["token"] = 200
for _b in (b'{"auctions": [{"id": 1, ', b'{"code": 1}', b'{"auctions": []}', b'{"auctions": [{"quantity": 1, "buyout": 5}]}'):
    _api["body"] = _b
    _fails("looks different")
_api["body"] = None
_portal("US"); _fails("No prices for your realms"); _portal("EU")
assert _count() == _keep
# prices far from your own scan of the day: another house, so none are used, until a new scan fits
_own(_api["t"] - 60, price=2000)
_run()
assert _count() == (1200, 0, 0) and "not used" in _bp.report(_ac, str), _bp.report(_ac, str)
_api["t"] += 5 * 86400
_run()
assert _count() == (1200, 0, 0)              # the scan is too old to compare now, the verdict stays
_own(_api["t"] + 60)
_run()
assert _count() == (1800, 300, 300) and "100% close" in _bp.report(_ac, str)
# deleted after 30 days, also with the switch off; your own scans stay
_run(now=_api["t"] + 30 * 86400 + 1, api_prices=False)
assert _count() == (1800, 0, 0) and _bp.updated(_ac, _RP) is None
assert _bp.test_key("id", "s3cret", _fake)[0] and _bp.test_key("id", "", _fake)[0] is False
# the secret is encrypted in the settings file (or left out where Windows can't), and not in the settings' own text
_keep, _store.SETTINGS_PATH, _store.DATA_DIR = (_store.SETTINGS_PATH, _store.DATA_DIR), pathlib.Path(_wow) / "settings.json", pathlib.Path(_wow)
_aset.save()
assert "s3cret" not in _store.SETTINGS_PATH.read_text(encoding="utf-8") and "s3cret" not in repr(_aset)
assert _store.Settings.load().api_secret == ("s3cret" if _os.name == "nt" else "")
_store.SETTINGS_PATH, _store.DATA_DIR = _keep
print("prices from Blizzard: houses, thinning, comparison, 30 days, secret")
print("ALL ADDON TESTS PASSED")
