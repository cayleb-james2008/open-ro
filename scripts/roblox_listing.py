#!/usr/bin/env python3
"""A game's store listing as one file, and the checklist for making it public.

    roblox_listing.py status GAME                    what is ready and what still blocks; reads only
    roblox_listing.py plan   listing.json            what would change; reads only
    roblox_listing.py apply  listing.json --yes [--only name,serverSize] [--asset-key F] [--universe-key F]
    roblox_listing.py public GAME --yes              open the game to players

GAME is a universe id or a listing.json. listing.json (all but universeId optional):
    {"universeId": 123, "name": "...", "description": "...", "serverSize": 12, "studioApiAccess": true,
     "icon": "art/icon.png", "thumbnails": [{"file": "art/1.png", "alt": "..."}],
     "socialLink": {"title": "Community Server", "url": "https://discord.gg/..."}}

Name, description, server size, Studio API access and `public` go through the owner's signed-in browser.
Icon and thumbnails go through Open Cloud with a key that may write assets for the game's owner (--asset-key,
default the universe's). "thumbnails" replaces the whole list, a video included. The social link needs a key
with universe:write (--universe-key); without one it is listed as a step to do by hand. Genre and the maturity
questionnaire have no API: playbook/workflows/45-launch-today.md.
"""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import roblox_web

# Fields in the order they are written. The last three go through Open Cloud.
FIELDS = ["name", "description", "serverSize", "studioApiAccess", "icon", "thumbnails", "socialLink"]


def load(file: Path) -> dict:
    data = json.loads(file.read_text())
    if not isinstance(data.get("universeId"), int) or data["universeId"] <= 0:
        raise SystemExit(f"roblox_listing: {file} needs a universeId")
    # iconTest and homeThumbnails are roblox_art_test.py's candidates; plan and apply leave them alone.
    unknown = set(data) - set(FIELDS) - {"universeId", "placeId", "iconTest", "homeThumbnails"}
    if unknown:
        raise SystemExit(f"roblox_listing: unknown field(s) {', '.join(sorted(unknown))}")
    images = ([data["icon"]] if data.get("icon") else []) + [t["file"] for t in data.get("thumbnails", [])]
    for image in images:
        if not (file.parent / image).is_file() or (file.parent / image).suffix.lower() not in roblox_web.MIME:
            raise SystemExit(f"roblox_listing: no png or jpg at {image}")
    if len(data.get("thumbnails", [])) > 10:
        raise SystemExit("roblox_listing: Roblox shows at most 10 thumbnails")
    if "serverSize" in data and not 1 <= int(data["serverSize"]) <= 700:
        raise SystemExit("roblox_listing: serverSize is 1 to 700")
    if len(data.get("name", "x")) > 50 or len(data.get("description", "")) > 1000:
        raise SystemExit("roblox_listing: a name is at most 50 characters and a description 1000")
    return data


def universe_of(game: str) -> int:
    return int(game) if game.isdigit() else load(Path(game))["universeId"]


def game_info(client, universe: int) -> dict:
    return client.request("GET", "develop", f"/v1/universes/{universe}")


def place_of(client, universe: int) -> int:
    return game_info(client, universe)["rootPlaceId"]


