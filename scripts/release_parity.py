#!/usr/bin/env python3
"""Release asset parity gate: assets.lock.json, asset mapping and build_release.py.

One standard lock format for every game, so the incremental uploader and the
release build can never disagree about what shipped:

    {
      "version": 1,
      "game": "untitled-anime-card-game",
      "assets": {
        "cards/shadow_monarch.png": {
          "path": "assets/images/cards/shadow_monarch.png",
          "sha256": "<hex>", "bytes": 12345,
          "assetId": "rbxassetid://123456"
        }
      }
    }

`assets` may also be a list of entries carrying a "key". A missing assetId means
"not uploaded yet": the uploader uploads those, records the id with `record`,
and `check` then proves the lock, the files and the project's asset mapping agree.

    python3 scripts/release_parity.py check --lock assets.lock.json --root .
    python3 scripts/release_parity.py pending --lock assets.lock.json
    python3 scripts/release_parity.py record --lock assets.lock.json --key cards/a.png --asset-id rbxassetid://1

check exits 0 only when every recorded file exists with its recorded sha256 and
size, ids are unique, and (with --mapping) the mapping covers exactly the
uploaded entries with the same ids. --strict also fails on unhashed entries and
orphan files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    def unique(pairs):  # proposed(claude, 2026-12-15): a repeated key silently hides an entry
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise SystemExit(f"{path}: duplicate key {k!r}")
            obj[k] = v
        return obj
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except FileNotFoundError:
        raise SystemExit(f"{path} does not exist")
    except json.JSONDecodeError as err:
        raise SystemExit(f"{path} is not valid JSON: {err}")


def normalize_assets(lock: dict[str, Any]) -> list[dict[str, Any]]:
    raw = lock.get("assets")
    entries: list[dict[str, Any]] = []
    if isinstance(raw, dict):
        for key, value in raw.items():
            if not isinstance(value, dict):
                raise SystemExit(f"lock entry {key!r} must be an object")
            entries.append({"key": key, **value})
    elif isinstance(raw, list):
        for value in raw:
            if not isinstance(value, dict) or not value.get("key"):
                raise SystemExit("every list entry in the lock needs a key")
            entries.append(dict(value))
    else:
        raise SystemExit("the lock has no assets object or list")
    return entries


def normalize_mapping(raw: Any) -> dict[str, str]:
    if isinstance(raw, dict) and isinstance(raw.get("assets"), dict):
        raw = raw["assets"]
    if not isinstance(raw, dict):
        raise SystemExit("the mapping must be a JSON object of key -> asset id")
    return {str(k): str(v) for k, v in raw.items()}


def check(
    lock_path: Path,
    *,
    root: Path = Path("."),
    mapping_path: Path | None = None,
    assets_dir: Path | None = None,
    strict: bool = False,
    place_id: int | None = None, universe_id: int | None = None,
) -> dict[str, Any]:
    lock = load_json(lock_path)
    if lock.get("version") != 1:
        raise SystemExit(f"{lock_path}: unsupported lock version {lock.get('version')!r} (want 1)")
    entries = normalize_assets(lock)
    problems: list[str] = []
    warnings: list[str] = []
    pending: list[str] = []
    seen_keys: dict[str, str] = {}
    seen_ids: dict[str, str] = {}
    known_paths: set[Path] = set()

    # proposed(claude, 2026-12-15): a lock for another destination must not release here
    for field, expected in (("placeId", place_id), ("universeId", universe_id)):
        if expected is not None and str(lock.get(field)) != str(expected):
            have = lock.get(field)
            problems.append(f"wrong {field}: expected {expected}, lock has {have}" if have is not None else
                            f"unbound lock: add \"{field}\": {expected} to {lock_path.name} so it releases only there")
    if not entries:
        problems.append("the lock has no assets")

    by_key = {e["key"]: e for e in entries}
    for entry in entries:
        key = str(entry["key"])
        rel = entry.get("path") or key
        path = (root / rel).resolve()
        if not path.is_relative_to(root.resolve()):
            problems.append(f"{key}: asset path outside root")  # proposed(claude, 2026-12-15)
            continue
        known_paths.add(path)
        if key in seen_keys:
            problems.append(f"duplicate key {key!r}")
        seen_keys[key] = str(path)
        asset_id = entry.get("assetId")
        # proposed(claude, 2026-12-15): one upload may back two keys only when the files are identical.
        if "aliasOf" in entry:
            origin = by_key.get(entry["aliasOf"], {})
            if (not asset_id or asset_id != origin.get("assetId") or "aliasOf" in origin
                    or not entry.get("sha256") or entry["sha256"] != origin.get("sha256")):
                problems.append(f"{key}: asset alias must reference an identical hashed original and id")
        elif asset_id:
            if asset_id in seen_ids:
                problems.append(f"asset id {asset_id!r} is used by both {seen_ids[asset_id]!r} and {key!r}")
            seen_ids[asset_id] = key
        else:
            pending.append(key)
        if not path.is_file():
            problems.append(f"{key}: file is missing: {path}")
            continue
        recorded = entry.get("sha256")
        if recorded:
            actual = _sha256(path)
            if actual != recorded:
                problems.append(f"{key}: sha256 changed (lock {recorded[:12]}, file {actual[:12]})")
        elif strict:
            problems.append(f"{key}: no sha256 recorded")
        else:
            warnings.append(f"{key}: no sha256 recorded")
        size = entry.get("bytes")
        if size is not None and int(size) != path.stat().st_size:
            problems.append(f"{key}: size changed (lock {size}, file {path.stat().st_size})")

    if mapping_path is not None:
        mapping = normalize_mapping(load_json(mapping_path))
        if strict and pending:  # proposed(claude, 2026-12-15): a release map may not skip an asset
            problems.append(f"{len(pending)} pending assets have no release id")
        lock_ids = {str(e["key"]): str(e.get("assetId")) for e in entries if e.get("assetId")}
        for key, asset_id in mapping.items():
            if key not in lock_ids:
                problems.append(f"mapping has {key!r}, but the lock has no uploaded entry for it")
            elif lock_ids[key] != asset_id:
                problems.append(f"mapping id for {key!r} is {asset_id!r}, lock says {lock_ids[key]!r}")
        for key, asset_id in lock_ids.items():
            if key not in mapping:
                problems.append(f"{key!r} is uploaded ({asset_id}) but missing from the mapping")

    if assets_dir is not None:
        base = (root / assets_dir).resolve()
        if not base.is_dir():
            problems.append(f"assets dir is missing: {base}")
        else:
            for file in sorted(base.rglob("*")):
                if file.is_file() and file.resolve() not in known_paths:
                    msg = f"orphan file not in the lock: {file.relative_to(base)}"
                    (problems if strict else warnings).append(msg)

    return {
        "ok": not problems,
        "lock": str(lock_path),
        "asset_count": len(entries),
        "uploaded_count": len(entries) - len(pending),
        "pending": pending,
        "problems": problems,
        "warnings": warnings,
    }


def record_upload(lock_path: Path, key: str, asset_id: str, *, force: bool = False) -> dict[str, Any]:
    lock = load_json(lock_path)
    entries = normalize_assets(lock)
    entry = next((e for e in entries if e["key"] == key), None)
    if entry is None:
        raise SystemExit(f"{lock_path}: no entry {key!r}")
    old = entry.get("assetId")
    if old and old != asset_id and not force:
        raise SystemExit(
            f"{key!r} already has {old!r}; refusing to overwrite it with {asset_id!r} without --force"
        )
    if old == asset_id:
        return {"ok": True, "changed": False, "key": key, "assetId": asset_id}
    backup = lock_path.with_suffix(lock_path.suffix + ".bak")
    backup.write_bytes(lock_path.read_bytes())
    entry["assetId"] = asset_id
    if isinstance(lock.get("assets"), dict):
        lock["assets"][key] = {k: v for k, v in entry.items() if k != "key"}
    else:
        lock["assets"] = entries
    tmp = lock_path.with_suffix(lock_path.suffix + ".tmp")
    tmp.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, lock_path)
    return {"ok": True, "changed": True, "key": key, "assetId": asset_id, "backup": str(backup)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    chk = sub.add_parser("check", help="verify the lock, files, ids and mapping agree")
    chk.add_argument("--lock", required=True)
    chk.add_argument("--root", default=".", help="project root that entry paths are relative to")
    chk.add_argument("--placeId", type=int)
    chk.add_argument("--universeId", type=int)
    chk.add_argument("--mapping", help="JSON mapping of key -> asset id produced by the release build")
    chk.add_argument("--assets-dir", help="scan this folder (under root) for orphan files")
    chk.add_argument("--strict", action="store_true", help="fail on unhashed entries and orphans")
    chk.add_argument("--json", action="store_true")

    pen = sub.add_parser("pending", help="list entries with no asset id yet (the upload queue)")
    pen.add_argument("--lock", required=True)
    pen.add_argument("--root", default=".")
    pen.add_argument("--json", action="store_true")

    rec = sub.add_parser("record", help="record one uploaded asset id in the lock (keeps a .bak)")
    rec.add_argument("--lock", required=True)
    rec.add_argument("--key", required=True)
    rec.add_argument("--asset-id", required=True)
    rec.add_argument("--force", action="store_true")
    rec.add_argument("--json", action="store_true")

    args = parser.parse_args()
    if args.command == "check":
        result = check(
            Path(args.lock),
            root=Path(args.root),
            mapping_path=Path(args.mapping) if args.mapping else None,
            assets_dir=Path(args.assets_dir) if args.assets_dir else None,
            strict=args.strict, place_id=args.placeId, universe_id=args.universeId,
        )
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(
                f"{result['asset_count']} assets, {result['uploaded_count']} uploaded, "
                f"{len(result['pending'])} pending"
            )
            for warning in result["warnings"]:
                print(f"warn: {warning}")
            for problem in result["problems"]:
                print(f"FAIL: {problem}")
            print("PASS: the lock, files and mapping agree" if result["ok"] else "FAILED")
        return 0 if result["ok"] else 1
    if args.command == "pending":
        lock = load_json(Path(args.lock))
        entries = normalize_assets(lock)
        pending = [e["key"] for e in entries if not e.get("assetId")]
        if args.json:
            print(json.dumps({"pending": pending, "count": len(pending)}, indent=2))
        else:
            for key in pending:
                print(key)
            print(f"{len(pending)} pending")
        return 0
    result = record_upload(Path(args.lock), args.key, args.asset_id, force=args.force)
    print(json.dumps(result, indent=2) if args.json else f"{result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
