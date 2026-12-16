#!/usr/bin/env python3
"""Upload new or changed sounds and images to Roblox through Open Cloud and point a game's asset map at them.

    roblox_asset_upload.py --universe 123456 --creator-user 654321 --map asset_map.json \\
        audio/ui_click.wav=assets/audio/ui_click.wav images/coin.png=assets/ui/coin.png [...]

The universe picks the key (roblox_cloud.py loads it and never prints it; it needs asset:read and
asset:write). Sounds: wav, ogg, mp3, flac. Images: png, jpg; they go up as Decals and the map gets the Image
id underneath, which is what a game can show. A file is uploaded once per creator: what happened to its exact
bytes is kept beside the map in <map>.uploads.json, so a stopped or repeated run never uploads it again. An
upload Roblox failed to process is sent again next run; one that moderation refused is not. The map changes
only for assets moderation approved. Exit 1: something was refused, failed or is still in review. Exit 75:
rate limited, run again shortly. Sounds count against the account's monthly audio allowance.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import roblox_cloud

TYPES = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".flac": "audio/flac",
         ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
# How an operation's error reads when moderation is the reason; anything else is worth sending again.
REFUSED = re.compile(r"moderated|(failed|rejected by) moderation|moderation_?rejected|inappropriate|violat", re.I)


def save(path: Path, changes: dict) -> None:
    """Add these entries to the file. Another run may be writing it too, so it is read again under a lock."""
    folder = os.open(path.parent, os.O_RDONLY)  # the folder: no lock file to leave in a game's checkout
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        value = json.loads(path.read_text()) if path.is_file() else {}
        value.update(changes)
        partial = path.with_name(path.name + ".partial")
        partial.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        partial.replace(path)
    finally:
        os.close(folder)


def post(universe: int, creator: dict, file: Path, data: bytes) -> str:
    """Start one upload; returns the operation to ask about it."""
    mime = TYPES[file.suffix.lower()]
    image = mime.startswith("image/")
    boundary = uuid.uuid4().hex
    request = json.dumps({"assetType": "Decal" if image else "Audio", "displayName": file.stem[:50],
                          "description": "Game image" if image else "Game sound",
                          "creationContext": {"creator": creator}}).encode()
    filename = re.sub(r'["\\\r\n]', "_", file.name)
    body = b"".join([
        f'--{boundary}\r\nContent-Disposition: form-data; name="request"\r\n'
        f"Content-Type: application/json\r\n\r\n".encode(), request,
        f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="fileContent"; filename="{filename}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode(), data, f"\r\n--{boundary}--\r\n".encode()])
    return roblox_cloud.call(universe, "POST", "/assets/v1/assets", body,
                             f"multipart/form-data; boundary={boundary}")["path"]


def get(universe: int, path: str) -> dict:
    return roblox_cloud.call(universe, "GET", f"/assets/v1/{path}", tries=4)


def moderation(state: object) -> str:
    """Approved, Rejected or Reviewing, however Roblox spells it."""
    return str(state or "Reviewing").removeprefix("MODERATION_STATE_").capitalize()


def fail(row: dict, error: object) -> None:
    row["why"] = str(error)[:200]
    row["state"] = "Rejected" if REFUSED.search(row["why"]) else "Failed"


def settled(row: dict, image: bool) -> bool:
    state = row.get("state")
    return state in ("Rejected", "Failed") or (state == "Approved" and (not image or "imageId" in row))


def check(universe: int, row: dict, image: bool) -> None:
    """One look at an upload: fill row with its asset ids and moderation state as Roblox has them now."""
    if "assetId" not in row:
        done = get(universe, row["operation"])
        if not done.get("done"):
            return
        if "response" not in done:
            return fail(row, done.get("error"))
        row["assetId"] = str(done["response"]["assetId"])
        row["state"] = moderation(done["response"].get("moderationResult", {}).get("moderationState"))
        children = (done.get("metadata") or {}).get("childOperations")
        if image and not children:
            return fail(row, "Roblox made no image for this decal")
        if image:
            row["imageOperation"] = children[0]
    elif row.get("state") != "Approved":
        asset = get(universe, f"assets/{row['assetId']}?readMask=moderationResult")
        row["state"] = moderation(asset.get("moderationResult", {}).get("moderationState"))
    if image and "imageId" not in row and row["state"] != "Rejected":
        find_image(universe, row)


def find_image(universe: int, row: dict) -> None:
    done = get(universe, row["imageOperation"])
    if not done.get("done"):
        return
    found = [done.get("response", {}).get("assetId")]
    for detail in (done.get("error") or {}).get("details", []):  # an image still in review is named here
        items = (detail.get("metadata") or {}).get("failedItems")
        if items:
            found += [i for issue in json.loads(items).get("issues", []) for i in issue.get("ids") or []]
    found = [str(i) for i in found if i]
    if found:
        row["imageId"] = found[0]
    else:
        fail(row, done.get("error"))


def reusable(universe: int, row: dict, creator: dict) -> bool:
    """Whether an earlier upload of these bytes still stands for this creator."""
    if row.get("state") == "Failed" or (
            row.get("state") == "Rejected" and "assetId" not in row and not REFUSED.search(row.get("why", ""))):
        return False  # Roblox never made the asset, and not because of what is in it
    if "creator" not in row and "assetId" in row:  # recorded before creators were: ask who owns it
        asset = get(universe, f"assets/{row['assetId']}")
        owner = asset.get("creationContext", {}).get("creator")
        if owner:
            row["creator"] = {kind: str(value) for kind, value in owner.items()}
    return row.setdefault("creator", creator) == creator


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--universe", type=int, required=True)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--creator-user")
    who.add_argument("--creator-group")
    parser.add_argument("--map", type=Path, required=True, help="JSON of content path -> asset id to update")
    parser.add_argument("files", nargs="+", help="content/path.png=local/file.png")
    args = parser.parse_args()
    creator = {"userId": args.creator_user} if args.creator_user else {"groupId": args.creator_group}
    pairs = []
    for given in args.files:
        key, _, file = given.partition("=")
        if not file or Path(file).suffix.lower() not in TYPES or not Path(file).is_file():
            parser.error(f"expected content/path=sound or image file, got {given}")
        pairs.append((key, Path(file)))
    json.loads(args.map.read_text())  # a missing or damaged map stops here, before anything is sent
    record = args.map.with_name(args.map.name + ".uploads.json")
    seen = json.loads(record.read_text()) if record.is_file() else {}
    pause = float(os.environ.get("ROBLOX_CLOUD_POLL", "3"))
    rows, images, mine = {}, {}, {}
    for key, file in pairs:  # send everything first: moderation takes minutes and runs side by side
        data = file.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        images[key] = TYPES[file.suffix.lower()].startswith("image/")
        row = seen.get(digest)
        unowned = row is not None and "creator" not in row
        if row is None or not reusable(args.universe, row, creator):
            row = seen[digest] = {"key": key, "creator": creator,
                                  "operation": post(args.universe, creator, file, data)}
            unowned = True
        mine[digest] = row
        if unowned:
            save(record, mine)  # before anything else can stop the run: these bytes must not be sent twice
            time.sleep(pause / 3)  # stay under Roblox's request limit
        rows[key] = row
    deadline = time.monotonic() + float(os.environ.get("ROBLOX_UPLOAD_WAIT", "1200"))
    waiting = [key for key, _ in pairs]
    while waiting:
        for key in list(waiting):
            row = rows[key]
            if row.get("state"):
                row["state"] = moderation(row["state"])
            if not settled(row, images[key]):
                check(args.universe, row, images[key])
                save(record, mine)
                time.sleep(pause / 3)
            if settled(row, images[key]):
                waiting.remove(key)
                if row["state"] == "Approved":
                    asset = row["imageId" if images[key] else "assetId"]
                    save(args.map, {key: asset})
                    print(f"{key}: {asset}", flush=True)
        if waiting:
            if time.monotonic() > deadline:
                break
            time.sleep(pause)
    kept = []
    for key, _ in pairs:
        state = rows[key].get("state")
        if state == "Rejected":
            kept.append(f"{key} (refused by moderation)")
        elif state == "Failed":
            kept.append(f"{key} (upload failed: {rows[key]['why']}; run again)")
        elif not settled(rows[key], images[key]):
            kept.append(f"{key} (still in review, run again)")
    if kept:
        print(f"roblox_asset_upload: the old asset stays for {', '.join(kept)}", file=sys.stderr)
    return 1 if kept else 0


if __name__ == "__main__":
    raise SystemExit(main())
