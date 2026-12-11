#!/usr/bin/env python3
"""One line per art run, so we can see which routes and settings Cayleb keeps.

  add   after a run: character, action, route, seconds, generations, and the check JSON
        (pixel_frames / pixel_from_video / ui_motion_forge output) -> which checks failed
  kept  after Cayleb grades it: kept or redo, with his words if he gave any
  show  the log as a table (kept rate per route)

The log is JSON lines (default art/runs.jsonl in the game repo).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path


def failed_checks(rep: dict) -> list[str]:
    """Names of the checks a report failed, e.g. 'clips out of frame', 'palette loss'."""
    probs = rep.get("problems") or ([rep["problem"]] if rep.get("problem") else [])
    names = []
    for p in probs:
        p = re.sub(r"^frame \d+: ", "", str(p))
        p = re.sub(r"[-+]?\d+(\.\d+)?%?", "#", p)
        p = p.split(";")[0].split(". ")[0].strip()
        if p not in names:
            names.append(p)
    return names


def read(log: Path) -> list[dict]:
    return [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", default="art/runs.jsonl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("--character", required=True); p.add_argument("--action", required=True)
    p.add_argument("--route", required=True, help="e.g. puppet-ltx25-depth-0.6, pixellab")
    p.add_argument("--seconds", type=float, required=True); p.add_argument("--generations", type=int, required=True)
    p.add_argument("--check", help="the run's check JSON"); p.add_argument("--note", default="")
    p = sub.add_parser("kept")
    p.add_argument("--id", required=True); p.add_argument("--verdict", choices=["kept", "redo"], required=True)
    p.add_argument("--words", default="", help="Cayleb's own words, if any")
    sub.add_parser("show")
    a = ap.parse_args(argv)
    log = Path(a.log)
    if a.cmd == "add":
        rep = json.loads(Path(a.check).read_text()) if a.check else {}
        row = {"id": time.strftime("%Y%m%dT%H%M%S") + f"-{a.character}-{a.action}", "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "character": a.character, "action": a.action, "route": a.route, "seconds": a.seconds,
               "generations": a.generations, "pass": rep.get("pass"), "failed": failed_checks(rep),
               "kept": None, "note": a.note}
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row))
        return 0
    rows = read(log)
    if a.cmd == "kept":
        hit = [r for r in rows if r["id"] == a.id]
        if not hit:
            print(f"no run {a.id} in {log}", file=sys.stderr)
            return 1
        hit[0]["kept"] = a.verdict
        hit[0]["ownerWords"] = a.words
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(json.dumps(hit[0]))
        return 0
    by = {}
    for r in rows:
        s = by.setdefault(r["route"], {"runs": 0, "passed": 0, "graded": 0, "kept": 0, "seconds": 0.0})
        s["runs"] += 1; s["passed"] += bool(r.get("pass")); s["seconds"] += r.get("seconds", 0)
        if r.get("kept"):
            s["graded"] += 1; s["kept"] += r["kept"] == "kept"
    print(json.dumps(by, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
