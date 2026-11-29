-- FlipForever mail expiry warning (switch mailExpiry).
-- Remembers each character's mail with items or gold when the mailbox is open. On login it names
-- mail on any of your characters on this realm that will be returned (or deleted, for mail that was
-- already returned once) within 3 days. The app's Dashboard shows the same list.
local FF = FlipForever
local M = {}
FF.MailExpiry = M

M.DAYS = 3
M.MAX = 30

local function plain(v)
  if v == nil then return nil end
  if issecretvalue and issecretvalue(v) then return nil end
  return v
end

function M:Enabled() return FlipForeverDB ~= nil and FlipForeverDB.settings.mailExpiry ~= false end

-- read the open mailbox of the playing character
function M:Read()
  if not self:Enabled() or not (GetInboxNumItems and GetInboxHeaderInfo) or not (FF.Advisor and FF.Advisor.CharStore) then return nil end
  local now, list = time(), {}
  for i = 1, GetInboxNumItems() or 0 do
    local _, _, sender, subject, money, _, daysLeft, itemCount, _, wasReturned = GetInboxHeaderInfo(i)
    money, itemCount, daysLeft = tonumber(plain(money)) or 0, tonumber(plain(itemCount)) or 0, tonumber(plain(daysLeft))
    if daysLeft and (itemCount > 0 or money > 0) and #list < self.MAX then
      list[#list + 1] = {
        exp = now + math.floor(daysLeft * 86400),
        from = plain(sender) or "?",
        subject = plain(subject) or "",
        items = itemCount,
        money = money,
        returned = plain(wasReturned) and true or false,
      }
    end
  end
  FF.Advisor:CharStore().mail = { t = now, list = list }
  return list
end

-- mail on every character of this realm that runs out within DAYS: { char, from, items, money, exp, deleted }
function M:Soon(now)
  now = now or time()
  local out = {}
  for char, cs in pairs(FF:DB().chars or {}) do
    local m = type(cs) == "table" and cs.mail
    if type(m) == "table" and type(m.list) == "table" then
      for _, e in ipairs(m.list) do
        if type(e) == "table" and e.exp and e.exp > now and e.exp - now <= self.DAYS * 86400 then
          out[#out + 1] = { char = char, from = e.from, items = e.items or 0, money = e.money or 0, exp = e.exp, deleted = e.returned }
        end
      end
    end
  end
  table.sort(out, function(a, b) return a.exp < b.exp end)
  return out
end

function M:Text(e, now)
  local left = e.exp - (now or time())
  local when = left < 86400 and FF:T("%d h"):format(math.max(1, math.ceil(left / 3600))) or FF:T("%d days"):format(math.ceil(left / 86400))
  local what = e.items > 0 and FF:T("%d items"):format(e.items) or FF:Money(e.money)
  local fate = e.deleted and FF:T("deleted in %s") or FF:T("returned in %s")
  return ("%s: %s %s %s (%s)"):format(e.char, what, FF:T("from"), tostring(e.from), fate:format(when))
end

-- the login warning
function M:Warn(now)
  if not self:Enabled() then return nil end
  local soon = self:Soon(now)
  if #soon == 0 then return nil end
  local parts = {}
  for i, e in ipairs(soon) do
    if i > 4 then parts[#parts + 1] = FF:T("+%d more"):format(#soon - 4) break end
    parts[#parts + 1] = self:Text(e, now)
  end
  local text = FF:T("Mail running out: ") .. table.concat(parts, "; ")
  FF:Print(text)
  return text
end

pcall(FF.On, FF, "MAIL_INBOX_UPDATE", function() pcall(M.Read, M) end)
local warned = false
pcall(FF.On, FF, "PLAYER_ENTERING_WORLD", function()
  if warned then return end
  warned = true
  if C_Timer and C_Timer.After then C_Timer.After(10, function() pcall(M.Warn, M) end) else pcall(M.Warn, M) end
end)
