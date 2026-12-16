#!/usr/bin/env python3
"""Is the live game the build you think it is? Compares every script in the place with a built .rbxlx.

  live_diff.py build.rbxlx --universe U --place P [--version N]

Read only, through Open Cloud (roblox_cloud.py): no Studio, no sign-in. Run it before publishing with a
build of the commit you believe is live (anything listed is someone else's newer work), and after
publishing with the build you sent. --version defaults to the newest saved version, which can be newer
than the published one. Exit 0: the same. Exit 1: different, no scripts in the build, or Roblox refused.
"""
import argparse
import contextlib
import hashlib
import io
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import roblox_cloud

ROOTS = ("ReplicatedStorage", "ReplicatedFirst", "ServerScriptService", "ServerStorage", "StarterPlayer",
         "StarterGui", "StarterPack", "Workspace", "SoundService", "Lighting")
SCRIPTS = ("Script", "LocalScript", "ModuleScript")
# The engine adds these to a running place; a build without its own has nothing to compare them with.
ENGINE_OWN = tuple(f"StarterPlayer/StarterPlayerScripts/{name}"
                   for name in ("PlayerModule", "PlayerScriptsLoader", "RbxCharacterSounds"))

READ = """
local function h(s) local v = 0 s = (s:gsub("\\r", "")) for k = 1, #s do v = (v * 31 + string.byte(s, k)) % 4294967296 end return v end
local out = {}
for _, root in ipairs({ROOT_NAMES}) do
  for _, d in ipairs(game:GetService(root):GetDescendants()) do
    if d:IsA("LuaSourceContainer") then
      local path, n = d.Name, d.Parent
      while n and n ~= game do path, n = n.Name .. "/" .. path, n.Parent end
      table.insert(out, {path, h(d.Source)})
    end
  end
end
return game:GetService("HttpService"):JSONEncode({version = game.PlaceVersion, scripts = out})
""".replace("ROOT_NAMES", ", ".join(f'"{r}"' for r in ROOTS))


def source_hash(source: str) -> int:
    value = 0
    for byte in source.replace("\r", "").encode():
        value = (value * 31 + byte) % 4294967296
    return value


def build_scripts(place: Path) -> Counter:
    """(path, hash) of every script under the roots. A Counter: Roblox allows two children with one name."""
    found: Counter = Counter()

    def text(item, name):
        for prop in item.findall("Properties/*"):
            if prop.get("name") == name:
                return prop.text or ""
        return ""

    def walk(item, path):
        for child in item.findall("Item"):
            here = f"{path}/{text(child, 'Name')}"
            if child.get("class") in SCRIPTS:
                found[(here, source_hash(text(child, "Source")))] += 1
            walk(child, here)

    for service in ET.parse(place).getroot().findall("Item"):
        if service.get("class") in ROOTS:
            walk(service, service.get("class"))
    return found


def live_scripts(universe: int, place: int, version: int | None) -> tuple[int, Counter]:
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        failed = roblox_cloud.run(universe, place, READ, version, 120)
    lines = [line for line in printed.getvalue().splitlines() if line.startswith("COMPLETE ")]
    if failed or not lines:
        sys.exit("live_diff: could not read the place:\n" + printed.getvalue()[-800:])
    data = json.loads(json.loads(lines[-1][len("COMPLETE "):])[0])
    return data["version"], Counter((path, value) for path, value in data["scripts"])


def compare(build: Counter, live: Counter) -> dict[str, list[str]]:
    built = {path for path, _ in build}
    live = Counter({(path, value): n for (path, value), n in live.items()
                    if path in built or not any(path == own or path.startswith(own + "/") for own in ENGINE_OWN)})
    only_build = {path for path, _ in (build - live).elements()}
    only_live = {path for path, _ in (live - build).elements()}
    return {"differ": sorted(only_build & only_live), "only in build": sorted(only_build - only_live),
            "only live": sorted(only_live - only_build)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", type=Path)
    ap.add_argument("--universe", type=int, required=True)
    ap.add_argument("--place", type=int, required=True)
    ap.add_argument("--version", type=int)
    ap.add_argument("--receipt", type=Path, help="write JSON evidence for the exact place version and build")
    args = ap.parse_args()
    if args.receipt and args.receipt.resolve() == args.build.resolve():
        ap.error("receipt must not replace the build")
    if args.build.suffix != ".rbxlx":
        ap.error("the build must be an .rbxlx (XML) file")
    digest = hashlib.sha256(args.build.read_bytes()).hexdigest()
    build = build_scripts(args.build)
    if not build:  # proposed(claude, 2026-12-15): an empty or wrong file must not come out as "the same"
        sys.exit(f"live_diff: no scripts in {args.build}, nothing to compare")
    version, live = live_scripts(args.universe, args.place, args.version)
    found = compare(build, live)
    same = sum((build & live).values())
    print(f"place version {version}: {same} scripts the same, " +
          ", ".join(f"{len(v)} {k}" for k, v in found.items()))
    print(f"build {args.build} sha256 {digest}")
    for kind, paths in found.items():
        for path in paths:
            print(f"  {kind}: {path}")
    ok = (not any(found.values()) and same > 0 and (args.version is None or version == args.version)
          and hashlib.sha256(args.build.read_bytes()).hexdigest() == digest)
    if args.receipt:
        args.receipt.parent.mkdir(exist_ok=True, parents=True)
        row = {"ok": ok, "universe": args.universe, "place": args.place, "version": version,
               "sha256": digest, "same": same, "changes": found}
        args.receipt.write_text(json.dumps(row, indent=2) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
