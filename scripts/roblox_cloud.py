#!/usr/bin/env python3
"""Publish a place and run Luau in it through Roblox Open Cloud, with no Studio and no sign-in.

  roblox_cloud.py publish build/game.rbxlx [--live]     new version of the place (saved; --live makes it the played one)
  roblox_cloud.py run script.luau [--version N]         run it headless in the place; prints returns and logs
  roblox_cloud.py test build/game.rbxl [spec.luau ...]  any game's build, in the real engine: saves it to the private
                                                        test game, loads its server and shared modules, then
                                                        runs each spec on it

publish and run act on the private test game unless --universe and --place say otherwise. Keys are files in
~/.config/openro-cloud/secrets/ and are never printed; each reaches only the games it was made for.
~/.config/openro-cloud/universes.json names the key file for a universe ({"123": "other_key_file"}); any other
universe uses opencloud_api_key. ROBLOX_CLOUD_KEY_FILE overrides both. Exit 1: Roblox refused or the script
failed. Exit 75: Roblox's rate limit (all threads share a key); try again shortly.

A script that calls SavePlaceAsync changes what players get, at once (measured 14 Dec 2026), so outside the
test game it needs --live. A plain `publish` is only saved; players get it with --live.
What goes live on a game in playbook/games.json is written to the release log factory.py reads.
"""
import argparse
import hashlib
import http.client
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TEST_GAME = (10787581977, 84341351928886)  # private, inactive copy used to prove changes
CONFIG = Path.home() / ".config/openro-cloud"
SMOKE = Path(__file__).resolve().parent / "templates/engine_smoke.luau"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a redirect would carry the key to another host


