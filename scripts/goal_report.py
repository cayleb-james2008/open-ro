#!/usr/bin/env python3
"""Delusional goals, proven floors (playbook/rules/delusional-goals.md).

owner(2026-12-11), on Hassan's test of Lauren Tan's "prompts should feel a little delusional":
"delusional goals do actually work, but you have to ask the AI to prove where the limit is."

`check` passes a goal report only when:
  * it names the goal, the metric, which way is better, a target and one fixed benchmark;
  * it has a measured before AND after on that benchmark (a claimed win with no numbers fails);
  * the target was hit, OR the worker proved the floor (the bottleneck named, at least two
    things tried with their measurements, evidence) AND a fresh agent tried once to beat that
    floor and it held;
  * no existing test, grader, rubric or benchmark file was edited, renamed or deleted
    (with --repo; adding new tests is fine).

`compare` picks between workflows or prompts the way the reel did: the same task, each variant
run at least three times in fresh sessions, judged on the measured numbers, not impressions.

Usage:
  python3 scripts/goal_report.py check report.json [--repo DIR --base origin/main]
  python3 scripts/goal_report.py compare runs.json
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

PROTECTED = re.compile(r"(^|/)(tests?|spec|specs|graders?|rubrics?|bench(marks?)?)(/|$)"
                       r"|(^|/)test_[^/]*$|_test\.[^/]+$|\.spec\.[^/]+$|(^|/)[^/]*(grader|rubric|bench)[^/]*$",
                       re.I)


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def touched_protected(repo: Path, base: str) -> list[str]:
    """Existing test/grader/benchmark files edited, renamed or deleted since `base` (committed
    or not). New files are fine: adding a test never loosens one."""
    out = set()
    for args in (["diff", "--name-status", f"{base}...HEAD"], ["diff", "--name-status", "HEAD"]):
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
        for line in r.stdout.splitlines():
            parts = line.split("\t")
            st = parts[0][:1]
            if st in ("M", "D", "R") and PROTECTED.search(parts[1]):
                out.add(parts[1])
    return sorted(out)


def check(rep: dict, protected_changes: list[str] | None = None) -> list[str]:
    probs = []
    for k in ("goal", "metric", "benchmark"):
        if not str(rep.get(k, "")).strip():
            probs.append(f"no {k}: name the {k} before any work starts")
    better = rep.get("better")
    if better not in ("lower", "higher"):
        probs.append('"better" must be "lower" or "higher"')
    if not _num(rep.get("target")):
        probs.append("no numeric target: a goal that is a number needs a (delusional) target number")
    before, after = (rep.get("before") or {}).get("value"), (rep.get("after") or {}).get("value")
    if not _num(before) or not _num(after):
        probs.append("no measured before AND after on the benchmark: a claimed result without both numbers fails")
    for side in ("before", "after"):
        b = (rep.get(side) or {}).get("benchmark")
        if b and rep.get("benchmark") and b != rep["benchmark"]:
            probs.append(f"{side} was measured on a different benchmark ({b}); use the one fixed benchmark")
    if protected_changes:
        probs.append("tests, graders or benchmarks were edited, renamed or deleted: " + ", ".join(protected_changes))
    if rep.get("testsTouched") is True:
        probs.append("report says tests were touched: never edit, skip or loosen a test, grader or benchmark")
    if probs:
        return probs
    hit = after <= rep["target"] if better == "lower" else after >= rep["target"]
    if hit:
        return []
    fl = rep.get("floor") or {}
    if not fl:
        return [f"target {rep['target']} not reached ({after}) and no floor proof: prove the floor or keep going"]
    if not str(fl.get("bottleneck", "")).strip():
        probs.append("floor claim names no bottleneck (what physically stops it going further)")
    tried = fl.get("tried") or []
    if len(tried) < 2 or not all(_num((t or {}).get("value")) for t in tried):
        probs.append("floor claim needs at least two things tried, each with its measured value")
    if not str(fl.get("evidence", "")).strip():
        probs.append("floor claim has no evidence (profile, measurement or math showing the limit)")
    ch = fl.get("challenge") or {}
    if ch.get("result") == "beaten":
        probs.append(f"a fresh agent beat the claimed floor ({ch.get('value')}): it wasn't the floor; push on from there")
    elif ch.get("result") != "held":
        probs.append("floor not challenged: a fresh agent gets one try to beat it before it stands")
    return probs


def compare(runs: dict) -> dict:
    better = runs.get("better")
    if better not in ("lower", "higher"):
        raise SystemExit('"better" must be "lower" or "higher"')
    vs = runs.get("variants") or {}
    rows, probs = {}, []
    for name, vals in vs.items():
        vals = [v for v in vals if _num(v)]
        if len(vals) < 3:
            probs.append(f"{name}: {len(vals)} runs; run each variant at least 3 times in fresh sessions")
        if vals:
            rows[name] = {"runs": len(vals), "median": statistics.median(vals), "best": min(vals) if better == "lower" else max(vals),
                          "worst": max(vals) if better == "lower" else min(vals)}
    res = {"metric": runs.get("metric"), "better": better, "variants": rows, "problems": probs}
    if len(rows) >= 2 and not probs:
        order = sorted(rows, key=lambda n: rows[n]["median"], reverse=(better == "higher"))
        win, second = rows[order[0]], rows[order[1]]
        clear = win["worst"] < second["best"] if better == "lower" else win["worst"] > second["best"]
        res.update(winner=order[0], margin="clear" if clear else "overlapping (run more or call it close)")
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Delusional goals with proven floors: check a report, or compare variants")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="exit 1 unless the goal report meets the rule")
    p.add_argument("report", type=Path)
    p.add_argument("--repo", type=Path, help="git checkout to scan for edited tests/graders/benchmarks")
    p.add_argument("--base", default="origin/main")
    p = sub.add_parser("compare", help="rank variants from fresh-session runs")
    p.add_argument("runs", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        rep = json.loads(a.report.read_text())
        touched = touched_protected(a.repo, a.base) if a.repo else None
        probs = check(rep, touched)
        out = {"pass": not probs, "problems": probs}
        b, af = (rep.get("before") or {}).get("value"), (rep.get("after") or {}).get("value")
        if _num(b) and _num(af) and b and af:
            out["factor"] = round(b / af if rep.get("better") == "lower" else af / b, 2)
        print(json.dumps(out))
        return 1 if probs else 0
    res = compare(json.loads(a.runs.read_text()))
    print(json.dumps(res))
    return 1 if res["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
