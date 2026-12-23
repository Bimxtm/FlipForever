"""Auction prices from Blizzard's web API, to fill the time between your own scans.

Needs an API key of your own (Settings). Every answer becomes a price snapshot next to the scans, marked in
prices.full (2 = gear, 3 = stackable goods) and scans.src ("api-..."), and is deleted after 30 days."""
from __future__ import annotations

import base64
import gzip
import json
import math
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path

from . import engine

KEY_PAGE = "https://develop.battle.net/access/clients"
TOKEN_URL = "https://oauth.battle.net/token"
API = "https://eu.api.blizzard.com/data/wow/ruleset/"
# (scans.src, prices.full, path, price field). Gear and stackable goods are updated apart from each other.
PARTS = (("api-gear", 2, "", "buyout"), ("api-goods", 3, "/commodities", "unit_price"))
# (ruleset, auction house), seen in Europe only; other realms and regions get no prices rather than wrong ones
HOUSES = {("Normal", "Alliance"): (2, 111), ("Normal", "Horde"): (2, 114),
          ("RPPvP", "Alliance"): (15, 123), ("RPPvP", "Horde"): (15, 124)}
KEEP = 30 * 86400        # Blizzard's terms
SPACING = 6 * 3600       # older snapshots are thinned out to this: hourly ones would inflate sales per day
# Share of items within 25% of your own scan from the same day: 52% or more in the same house, 28% or less in another
MIN_MATCH = 0.40


class PriceError(Exception):
    """Plain text for the Settings page."""


def fetch(url: str, headers: dict, data: bytes | None = None):
    """(status, Last-Modified, body)"""
    req = urllib.request.Request(url, data=data, headers={"Accept-Encoding": "gzip", "User-Agent": "FlipForever", **headers})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return r.status, r.headers.get("Last-Modified"), raw
    except urllib.error.HTTPError as e:
        return e.code, None, b""
    except (OSError, EOFError) as e:
        raise PriceError("Couldn't reach Blizzard. Is the internet connection working?") from e


def _token(client: str, secret: str, fetch) -> str:
    basic = base64.b64encode(f"{client}:{secret}".encode()).decode()
    status, _, body = fetch(TOKEN_URL, {"Authorization": "Basic " + basic}, b"grant_type=client_credentials")
    if status in (400, 401, 403):
        raise PriceError("Blizzard doesn't accept this key. Check the client ID and the secret.")
    try:
        if status == 200:
            return json.loads(body)["access_token"]
    except (ValueError, KeyError, TypeError):
        pass
    raise PriceError(f"Blizzard's sign-in doesn't work right now (answer {status}).")


def _get(path: str, token: str, fetch, since: int | None = None):
    headers = {"Authorization": "Bearer " + token}
    if since:
        headers["If-Modified-Since"] = formatdate(since, usegmt=True)
    return fetch(f"{API}{path}?namespace=dynamic-forever-eu&locale=en_US", headers)


def test_key(client: str, secret: str, fetch=fetch) -> tuple[bool, str]:
    """(works, one plain sentence)"""
    if not (client and secret):
        return False, "Enter the client ID and the secret first."
    try:
        status, _, _ = _get("2/auctions/", _token(client, secret, fetch), fetch)
    except PriceError as e:
        return False, str(e)
    if status != 200:
        return False, f"The key works, but Blizzard sends no WoW: Forever auction data right now (answer {status})."
    return True, "The key works. Prices from Blizzard are on."


def house(realm: str):
    """(ruleset, auction house) of an app realm, None when unknown."""
    m = re.fullmatch(r"(?:CAMWOW EU\d+ Realm \d+ PvE|(RPPvP)) - (Alliance|Horde)", realm)
    return HOUSES[(m[1] or "Normal", m[2])] if m else None


def in_europe(wow_path: str) -> bool:
    try:
        text = (Path(wow_path) / "WTF" / "Config.wtf").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return bool(re.search(r'^SET portal "EU"', text, re.M | re.I))


def listings(text: str):
    """The auctions one by one: reading 200,000 in one go would freeze the window meanwhile."""
    decode = json.JSONDecoder().raw_decode
    i = text.index("[", text.index('"auctions"')) + 1
    while True:
        while text[i] in ", \r\n\t":
            i += 1
        if text[i] == "]":
            return
        auction, i = decode(text, i)
        yield auction


def summarize(auctions, price_key: str):
    """({item: (min, p25, qty, listings)}, stacked gear left out), the same numbers as Scan.lua.

    Like in the game's own full scan, gear with random stats counts under its item number.
    shortcut: gear listed as a stack is left out, until a real one shows whether buyout is per stack or per piece."""
    raw, stacked = defaultdict(list), 0
    for a in auctions:
        price, qty = int(a.get(price_key) or 0), int(a.get("quantity") or 1)
        if price <= 0 or qty <= 0:      # bid only
            continue
        if price_key == "buyout" and qty > 1:
            stacked += 1
            continue
        raw[int(a["item"]["id"])].append((price, qty))
    out = {}
    for iid, rows in raw.items():
        rows.sort()
        total, acc = sum(q for _, q in rows), 0
        for p25, q in rows:
            acc += q
            if acc >= total * 0.25:
                break
        out[iid] = (rows[0][0], p25, total, len(rows))
    return out, stacked


