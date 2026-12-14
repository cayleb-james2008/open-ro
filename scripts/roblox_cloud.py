#!/usr/bin/env python3
"""Publish a place and run Luau in it through Roblox Open Cloud, with no Studio and no sign-in.

  roblox_cloud.py publish build/game.rbxlx [--live]     new version of the place (saved; --live makes it the played one)
  roblox_cloud.py run script.luau [--version N]         run it headless in the place; prints returns and logs

Both act on the private test game unless --universe and --place say otherwise. The key is read from
~/.config/openro-cloud/secrets/opencloud_api_key (ROBLOX_CLOUD_KEY_FILE overrides) and is never printed;
it reaches only the games it was made for. Exit 1: Roblox refused or the script failed. Exit 75: Roblox's rate
limit (all threads share one key); try again shortly.

A script that calls SavePlaceAsync changes what players get, at once (measured 14 Dec 2026), so outside the
test game it needs --live. A plain `publish` is only saved; players get it with --live.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TEST_GAME = (10787581977, 84341351928886)  # private, inactive copy used to prove changes
KEY_FILE = Path.home() / ".config/openro-cloud/secrets/opencloud_api_key"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a redirect would carry the key to another host


def base():
    url = os.environ.get("ROBLOX_CLOUD_BASE", "https://apis.roblox.com")
    if url != "https://apis.roblox.com" and urllib.parse.urlparse(url).hostname != "127.0.0.1":
        sys.exit("roblox_cloud: the key only goes to Roblox (or a local stand-in)")
    return url


def call(method, path, body=None, content_type="application/json"):
    key = Path(os.environ.get("ROBLOX_CLOUD_KEY_FILE", KEY_FILE)).read_text().strip()
    request = urllib.request.Request(base() + path, data=body, method=method, headers={"x-api-key": key})
    if body is not None:
        request.add_header("Content-Type", content_type)
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=300) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            print("roblox_cloud: rate limited, try again shortly", file=sys.stderr)
            sys.exit(75)
        detail = error.read(600).decode(errors="replace").replace(key, "<key>")
        sys.exit(f"roblox_cloud: {method} {path} -> {error.code} {detail}")


def publish(universe, place, file, live):
    content_type = "application/octet-stream" if file.suffix == ".rbxl" else "application/xml"
    kind = "Published" if live else "Saved"
    out = call("POST", f"/universes/v1/{universe}/places/{place}/versions?versionType={kind}",
               file.read_bytes(), content_type)
    print(f"{kind} version {out['versionNumber']} of place {place}")
    return 0


def run(universe, place, script, version, timeout):
    at = f"/versions/{version}" if version else ""
    task = call("POST", f"/cloud/v2/universes/{universe}/places/{place}{at}/luau-execution-session-tasks",
                json.dumps({"script": script, "timeout": f"{timeout}s"}).encode())
    deadline = time.monotonic() + timeout + 120  # queueing comes before the script's own limit
    while task.get("state") not in ("COMPLETE", "FAILED", "CANCELLED"):
        if time.monotonic() > deadline:
            sys.exit(f"roblox_cloud: still {task.get('state')} after {timeout + 120}s: {task.get('path')}")
        time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")))
        task = call("GET", f"/cloud/v2/{task['path']}")
    logs = call("GET", f"/cloud/v2/{task['path']}/logs")
    for chunk in logs.get("luauExecutionSessionTaskLogs", []):
        for line in chunk.get("messages", []):
            print(line)
    print(task["state"], json.dumps(task.get("output", {}).get("results", task.get("error"))))
    return 0 if task["state"] == "COMPLETE" else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("publish", "run"))
    ap.add_argument("file", type=Path)
    ap.add_argument("--universe", type=int, default=TEST_GAME[0])
    ap.add_argument("--place", type=int, default=TEST_GAME[1])
    ap.add_argument("--live", action="store_true", help="publish: make this the version players get; run: allow a save on a real game")
    ap.add_argument("--version", type=int, help="run: against this place version instead of the newest")
    ap.add_argument("--timeout", type=int, default=60, help="run: seconds the script may take (Roblox allows 300)")
    args = ap.parse_args()
    if args.action == "publish":
        return publish(args.universe, args.place, args.file, args.live)
    script = args.file.read_text()
    # proposed(claude, 2026-12-14): a cloud save is live at once, so a real game needs --live said out loud.
    if "SavePlaceAsync" in script and args.universe != TEST_GAME[0] and not args.live:
        sys.exit("roblox_cloud: this script saves the place, which players get at once. Add --live if that is meant.")
    return run(args.universe, args.place, script, args.version, args.timeout)


if __name__ == "__main__":
    sys.exit(main())
