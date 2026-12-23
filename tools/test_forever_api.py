"""Does Blizzard's web API deliver WoW: Forever auction prices? A test for the maintainer.

Needs an API client of your own (free, https://develop.battle.net/access/clients). Asks for its ID and
secret in this window; they go to Blizzard's sign-in only and are not saved or shown.
Usage: python tools/test_forever_api.py [eu|us|kr|tw] [client ID]
With a client ID it waits until you copy the secret, uses it from the clipboard and clears the clipboard.
"""
from __future__ import annotations

import base64
import getpass
import gzip
import json
import re
import sys
import time
import tkinter
import urllib.error
import urllib.request

RULESETS = {2: "Normal", 15: "Roleplay PvP"}


def fetch(url: str, headers: dict, data: bytes | None = None):
    """(status, last-modified, parsed JSON or None)"""
    req = urllib.request.Request(url, data=data, headers={"Accept-Encoding": "gzip", "User-Agent": "FlipForever", **headers})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return r.status, r.headers.get("Last-Modified"), json.loads(raw)
    except urllib.error.HTTPError as e:
        return e.code, None, None


def copied_secret(client: str, wait: float = 1800) -> str:
    """The next text on the clipboard that looks like a client secret (32 letters and digits)."""
    root = tkinter.Tk()
    root.withdraw()
    end = time.time() + wait
    try:
        while time.time() < end:
            try:
                text = root.clipboard_get().strip()
            except tkinter.TclError:          # empty, or not text
                text = ""
            if text != client and re.fullmatch(r"[A-Za-z0-9]{32}", text):
                root.clipboard_clear()
                root.update()
                return text
            time.sleep(0.5)
            root.update()
    finally:
        root.destroy()
    sys.exit("No secret was copied.")


def token(client: str, secret: str) -> str | None:
    basic = base64.b64encode(f"{client}:{secret}".encode()).decode()
    status, _, d = fetch("https://oauth.battle.net/token", {"Authorization": "Basic " + basic}, b"grant_type=client_credentials")
    if status != 200:
        print(f"Sign-in failed ({status}): check the client ID and secret.")
    return (d or {}).get("access_token")


def report(region: str, tok: str) -> int:
    """Print what each auction house delivers; returns the number of listings found."""
    total = 0

    def get(path):
        return fetch(f"https://{region}.api.blizzard.com/data/wow/{path}?namespace=dynamic-forever-{region}&locale=en_US",
                     {"Authorization": "Bearer " + tok})

    for rid, rname in RULESETS.items():
        status, _, index = get(f"ruleset/{rid}/auctions/")
        print(f"{rname} (ruleset {rid}): index {status}")
        for house in (index or {}).get("auctions", []):
            for part in ("", "/commodities"):
                status, changed, d = get(f"ruleset/{rid}/auctions/{house['id']}{part}")
                rows = (d or {}).get("auctions") or []
                total += len(rows)
                print(f"  {house['id']} {house.get('name')}{part}: {status}, {len(rows)} listings, updated {changed}")
                if rows:
                    print("    example:", json.dumps(rows[0])[:200])
    return total


if __name__ == "__main__":
    region = sys.argv[1] if len(sys.argv) > 1 else "eu"
    if region not in ("eu", "us", "kr", "tw"):
        sys.exit(__doc__)
    if len(sys.argv) > 2:
        client = sys.argv[2]
        print("Waiting: click Show Secret on Blizzard's page and copy the secret. Nothing to paste here.", flush=True)
        secret = copied_secret(client)
        print("Secret received. Asking Blizzard...", flush=True)
    else:
        client = input("Client ID: ").strip()
        secret = getpass.getpass("Client secret (stays hidden): ").strip()
    tok = token(client, secret)
    if tok:
        n = report(region, tok)
        print(f"\nResult: {'auction data IS available' if n else 'no auction data'} ({n} listings).")
