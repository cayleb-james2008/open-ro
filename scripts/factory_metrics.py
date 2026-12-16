"""Versioned per-game aggregate observations. No player identifiers or estimated earnings."""
import datetime as dt
import json
import math
import re
from pathlib import Path

from validate_pack import _load_json_strict


COUNTS = {"impressions", "clicks", "earned_robux", "spent_robux"}
SOURCES = {"Creator Hub", "Open Cloud Analytics"}
RATES = {"first_minute_exit_pct", "d1_pct"}
BASE = {"game", "version", "source", "start", "end", "funnel"}


# proposed(claude, 2026-12-15): every refusal below keeps modeled or inconsistent numbers out of decisions.
def validate(data, key):
    if not isinstance(data, dict) or set(data) - BASE - COUNTS - RATES - {"note"} or not BASE <= data.keys():
        raise ValueError("expected game, version, source, start, end, funnel and only supported aggregate fields")
    if "note" in data and not (isinstance(data["note"], str) and 0 < len(data["note"]) <= 300):
        raise ValueError("a note is one short line")
    if data["game"] != key or data["source"] not in SOURCES:
        raise ValueError("use Roblox aggregates for this game (Creator Hub or Open Cloud), not modeled players")
    if type(data["version"]) is not int or data["version"] <= 0:
        raise ValueError("expected a positive published version")
    for field in ("start", "end"):
        if not isinstance(data[field], str) or dt.date.fromisoformat(data[field]).isoformat() != data[field]:
            raise ValueError("expected ISO calendar dates")
    if not data["start"] <= data["end"] <= dt.datetime.now(dt.timezone.utc).date().isoformat():
        raise ValueError("invalid observation window")
    for field in COUNTS.intersection(data):
        if type(data[field]) is not int or not 0 <= data[field] <= 2**53:
            raise ValueError(f"{field} must be a non-negative integer")
    for field in RATES.intersection(data):
        v = data[field]
        if type(v) not in (int, float) or not 0 <= v <= 100 or not math.isfinite(v):
            raise ValueError(f"{field} must be a percentage")
    if ("impressions" in data) != ("clicks" in data) or data.get("clicks", 0) > data.get("impressions", 0):
        raise ValueError("supply impressions and clicks together, with clicks <= impressions")
    funnel = data["funnel"]
    if not isinstance(funnel, list) or not 2 <= len(funnel) <= 100:
        raise ValueError("expected 2-100 ordered funnel steps")
    names, previous = set(), 2**53
    for row in funnel:
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError("each step is [name, players reaching this step]")
        name, count = row
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) or name in names:
            raise ValueError("unique lowercase step names required")
        if type(count) is not int or not 0 <= count <= previous:
            raise ValueError("use non-increasing counts for a single cohort")
        names.add(name)
        previous = count
    return data


def transitions(data):
    steps = data["funnel"]
    return [{"from": a, "to": b, "lost": n - m, "conversion_pct": round(m * 100 / n, 2)}
            for (a, n), (b, m) in zip(steps, steps[1:]) if n]


def summarize(data, previous=None):
    changes = transitions(data)
    net = data["earned_robux"] - data["spent_robux"] if {"earned_robux", "spent_robux"} <= data.keys() else None
    ctr = round(100 * data["clicks"] / data["impressions"], 2) if data.get("impressions") else None
    # Workflow 07's discovery heuristics are hypotheses, never authorization to spend.
    worst = max(changes, key=lambda c: c["lost"], default=None)
    if not worst:
        action = "No joins measured: check instrumentation and acquisition before tuning the game."
    elif data.get("impressions", 0) >= 1000 and ctr < 2.5:
        action = f"Test one thumbnail against {ctr}% CTR; hold the audience constant."
    elif data.get("first_minute_exit_pct", 0) > 35:
        action = "Replay the first minute on phone; test one earlier reward and compare exits."
    elif worst["lost"]:
        action = (f"Replay {worst['from']} -> {worst['to']} on phone: {worst['lost']} lost. "
                  f"Test one fix against {worst['conversion_pct']}% completion over an equal window.")
    elif data.get("d1_pct", 100) < 12:
        action = "Test one next-day goal against the observed D1 rate."
    else:
        action = "Check day-one return and shop completion in the next cohort."
    comparison = None
    if previous:
        baseline = max(transitions(previous), key=lambda c: c["lost"], default=None)
        for c in changes:
            if baseline and (c["from"], c["to"]) == (baseline["from"], baseline["to"]):
                comparison = {"from": c["from"], "to": c["to"], "previous_version": previous["version"],
                              "previous_end": previous["end"],
                              "delta_pp": round(c["conversion_pct"] - baseline["conversion_pct"], 2)}
    return {**data, "transitions": changes, "ctr_pct": ctr, "net_robux": net,
            "action": action, "comparison": comparison}


def observations(home: Path, key: str) -> tuple[list, list]:
    """(valid observations, newest first; names of files that could not be read)."""
    rows, broken = [], []
    for path in (home / "metrics" / key).glob("*.json"):
        try:
            rows.append(validate(_load_json_strict(path), key))
        except (OSError, ValueError):
            broken.append(path.name)
    rows.sort(key=lambda r: (r["end"], r["start"], r["version"]), reverse=True)
    return rows, sorted(broken)


def latest(home: Path, key: str, version=None, current=None):
    rows = observations(home, key)[0]
    current = current or next((r for r in rows if version is None or r["version"] == version), None)
    if current is None:
        return None

    def duration(r):
        return dt.date.fromisoformat(r["end"]) - dt.date.fromisoformat(r["start"])

    previous = next((r for r in rows if r["end"] < current["start"] and duration(r) == duration(current)
                     and r["source"] == current["source"]  # the two count funnels differently
                     and [a for a, _ in r["funnel"]] == [a for a, _ in current["funnel"]]), None)
    return summarize(current, previous)


def record(home: Path, key: str, path: Path, write):
    row = validate(_load_json_strict(path), key)
    folder = home / "metrics" / key
    target = folder / f"{row['version']}-{row['start']}-{row['end']}.json"
    if target.exists() and _load_json_strict(target) != row:
        raise ValueError(f"conflicting observation already recorded at {target}")
    write(target, json.dumps(row, indent=2) + "\n")
    return latest(home, key, current=row)