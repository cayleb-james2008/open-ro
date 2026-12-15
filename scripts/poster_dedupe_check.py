#!/usr/bin/env python3
"""Global Used-Thumbnail-Poster Dedupe Registry & Gate.

Fail-closed check ensuring every single thumbnail in every game uses a brand-new,
never-before-used Pinterest poster reference (unique pin ID, image sha256, and
normalized poster title), both against ~/Work/vault/references/used-thumbnail-posters.json
and within multi-thumbnail batches.

Usage:
  python3 scripts/poster_dedupe_check.py status
  python3 scripts/poster_dedupe_check.py check --pin-url https://www.pinterest.com/pin/123456/ --poster-file ref1.jpg
  python3 scripts/poster_dedupe_check.py check --batch-json batch_posters.json
  python3 scripts/poster_dedupe_check.py record --game apx --thumbnail thumb_01.png --pin-url https://www.pinterest.com/pin/123456/ --poster-file ref1.jpg
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

DEFAULT_REGISTRY_PATH = Path.home() / "Work" / "vault" / "references" / "used-thumbnail-posters.json"
PIN_RE = re.compile(r"^https?://(?:[a-z0-9-]+\.)?pinterest\.com/pin/(\d+)(?:[/?#].*)?$", re.IGNORECASE)
ALLOWED_POSTER_SEARCH_QUERIES = {"movie poster", "movie posters"}


def validate_search_query(query: str) -> str | None:
    """Return normalized query if strictly generic 'movie poster'/'movie posters', else None."""
    norm = normalize_name(query)
    return norm if norm in ALLOWED_POSTER_SEARCH_QUERIES else None


def extract_pin_id(pin_url: str) -> str | None:
    m = PIN_RE.match((pin_url or "").strip())
    return m.group(1) if m else None


def normalize_name(name: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (name or "").lower()))


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def load_registry(registry_path: Path = DEFAULT_REGISTRY_PATH) -> dict[str, Any]:
    if not registry_path.is_file():
        return {
            "schema_version": 1,
            "updated": dt.date.today().isoformat(),
            "used_pin_ids": [],
            "used_sha256s": [],
            "used_poster_names": [],
            "entries": [],
        }
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    data.setdefault("schema_version", 1)
    data.setdefault("used_pin_ids", [])
    data.setdefault("used_sha256s", [])
    data.setdefault("used_poster_names", [])
    data.setdefault("entries", [])
    return data


def save_registry(data: dict[str, Any], registry_path: Path = DEFAULT_REGISTRY_PATH) -> None:
    data["updated"] = dt.date.today().isoformat()
    data["used_pin_ids"] = sorted({str(x) for x in data.get("used_pin_ids", []) if str(x)})
    data["used_sha256s"] = sorted({str(x).lower() for x in data.get("used_sha256s", []) if str(x)})
    data["used_poster_names"] = sorted({normalize_name(str(x)) for x in data.get("used_poster_names", []) if normalize_name(str(x))})
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = registry_path.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(registry_path)


def check_posters(
    items: list[dict[str, Any]],
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> dict[str, Any]:
    """Validate that every candidate poster item is valid and strictly unused globally and intra-batch."""
    if not items:
        raise ValueError("At least one poster candidate is required")

    reg = load_registry(registry_path)
    known_pins = {str(x) for x in reg.get("used_pin_ids", [])}
    known_hashes = {str(x).lower() for x in reg.get("used_sha256s", [])}
    known_names = {normalize_name(str(x)) for x in reg.get("used_poster_names", []) if normalize_name(str(x))}

    batch_pins: set[str] = set()
    batch_hashes: set[str] = set()
    batch_names: set[str] = set()
    violations: list[dict[str, Any]] = []
    resolved_items: list[dict[str, Any]] = []

    for idx, item in enumerate(items):
        pin_url = str(item.get("pin_url", "")).strip()
        poster_file = Path(str(item.get("poster_file", "")))
        poster_name = str(item.get("poster_name", "")).strip()
        search_query = str(item.get("search_query", "")).strip()
        game = str(item.get("game", "")).strip()
        thumbnail = str(item.get("thumbnail", "")).strip()

        norm_query = validate_search_query(search_query)
        if not norm_query:
            violations.append(
                {
                    "index": idx,
                    "reason": "non_generic_pinterest_search_query",
                    "search_query": search_query,
                    "required": sorted(ALLOWED_POSTER_SEARCH_QUERIES),
                }
            )

        pin_id = extract_pin_id(pin_url)
        if not pin_id:
            violations.append({"index": idx, "reason": "invalid_pin_url", "pin_url": pin_url})
        elif pin_id in known_pins:
            violations.append({"index": idx, "reason": "reused_pin_id_global", "pin_id": pin_id, "pin_url": pin_url})
        elif pin_id in batch_pins:
            violations.append({"index": idx, "reason": "duplicate_pin_id_in_batch", "pin_id": pin_id, "pin_url": pin_url})
        else:
            batch_pins.add(pin_id)

        sha = ""
        if not str(poster_file) or not poster_file.is_file():
            violations.append({"index": idx, "reason": "missing_poster_file", "poster_file": str(poster_file)})
        elif poster_file.stat().st_size == 0:
            violations.append({"index": idx, "reason": "empty_poster_file", "poster_file": str(poster_file)})
        else:
            sha = file_sha256(poster_file).lower()
            if sha in known_hashes:
                violations.append({"index": idx, "reason": "reused_poster_sha256_global", "sha256": sha, "poster_file": str(poster_file)})
            elif sha in batch_hashes:
                violations.append({"index": idx, "reason": "duplicate_poster_sha256_in_batch", "sha256": sha, "poster_file": str(poster_file)})
            else:
                batch_hashes.add(sha)

        norm_name = normalize_name(poster_name)
        if norm_name:
            if norm_name in known_names:
                violations.append({"index": idx, "reason": "reused_poster_name_global", "poster_name": poster_name})
            elif norm_name in batch_names:
                violations.append({"index": idx, "reason": "duplicate_poster_name_in_batch", "poster_name": poster_name})
            else:
                batch_names.add(norm_name)

        resolved_items.append(
            {
                "game": game,
                "thumbnail": thumbnail,
                "poster_name": poster_name,
                "search_query": norm_query or search_query,
                "pin_id": pin_id or "",
                "pin_url": f"https://www.pinterest.com/pin/{pin_id}/" if pin_id else pin_url,
                "sha256": sha,
                "poster_file": str(poster_file),
            }
        )

    return {
        "ok": len(violations) == 0,
        "registry": str(registry_path),
        "checked": len(items),
        "violations": violations,
        "items": resolved_items,
    }


def record_posters(
    items: list[dict[str, Any]],
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> dict[str, Any]:
    report = check_posters(items, registry_path=registry_path)
    if not report["ok"]:
        return report

    reg = load_registry(registry_path)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for item in report["items"]:
        if item["pin_id"]:
            reg["used_pin_ids"].append(item["pin_id"])
        if item["sha256"]:
            reg["used_sha256s"].append(item["sha256"])
        if normalize_name(item["poster_name"]):
            reg["used_poster_names"].append(normalize_name(item["poster_name"]))
        reg["entries"].append({**item, "recorded_at": now})

    save_registry(reg, registry_path)
    return {
        "ok": True,
        "recorded": len(report["items"]),
        "registry": str(registry_path),
        "total_pins": len(reg["used_pin_ids"]),
        "total_sha256s": len(reg["used_sha256s"]),
    }


def _items_from_args(args: argparse.Namespace) -> list[dict[str, Any]]:
    if getattr(args, "batch_json", None):
        raw = json.loads(Path(args.batch_json).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw = raw.get("posters") or raw.get("items") or []
        return list(raw)
    return [
        {
            "game": args.game or "",
            "thumbnail": args.thumbnail or "",
            "poster_name": args.poster_name or "",
            "search_query": args.search_query or "",
            "pin_url": args.pin_url,
            "poster_file": str(args.poster_file),
        }
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fail-closed global Pinterest poster dedupe check & registry")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="Inspect registry counts")
    p_st.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)

    for name in ("check", "record"):
        p = sub.add_parser(name, help=f"{name.title()} unused Pinterest poster refs")
        p.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
        p.add_argument("--batch-json", type=Path, help="JSON list (or {posters:[...]}) of candidates")
        p.add_argument("--pin-url", default="")
        p.add_argument("--poster-file", type=Path, default=Path(""))
        p.add_argument("--search-query", default="", help="Must be generic 'movie poster' or 'movie posters' on signed-in Pinterest")
        p.add_argument("--poster-name", default="")
        p.add_argument("--game", default="")
        p.add_argument("--thumbnail", default="")

    args = ap.parse_args(argv)
    if args.cmd == "status":
        reg = load_registry(args.registry)
        print(
            json.dumps(
                {
                    "ok": True,
                    "registry": str(args.registry),
                    "used_pin_ids": len(reg.get("used_pin_ids", [])),
                    "used_sha256s": len(reg.get("used_sha256s", [])),
                    "used_poster_names": len(reg.get("used_poster_names", [])),
                    "entries": len(reg.get("entries", [])),
                },
                indent=2,
            )
        )
        return 0

    items = _items_from_args(args)
    if args.cmd == "check":
        res = check_posters(items, registry_path=args.registry)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    if args.cmd == "record":
        res = record_posters(items, registry_path=args.registry)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
