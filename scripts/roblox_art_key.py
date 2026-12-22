#!/usr/bin/env python3
"""Make this one game's key for roblox_art_stats.py in the owner's signed-in browser.

    roblox_art_key.py listing.json             read only: analytics, thumbnails, ad campaigns
    roblox_art_key.py listing.json --write     second key, only to change the Home pictures: thumbnail read, write

The keys go to ~/.config/openro-cloud/secrets/analytics_key_<game folder> and thumbnail_key_<game folder>, mode
0600, never printed; an existing file is never touched. Creator Hub opens with exactly these permissions filled
in (Roblox's prefill link), and Roblox is asked what the new key may do before it is kept.
Analytics and thumbnails are limited to this game. Roblox cannot limit ad.campaign:read to a game: that part
reads the ad campaigns of every game the account can advertise.
"""
import argparse
import http.client
import re
import sys
import tempfile
import urllib.parse
from pathlib import Path

import creator_hub_key as keys
import roblox_listing
import roblox_web

hub = keys.hub
# {(scope, operations): limited to the game}. Roblox's ad scopes take no game.
READ = {("universe.analytics", "read"): True, ("universe.thumbnail", "read"): True, ("ad.campaign", "read"): False}
WRITE = {("universe.thumbnail", "read,write"): True}


def link(universe: int, wanted: dict) -> str:
    query = [("prefill", "1")] + [("scope", f"{scope}:{universe if limited else ''}:{operations}")
                                  for (scope, operations), limited in wanted.items()]
    return "https://create.roblox.com/dashboard/credentials?" + urllib.parse.urlencode(query)


def granted(secret: str) -> list:
    """What Roblox says the key may do. The key goes to apis.roblox.com only, from a file that is removed."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "k"
        path.touch(mode=0o600)
        path.write_text(secret)
        found = roblox_web.scopes(path)
    return [{"name": name, "operations": [operation], "universeIds": reach}
            for (name, operation), reach in found.items()]


def difference(scopes: list, universe: int, wanted: dict) -> list:
    """What is wrong with a key that should hold exactly `wanted`."""
    have = {(s["name"], operation): s.get("universeIds") for s in scopes for operation in s.get("operations", [])}
    want = {(scope, operation): limited for (scope, operations), limited in wanted.items()
            for operation in operations.split(",")}
    wrong = [f"{scope}:{operation} is missing" for scope, operation in sorted(set(want) - set(have))]
    wrong += [f"{scope}:{operation} was not asked for" for scope, operation in sorted(set(have) - set(want))]
    wrong += [f"{key[0]}:{key[1]} is not limited to this game" for key, limited in want.items()
              if limited and key in have and [str(u) for u in have[key] or []] != [str(universe)]]
    return wrong


def make(page, key_file: Path, universe: int, wanted: dict) -> None:
    if key_file.exists():
        raise RuntimeError(f"{key_file} already exists; it is left alone")
    page.goto(link(universe, wanted), wait_until="domcontentloaded", timeout=25000)

    def person_needed():
        if blocker := hub.detect_blocker(page):
            raise RuntimeError(blocker.get("message") or "Creator Hub needs a person here")

    person_needed()
    name = key_file.name[:31]  # the page reader takes any word of 32 letters or more for the key itself
    field = page.locator("#api-key-name")
    field.wait_for(state="visible", timeout=30000)
    field.fill(name)
    page.get_by_role("button", name=keys.SAVE).first.click(timeout=15000)
    for _ in range(60):
        person_needed()
        if page.get_by_text(re.compile(r"Unrestricted Experience Access", re.I)).count():
            raise RuntimeError("Creator Hub asked for unrestricted access; nothing was made")
        if secret := hub.extract_generated_api_key(page):
            break
        page.wait_for_timeout(500)
    else:
        raise RuntimeError(f"Creator Hub did not show a new key; look for {name} on the Credentials page")
    try:
        scopes = granted(secret)
    except (SystemExit, OSError, ValueError, http.client.HTTPException) as error:
        raise RuntimeError(f"the new key could not be checked, so it is not saved ({str(error)[:200]}). "
                           f"Open Creator Hub > API keys and delete it: {name}") from None
    if wrong := difference(scopes, universe, wanted):
        raise RuntimeError(f"Roblox made a different key, so it is not saved: {'; '.join(wrong)}. "
                           f"Open Creator Hub > API keys and delete it: {name}")
    key_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    key_file.touch(mode=0o600, exist_ok=False)
    hub.write_secret_file(str(key_file), secret)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("listing", type=Path)
    parser.add_argument("--write", action="store_true", help="the key that changes Home pictures, for launch only")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    args = parser.parse_args(argv)
    universe = roblox_listing.load(args.listing)["universeId"]
    kind, wanted = ("thumbnail_key", WRITE) if args.write else ("analytics_key", READ)
    key_file = keys.SECRETS / f"{kind}_{args.listing.resolve().parent.name}"
    try:
        keys.in_browser(args.cdp_url, lambda page: make(page, key_file, universe, wanted))
    except (RuntimeError, roblox_web.Refused) as error:
        print(f"roblox_art_key: {error}", file=sys.stderr)
        return 1
    print(f"key saved to {key_file} for universe {universe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