class Failed(SystemExit):
    """Roblox gave no success. A status of 500 or more means it may have acted anyway."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def base():
    url = os.environ.get("ROBLOX_CLOUD_BASE", "https://apis.roblox.com")
    if url != "https://apis.roblox.com" and urllib.parse.urlparse(url).hostname != "127.0.0.1":
        sys.exit("roblox_cloud: the key only goes to Roblox (or a local stand-in)")
    return url


def key_file(universe):
    """The key file that reaches this universe."""
    if "ROBLOX_CLOUD_KEY_FILE" in os.environ:
        return Path(os.environ["ROBLOX_CLOUD_KEY_FILE"])
    listed = CONFIG / "universes.json"
    names = json.loads(listed.read_text()) if listed.exists() else {}
    return CONFIG / "secrets" / names.get(str(universe), "opencloud_api_key")


def call(universe, method, path, body=None, content_type="application/json", tries=1, key_path=None):
    # A key has no spaces in it; a wrapped file would otherwise be printed by http.client's header error.
    key = "".join((key_path or key_file(universe)).read_text().split())
    request = urllib.request.Request(base() + path, data=body, method=method, headers={"x-api-key": key})
    if body is not None:
        request.add_header("Content-Type", content_type)
    if method == "GET":
        tries = max(tries, 4)  # reading twice changes nothing; one bad gateway must not lose a long run
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=300) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                print("roblox_cloud: rate limited, try again shortly", file=sys.stderr)
                sys.exit(75)
            if error.code >= 500 and attempt < tries:
                time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")) * attempt)
                continue
            detail = error.read(600).decode(errors="replace").replace(key, "<key>")
            raise Failed(f"roblox_cloud: {method} {path} -> {error.code} {detail}", error.code)
        except (OSError, http.client.HTTPException):  # no answer at all
            if method != "GET" or attempt == tries:
                raise  # a change may have been taken: never sent again from here
            time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")) * attempt)


def upload(universe, place, file, live, tries=1):
    content_type = "application/octet-stream" if file.suffix == ".rbxl" else "application/xml"
    kind = "Published" if live else "Saved"
    out = call(universe, "POST", f"/universes/v1/{universe}/places/{place}/versions?versionType={kind}",
               file.read_bytes(), content_type, tries=tries)
    print(f"{kind} version {out['versionNumber']} of place {place}", flush=True)
    return out["versionNumber"]


def built_from(file, repo):
    """The commit of the checkout holding this place, if the game's repo knows that commit."""
    head = subprocess.run(["git", "-C", str(file.resolve().parent), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    known = head and not subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{head}^{{commit}}"],
                                        capture_output=True).returncode
    return head if known else None


def log_release(key, version, commit=None, digest=None):
    import factory

    if version is None:
        print(f"roblox_cloud: which version of {key} is live is unknown. Check Creator Hub > Version History, then: "
              f"python3 scripts/factory.py record-publish {key} --version N --commit SHA", file=sys.stderr)
    return factory.append_publish(key, version, commit, digest)


def build_of_another_game(file, key):
    """The other registered game this place file comes from, when it does not come from `key`'s own checkout."""
    import factory

    games = factory.load_games()
    mine = factory.game_dir(games[key]).resolve()
    for name, game in games.items():
        theirs = factory.game_dir(game).resolve()
        if (name != key and theirs != mine and theirs.is_dir() and not built_from(file, mine)
                and (file.resolve().is_relative_to(theirs) or built_from(file, theirs))):
            return name
    return None


def publish_live(universe, place, file):
    import factory

    key = factory.game_at(universe, place)
    if not key:
        upload(universe, place, file, True)
        return 0
    # proposed(claude, 2026-12-16): a build from another game's checkout never replaces this game for its players.
    if other := build_of_another_game(file, key):
        sys.exit(f"roblox_cloud: nothing sent. {file} is a build of {other}, and universe {universe} is {key}.")
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    key_file(universe).read_text()  # a missing key stops here, with nothing sent and nothing to log
    commit = built_from(file, factory.game_dir(factory.load_games()[key]))
    factory.open_publish_log().close()  # so does a release log that cannot be written
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # a `timeout` mid-upload is still logged
    try:
        version = upload(universe, place, file, True)
    except Failed as error:
        if error.status >= 500:
            log_release(key, None, commit, digest)
        raise
    except SystemExit:  # rate limited or a refused address: Roblox took nothing
        raise
    except BaseException:  # anything else after sending: it may be live
        log_release(key, None, commit, digest)
        raise
    return 0 if log_release(key, version, commit, digest) else 1


def test(file, specs, timeout):
    """Each upload is its own version, so games testing at the same time do not see each other's code."""
    # Uploads of one place that land together get a 500 (measured 14 Dec 2026), so this one is tried again.
    version = upload(*TEST_GAME, file, False, tries=6)
    failed = []
    for spec in [SMOKE, *specs]:
        print(f"== {spec.name}", flush=True)
        if run(*TEST_GAME, spec.read_text(), version, timeout):
            failed.append(spec.name)
    print(f"{1 + len(specs) - len(failed)} of {1 + len(specs)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def run(universe, place, script, version, timeout, accepted=None):
    at = f"/versions/{version}" if version else ""
    task = call(universe, "POST", f"/cloud/v2/universes/{universe}/places/{place}{at}/luau-execution-session-tasks",
                json.dumps({"script": script, "timeout": f"{timeout}s"}).encode())
    if accepted:
        accepted()
    deadline = time.monotonic() + timeout + 120  # queueing comes before the script's own limit
    while task.get("state") not in ("COMPLETE", "FAILED", "CANCELLED"):
        if time.monotonic() > deadline:
            sys.exit(f"roblox_cloud: still {task.get('state')} after {timeout + 120}s: {task.get('path')}")
        time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")))
        task = call(universe, "GET", f"/cloud/v2/{task['path']}")
    logs = call(universe, "GET", f"/cloud/v2/{task['path']}/logs")
    for chunk in logs.get("luauExecutionSessionTaskLogs", []):
        for line in chunk.get("messages", []):
            print(line)
    print(task["state"], json.dumps(task.get("output", {}).get("results", task.get("error"))))
    return 0 if task["state"] == "COMPLETE" else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("publish", "run", "test"))
    ap.add_argument("file", type=Path)
    ap.add_argument("specs", type=Path, nargs="*", help="test: Luau scripts to run against the uploaded build")
    ap.add_argument("--universe", type=int, default=TEST_GAME[0])
    ap.add_argument("--place", type=int, default=TEST_GAME[1])
    ap.add_argument("--live", action="store_true", help="publish: make this the version players get; run: allow a save on a real game")
    ap.add_argument("--version", type=int, help="run: against this place version instead of the newest")
    ap.add_argument("--timeout", type=int, default=60, help="run: seconds the script may take (Roblox allows 300)")
    args = ap.parse_args()
    if args.action == "test":
        if (args.universe, args.place) != TEST_GAME or args.live:
            ap.error("test runs on the private test game only")
        return test(args.file, args.specs, args.timeout)
    if args.specs:
        ap.error("only test takes more than one file")
    if args.action == "publish":
        if args.live:
            return publish_live(args.universe, args.place, args.file)
        upload(args.universe, args.place, args.file, False)
        return 0
    script = args.file.read_text()
    # proposed(claude, 2026-12-14): a cloud save is live at once, so a real game needs --live said out loud.
    if "SavePlaceAsync" in script and args.universe != TEST_GAME[0] and not args.live:
        sys.exit("roblox_cloud: this script saves the place, which players get at once. Add --live if that is meant.")
    saved = None
    if "SavePlaceAsync" in script and args.live:
        import factory

        # The script's save names no version, so the log says so from the moment Roblox takes the script.
        if key := factory.game_at(args.universe, args.place):
            saved = lambda: log_release(key, None)  # noqa: E731
    return run(args.universe, args.place, script, args.version, args.timeout, saved)


if __name__ == "__main__":
    sys.exit(main())
