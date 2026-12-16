#!/usr/bin/env python3
"""Upload new or changed sounds to Roblox through Open Cloud and point a game's asset map at them.

    roblox_audio_upload.py --universe 10771116814 --creator-user 1170918805 --map asset_map.json \\
        audio/ui_click.wav=assets/audio/ui_click.wav [...]

The universe picks the key (roblox_cloud.py loads it and never prints it; it needs asset:read and
asset:write). A sound is uploaded once: what happened to its exact bytes is kept beside the map in
<map>.uploads.json, so a stopped or repeated run never uploads it again. The map changes only for sounds
Roblox moderation approved. Exit 1: some sound was refused or is still in review. Exit 75: rate limited,
run again shortly. Uploads count against the account's monthly audio allowance.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import uuid
from pathlib import Path

import roblox_cloud

TYPES = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".flac": "audio/flac"}


def save(path: Path, value: dict) -> None:
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    partial.replace(path)


def post(universe: int, creator: dict, name: str, data: bytes, mime: str) -> str:
    """Start one upload; returns the operation to ask about it."""
    boundary = uuid.uuid4().hex
    request = json.dumps({"assetType": "Audio", "displayName": name[:50], "description": "Game sound",
                          "creationContext": {"creator": creator}}).encode()
    body = b"".join([
        f'--{boundary}\r\nContent-Disposition: form-data; name="request"\r\n'
        f"Content-Type: application/json\r\n\r\n".encode(), request,
        f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="fileContent"; filename="{name}.wav"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode(), data, f"\r\n--{boundary}--\r\n".encode()])
    return roblox_cloud.call(universe, "POST", "/assets/v1/assets", body,
                             f"multipart/form-data; boundary={boundary}")["path"]


def check(universe: int, row: dict) -> None:
    """One look at an upload: fill row with its asset id and moderation state as Roblox has them now."""
    if "assetId" not in row:
        done = roblox_cloud.call(universe, "GET", f"/assets/v1/{row['operation']}", tries=4)
        if not done.get("done"):
            return
        if "response" not in done:
            row["state"], row["why"] = "Rejected", str(done.get("error"))[:200]
            return
        row["assetId"] = str(done["response"]["assetId"])
        row["state"] = done["response"].get("moderationResult", {}).get("moderationState", "Reviewing")
    else:
        asset = roblox_cloud.call(universe, "GET", f"/assets/v1/assets/{row['assetId']}?readMask=moderationResult",
                                  tries=4)
        row["state"] = asset.get("moderationResult", {}).get("moderationState", "Reviewing")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--universe", type=int, required=True)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--creator-user")
    who.add_argument("--creator-group")
    parser.add_argument("--map", type=Path, required=True, help="JSON of content path -> asset id to update")
    parser.add_argument("files", nargs="+", help="content/path.wav=local/file.wav")
    args = parser.parse_args()
    creator = {"userId": args.creator_user} if args.creator_user else {"groupId": args.creator_group}
    pairs = []
    for given in args.files:
        key, _, file = given.partition("=")
        if not file or Path(file).suffix.lower() not in TYPES or not Path(file).is_file():
            parser.error(f"expected content/path=sound file, got {given}")
        pairs.append((key, Path(file)))
    ids = json.loads(args.map.read_text())
    record = args.map.with_name(args.map.name + ".uploads.json")
    seen = json.loads(record.read_text()) if record.is_file() else {}
    pause = float(os.environ.get("ROBLOX_CLOUD_POLL", "3"))
    digests = {}
    for key, file in pairs:  # send everything first: moderation takes minutes and runs side by side
        data = file.read_bytes()
        digests[key] = digest = hashlib.sha256(data).hexdigest()
        if digest not in seen:
            seen[digest] = {"key": key, "operation": post(args.universe, creator, file.stem, data,
                                                          TYPES[file.suffix.lower()])}
            save(record, seen)  # before waiting: a stopped run must not upload these bytes again
            time.sleep(pause / 3)  # stay under Roblox's request limit
    decided = ("Approved", "Rejected")
    deadline = time.monotonic() + float(os.environ.get("ROBLOX_UPLOAD_WAIT", "1200"))
    waiting = [key for key, _ in pairs]
    while waiting:
        for key in list(waiting):
            row = seen[digests[key]]
            if row.get("state") not in decided:
                check(args.universe, row)
                save(record, seen)
                time.sleep(pause / 3)
            if row.get("state") in decided:
                waiting.remove(key)
                if row["state"] == "Approved":
                    ids[key] = row["assetId"]
                    save(args.map, ids)
                    print(f"{key}: {row['assetId']}", flush=True)
        if waiting:
            if time.monotonic() > deadline:
                break
            time.sleep(pause)
    refused = [f"{key} ({'refused by moderation' if seen[digests[key]].get('state') == 'Rejected' else 'still in review, run again'})"
               for key, _ in pairs if seen[digests[key]].get("state") != "Approved"]
    if refused:
        print(f"roblox_audio_upload: the old sound stays for {', '.join(refused)}", file=sys.stderr)
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())