def status(client, universe: int) -> tuple[list, bool]:
    """(checklist rows of (done, text), whether nothing stops it going public)."""
    info = game_info(client, universe)
    gate = client.request("GET", "develop", f"/v1/universes/{universe}/activation-eligibility")
    config = client.request("GET", "develop", f"/v1/universes/{universe}/configuration")
    place = client.request("GET", "develop", f"/v2/places/{info['rootPlaceId']}")
    links = client.request("GET", "games", f"/v1/games/{universe}/social-links/list").get("data", [])
    media = client.request("GET", "games", f"/v2/games/{universe}/media").get("data", [])
    passes = client.request("GET", "apis", f"/game-passes/v1/universes/{universe}/game-passes/creator?pageSize=50")
    products = client.request("GET", "apis",
                              f"/developer-products/v2/universes/{universe}/developer-products/creator?pageSize=50")
    description = place.get("description") or ""
    rows = [
        (info.get("privacyType") == "Public", f"open to players (now {info.get('privacyType')})"),
        (bool(gate.get("maturityRated")), "maturity questionnaire answered (Creator Hub, by a person)"),
        (bool(gate.get("isUserEligibleForPublicPublish")),
         f"account may release publicly ({gate.get('remainingPublicPublishCount')} new releases left today)"),
        (bool(description) and "discord" not in description.lower(),
         f"description ({len(description)} characters; the word 'Discord' turns it into ####)"),
        (place.get("maxPlayerCount") is not None, f"server size {place.get('maxPlayerCount')}"),
        (bool(config.get("isStudioAccessToApisAllowed")), "Studio API access (saves can be tested in Studio)"),
        (bool(media), f"thumbnails: {len(media)}"),
        (bool(links), "social link: " + (", ".join(link.get("type", "?") for link in links) or "none")),
        (bool(passes.get("gamePasses") or products.get("developerProducts")),
         f"store: {len(passes.get('gamePasses') or [])} passes, "
         f"{len(products.get('developerProducts') or [])} products (first page)"),
    ]
    return rows, bool(gate.get("isEligible"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan(client, keyed, args, data: dict) -> list:
    """[(field, what would change)] for the fields of the file that differ from Roblox."""
    universe = data["universeId"]
    changes = []
    info = game_info(client, universe)
    place_id = info["rootPlaceId"]
    if "placeId" in data and data["placeId"] != place_id:
        raise SystemExit(f"roblox_listing: the file says place {data['placeId']}, the game's start place is {place_id}")
    place = client.request("GET", "develop", f"/v2/places/{place_id}")
    for field, key in (("name", "name"), ("description", "description"), ("serverSize", "maxPlayerCount")):
        if field in data and data[field] != place.get(key):
            shown = f"{place.get(key)!r} -> {data[field]!r}" if field != "serverSize" else f"{place.get(key)} -> {data[field]}"
            changes.append((field, shown[:160]))
    if "studioApiAccess" in data:
        config = client.request("GET", "develop", f"/v1/universes/{universe}/configuration")
        if bool(config.get("isStudioAccessToApisAllowed")) != data["studioApiAccess"]:
            changes.append(("studioApiAccess", f"-> {data['studioApiAccess']}"))
    if "icon" in data or "thumbnails" in data:
        known = uploaded(args.file)
        live = keyed(universe, args.asset_key).request(
            "GET", "apis", f"/assets/v1/assets/{place_id}?readMask=previews,icon")
        if "icon" in data:
            ours = known.get(digest(args.file.parent / data["icon"]))
            if not ours or live.get("icon") != f"assets/{ours}":
                changes.append(("icon", f"send {data['icon']}"))
        if "thumbnails" in data:
            want = [(known.get(digest(args.file.parent / t["file"])), t.get("alt", "")) for t in data["thumbnails"]]
            have = [(p.get("asset", "").rsplit("/", 1)[-1], p.get("altText", "")) for p in live.get("previews") or []]
            if want != have:
                changes.append(("thumbnails", f"{len(have)} on Roblox -> {len(want)} (the list is replaced)"))
    if "socialLink" in data:
        links = client.request("GET", "games", f"/v1/games/{universe}/social-links/list").get("data", [])
        if data["socialLink"]["url"] not in [link.get("url") for link in links]:
            changes.append(("socialLink", f"-> {data['socialLink']['url']}"))
    return changes


def cache_file(file: Path) -> Path:
    return file.with_name(file.stem + ".ids.json")


def uploaded(file: Path) -> dict:
    """{sha256 of an image: the asset id it became}."""
    path = cache_file(file)
    return json.loads(path.read_text()).get("images", {}) if path.is_file() else {}


def upload(assets, file: Path, image: Path, group: str) -> str:
    """The image asset id for these bytes, uploading them once."""
    known, sha = uploaded(file), digest(image)
    if sha in known:
        return known[sha]
    request = {"assetType": "Image", "displayName": image.stem[:50], "description": "Game listing image",
               "creationContext": {"creator": {"groupId": group}, "assetPrivacy": "OpenUse"}}
    operation = assets.request("POST", "apis", "/assets/v1/assets", fields={"request": request},
                               files={"fileContent": image})["path"]
    for _ in range(60):
        done = assets.request("GET", "apis", f"/assets/v1/{operation}")
        if done.get("done"):
            break
        time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")))
    else:
        raise SystemExit(f"roblox_listing: {image.name} is still processing; run apply again later")
    response = done.get("response") or {}
    if "assetId" not in response or response.get("moderationResult", {}).get("moderationState") == "Rejected":
        raise SystemExit(f"roblox_listing: Roblox refused {image.name}: {json.dumps(done)[:200]}")
    known[sha] = str(response["assetId"])
    cache_file(file).write_text(json.dumps({"images": known}, indent=2) + "\n")
    return known[sha]


def apply(client, keyed, args, data: dict, changes: list) -> None:
    universe = data["universeId"]
    info = game_info(client, universe)
    place_id = info["rootPlaceId"]
    names = [field for field, _ in changes]
    place = {("maxPlayerCount" if f == "serverSize" else f): data[f]
             for f in ("name", "description", "serverSize") if f in names}
    if place:
        client.request("PATCH", "develop", f"/v2/places/{place_id}", body=place)
    config = {}
    if "name" in names:
        config["name"] = data["name"]
    if "studioApiAccess" in names:
        config["studioAccessToApisAllowed"] = data["studioApiAccess"]
    if config:
        client.request("PATCH", "develop", f"/v2/universes/{universe}/configuration", body=config)
    for field in place | config:
        print(f"set {field}", flush=True)
    if "icon" in names or "thumbnails" in names:
        assets = keyed(universe, args.asset_key)
        if info.get("creatorType") != "Group":
            raise SystemExit("roblox_listing: icon and thumbnail upload is built for group games")
        group = str(info["creatorTargetId"])
        target = f"/assets/v1/assets/{place_id}"
        if "icon" in names:
            image = upload(assets, args.file, args.file.parent / data["icon"], group)
            assets.request("PATCH", "apis", target + "?updateMask=icon",
                           fields={"request": {"assetId": str(place_id), "icon": f"assets/{image}"}})
            print("set icon", flush=True)
        if "thumbnails" in names:
            previews = []
            for thumbnail in data["thumbnails"]:
                image = upload(assets, args.file, args.file.parent / thumbnail["file"], group)
                previews.append({"asset": f"assets/{image}"}
                                | ({"altText": thumbnail["alt"]} if thumbnail.get("alt") else {}))
            assets.request("PATCH", "apis", target + "?updateMask=previews",
                           fields={"request": {"assetId": str(place_id), "previews": previews}})
            print("set thumbnails", flush=True)
    if "socialLink" in names:
        link = data["socialLink"]
        if args.universe_key is None:
            print(f"by hand: Creator Hub > Engagement > Social Links: {link['title']} {link['url']}")
        else:
            keyed(universe, args.universe_key).request(
                "PATCH", "apis", f"/cloud/v2/universes/{universe}?updateMask=discordSocialLink",
                body={"discordSocialLink": {"title": link["title"], "uri": link["url"]}})
            print("set socialLink", flush=True)


def go_public(client, universe: int) -> int:
    info = game_info(client, universe)
    if info.get("privacyType") == "Public":
        print(f"{universe} is already Public")
        return 0
    gate = client.request("GET", "develop", f"/v1/universes/{universe}/activation-eligibility")
    if not gate.get("isEligible"):
        why = [] if gate.get("maturityRated") else ["answer the maturity questionnaire first"]
        if not gate.get("isUserEligibleForPublicPublish"):
            why.append("this account may not release publicly (age check, account age)")
        print(f"not opened: {'; '.join(why) or 'Roblox says it is not eligible'}", file=sys.stderr)
        return 1
    client.request("POST", "develop", f"/v1/universes/{universe}/activate")
    now = game_info(client, universe).get("privacyType")
    print(f"{universe} is now {now}")
    return 0 if now == "Public" else 1


def main(argv=None, session=roblox_web.in_session, keyed=roblox_web.Key) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["status", "plan", "apply", "public"])
    parser.add_argument("game", help="universe id or listing.json")
    # --yes: playbook/rules/standing-rules.md, "A new game's first public release still gets one ask."
    # and owner 2026-12-09: "request approval before other publishing".
    parser.add_argument("--yes", action="store_true", help="the owner has approved this")
    parser.add_argument("--only", help=f"comma list of {', '.join(FIELDS)}")
    parser.add_argument("--asset-key", type=Path, help="key file that may write assets (default: the universe's)")
    parser.add_argument("--universe-key", type=Path, help="key file with universe:write, for the social link")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    args = parser.parse_args(argv)
    for name in ("asset_key", "universe_key"):  # a bare file name means one of the saved keys
        path = getattr(args, name)
        if path is not None and len(path.parts) == 1:
            setattr(args, name, Path.home() / ".config/openro-cloud/secrets" / path)

    if args.mode == "status":
        universe = universe_of(args.game)
        rows, eligible = session(args.cdp_url, lambda client: status(client, universe))
        for done, text in rows:
            print(f"[{'x' if done else ' '}] {text}")
        print("nothing stops it going public" if eligible else "Roblox will not open it to players yet")
        return 0 if eligible else 1
    if args.mode == "public":
        universe = universe_of(args.game)
        if not args.yes:
            print("this opens the game to players: run it again with --yes", file=sys.stderr)
            return 2
        return session(args.cdp_url, lambda client: go_public(client, universe))

    args.file = Path(args.game)
    data = load(args.file)
    if args.only:
        wanted = {w.strip() for w in args.only.split(",")}
        if wanted - set(FIELDS):
            parser.error(f"--only takes {', '.join(FIELDS)}")
        data = {k: v for k, v in data.items() if k in wanted | {"universeId", "placeId"}}
    if "discord" in data.get("description", "").lower():
        print("warning: Roblox replaces a whole description containing 'Discord' with ####; "
              "write 'community server'")

    def job(client):
        changes = plan(client, keyed, args, data)
        for field, what in changes:
            print(f"{field}: {what}")
        if args.mode == "plan" or not args.yes:
            print(f"{len(changes)} to change; nothing was written")
            return 0 if args.mode == "plan" else 2
        if not changes:
            print("nothing to change")
            return 0
        apply(client, keyed, args, data, changes)
        return 0

    code = session(args.cdp_url, job)
    if code == 2:
        print("apply changes the live listing: run it again with --yes", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