def compare(con, realm: str, items: dict, t: int) -> float | None:
    """Share of items priced within 25% of your own full scan from the same day; None without such a scan."""
    own = con.execute("SELECT t FROM scans WHERE realm=? AND src IN (?,?) AND ABS(t-?)<=86400 ORDER BY ABS(t-?) LIMIT 1",
                      (realm, *engine.FULL_SOURCES, t, t)).fetchone()
    if not own:
        return None
    off = [abs(math.log(p25 / items[iid][1])) for iid, p25 in con.execute(
        "SELECT id, p25 FROM prices WHERE realm=? AND t=? AND full=1 AND p25>0", (realm, own[0])) if iid in items]
    return sum(x < math.log(1.25) for x in off) / len(off) if len(off) >= 200 else None


def save(con, realm: str, src: str, code: int, t: int, items: dict):
    if con.execute("INSERT OR IGNORE INTO scans VALUES (?,?,?,?)", (realm, t, src, len(items))).rowcount == 0:
        return
    old = [r[0] for r in con.execute("SELECT t FROM scans WHERE realm=? AND src=? AND t<? ORDER BY t DESC LIMIT 2",
                                     (realm, src, t))]
    if len(old) == 2 and old[0] - old[1] < SPACING:
        con.execute("DELETE FROM prices WHERE realm=? AND t=? AND full=?", (realm, old[0], code))
        con.execute("DELETE FROM scans WHERE realm=? AND t=? AND src=?", (realm, old[0], src))
    con.executemany("INSERT INTO prices VALUES (?,?,?,?,?,?,?,?)",
                    [(realm, t, iid, *row, code) for iid, row in items.items()])


def forget(con, before: float, realm: str | None = None):
    """Delete Blizzard's data older than `before` (of one realm); your own scans stay."""
    where, args = ("t<? AND realm=?", (before, realm)) if realm else ("t<?", (before,))
    if con.execute(f"SELECT 1 FROM scans WHERE src LIKE 'api-%' AND {where} LIMIT 1", args).fetchone():
        con.execute(f"DELETE FROM prices WHERE full>=2 AND {where}", args)
        con.execute(f"DELETE FROM scans WHERE src LIKE 'api-%' AND {where}", args)
    con.commit()


def update(con, settings, fetch=fetch, now: float | None = None) -> None:
    """Fetch what changed for every known realm. Raises PriceError."""
    now = now or time.time()
    forget(con, now - KEEP)              # also with the switch off
    if not (settings.api_prices and settings.api_client and settings.api_secret):
        return
    known = [(r, house(r)) for r in engine.realms(con) if house(r)]
    if not known or not in_europe(settings.wow_path):
        raise PriceError("No prices for your realms: this knows Normal and Roleplay PvP realms in Europe so far.")
    token = _token(settings.api_client, settings.api_secret, fetch)
    for realm, (ruleset, number) in known:
        for src, code, path, price_key in PARTS:
            last = con.execute("SELECT MAX(t) FROM scans WHERE realm=? AND src=?", (realm, src)).fetchone()[0]
            status, modified, body = _get(f"{ruleset}/auctions/{number}{path}", token, fetch, last)
            if status == 304:
                continue
            if status != 200:
                raise PriceError(f"Blizzard sends no auction prices right now (answer {status}).")
            try:
                t = int(parsedate_to_datetime(modified).timestamp())
                items, stacked = summarize(listings(body.decode("utf-8")), price_key)
                if not items:
                    raise ValueError("empty")
            except (ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
                raise PriceError("Blizzard's auction data looks different than expected.") from e
            match = compare(con, realm, items, t)
            if match is not None:
                engine.set_param(con, realm, "api_match", match)
            else:
                match = engine.get_param(con, realm, "api_match")
            if match is not None and match < MIN_MATCH:      # another house's prices: use none of them
                forget(con, now + KEEP, realm)
                break
            if price_key == "buyout":
                engine.set_param(con, realm, "api_stacked", stacked)
            save(con, realm, src, code, t, items)
            con.commit()


def updated(con, realm: str) -> int | None:
    """Time of the newest prices from Blizzard."""
    return con.execute("SELECT MAX(t) FROM scans WHERE realm=? AND src LIKE 'api-%'", (realm,)).fetchone()[0]


def report(con, ago) -> str:
    """For Settings: per realm how old the prices are and how well they fit your own scans."""
    lines = []
    for realm in engine.realms(con):
        t, match = updated(con, realm), engine.get_param(con, realm, "api_match")
        if match is not None and match < MIN_MATCH:
            lines.append(f"{realm}: not used, only {match:.0%} of the prices are close to your own scan. "
                         "A new Full scan in game checks it again.")
        elif t:
            stacked = engine.get_param(con, realm, "api_stacked", 0)
            lines.append(f"{realm}: prices from {ago(t)}, "
                         + (f"{match:.0%} close to your own scan of that day" if match is not None else
                            "not compared yet (needs a Full scan in game on the same day)")
                         + (f"; {stacked} stacked gear listings left out" if stacked else ""))
    return "\n".join(lines)
