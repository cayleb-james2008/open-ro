#!/usr/bin/env python3
"""Make a private Roblox game under a group (or reuse the one with that name), with its own upload key.

    roblox_new_experience.py "Steal and Smith" --group 346985076 [--key steal_and_smith_key]

Runs in the owner's signed-in browser (a quiet background tab; cookies are never read). A new game is private
until someone makes it public; this stops if it is not. Prints {"universeId", "placeId", "created"}. With
--key it also makes an Open Cloud key that can only upload places to that game, saves it under
~/.config/openro-cloud/secrets/ (never printed) and maps the game to it in universes.json, so
roblox_cloud.py and game_run.py find it by universe.
"""
import argparse
import json
import sys
from pathlib import Path

import creator_hub_key as keys

CONFIG = Path.home() / ".config/openro-cloud"
BASEPLATE = 95206881  # Roblox's Baseplate template place

# Creator Hub's own calls, from its page, so the browser supplies the sign-in; a 403 hands out the CSRF token.
FETCH = """async ({method, url, body}) => {
  const send = token => fetch(url, {method, credentials: 'include',
    headers: {'Content-Type': 'application/json', ...(token ? {'x-csrf-token': token} : {})},
    body: body ? JSON.stringify(body) : undefined});
  let r = await send();
  if (r.status === 403 && r.headers.get('x-csrf-token')) r = await send(r.headers.get('x-csrf-token'));
  let data = null;
  try { data = await r.json() } catch (e) {}
  return {status: r.status, data};
}"""


def ask(page, method: str, url: str, body: dict | None = None) -> dict:
    reply = page.evaluate(FETCH, {"method": method, "url": url, "body": body})
    if reply.get("status") != 200:
        raise SystemExit(f"roblox_new_experience: {method} {url.split('?')[0]} -> {reply.get('status')} "
                         f"{json.dumps(reply.get('data'))[:200]}")
    return reply["data"]


def ensure(page, name: str, group: int) -> dict:
    who = page.evaluate(FETCH, {"method": "GET", "url": "https://users.roblox.com/v1/users/authenticated",
                                "body": None})
    if who.get("status") != 200:
        raise SystemExit("roblox_new_experience: the browser is not signed in to Roblox")
    found, cursor = None, ""
    while found is None:
        listed = ask(page, "GET", f"https://develop.roblox.com/v1/groups/{group}/universes?limit=50&sortOrder=Desc"
                                  + (f"&cursor={cursor}" if cursor else ""))
        found = next((u for u in listed["data"] if str(u.get("name", "")).strip().lower() == name.lower()), None)
        cursor = listed.get("nextPageCursor")
        if not cursor:
            break
    if found:
        universe, place = found["id"], found["rootPlaceId"]
    else:
        made = ask(page, "POST", f"https://apis.roblox.com/universes/v1/universes/create?groupId={group}",
                   {"templatePlaceId": BASEPLATE})
        universe, place = made["universeId"], made["rootPlaceId"]
        try:
            ask(page, "PATCH", f"https://develop.roblox.com/v2/places/{place}", {"name": name})
            ask(page, "PATCH", f"https://develop.roblox.com/v2/universes/{universe}/configuration", {"name": name})
        except SystemExit as error:  # it exists now: a second run would not find it by name and would make another
            raise SystemExit(f"roblox_new_experience: game {universe} (place {place}) was created but not named. "
                             f"Name it {name!r} on Creator Hub before running this again. {error}")
    info = ask(page, "GET", f"https://develop.roblox.com/v1/universes/{universe}")
    if info.get("privacyType") != "Private" or info.get("creatorTargetId") != group:
        raise SystemExit(f"roblox_new_experience: game {universe} is not private under group {group} "
                         f"({info.get('privacyType')}, {info.get('creatorType')} {info.get('creatorTargetId')})")
    return {"universeId": universe, "placeId": place, "created": not found}


def remember_key(listed: Path, universe: int, key_name: str) -> None:
    names = json.loads(listed.read_text()) if listed.is_file() else {}
    names[str(universe)] = key_name
    partial = listed.with_name(listed.name + ".partial")
    partial.write_text(json.dumps(names, indent=2) + "\n")
    partial.replace(listed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name")
    parser.add_argument("--group", type=int, required=True)
    parser.add_argument("--key", help="file name for a new upload key under ~/.config/openro-cloud/secrets/")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    args = parser.parse_args()
    made = {}

    def job(page):
        page.goto("https://create.roblox.com/dashboard/creations", wait_until="domcontentloaded", timeout=25000)
        made.update(ensure(page, args.name, args.group))
        print(json.dumps(made), flush=True)  # before the key, so a failure there still says what exists
        if args.key:
            key_file = keys.SECRETS / Path(args.key).name
            if not key_file.exists():
                keys.create_key(page, key_file, f"openro-publish {args.name}", "universe-places", "write",
                                [args.name])
            remember_key(CONFIG / "universes.json", made["universeId"], key_file.name)

    try:
        keys.in_browser(args.cdp_url, job)
    except RuntimeError as error:
        print(f"roblox_new_experience: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())