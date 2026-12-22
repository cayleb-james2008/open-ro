#!/usr/bin/env python3
"""Home tests five pictures at once, so ten take rounds: two yardsticks stay in, three change.

A round is ready to turn when each of its three has had 1,000 views, or seven days from its own first view. A
picture never shown keeps the round open, and a set on Home that is not in the plan is never turned."""
import datetime as dt

import roblox_art_hints as hints
import roblox_art_math as math_

# proposed(claude, 2026-12-22): 7 days is also how long Roblox staff advise leaving a thumbnail test alone
DAYS_IN = 7
SIZE = 5


def chunks(traits: dict) -> list:
    size = SIZE - len(traits["yardsticks"])
    order = traits["home_order"]
    return [order[i:i + size] for i in range(0, len(order), size)]


def files(traits: dict, number: int, scores: list) -> list:
    """The five of round `number` (from 1). A short last round is filled with the best picture already seen."""
    every = chunks(traits)
    mine = list(every[number - 1])
    earlier = [p for chunk in every[:number - 1] for p in chunk]
    best = [r["picture"] for r in scores if r["picture"] in earlier and r["shown"]] + earlier
    for picture in best:
        if len(mine) >= len(every[0]):
            break
        if picture not in mine:
            mine.append(picture)
    return traits["yardsticks"] + mine


def which(traits: dict, rows: list, ids: dict) -> tuple[int, str | None, list | None]:
    """(round number, date the tool turned it, the set Home runs if it is not in the plan) from the last turn
    or what Home was seen to run."""
    every, unknown, newest = chunks(traits), None, True
    for row in reversed(rows):
        if row["kind"] == "round":
            return row["n"], row["at"][:10], unknown
        if row["kind"] != "active":
            continue
        running = {ids.get(i, i) for i in row["ids"]}
        for number in range(len(every), 0, -1):
            if set(traits["yardsticks"] + every[number - 1]) <= running:
                return number, None, unknown
        if newest:
            unknown, newest = sorted(running), False
    return 1, None, unknown


def status(traits: dict, rows: list, ids: dict, home: dict, scores: list, today: dt.date) -> dict:
    """`home` is the daily counts with every saved day, the newest included."""
    every = chunks(traits)
    number, turned, unknown = which(traits, rows, ids)
    new = every[number - 1]
    seen = {p: sorted(d for d in home.get(p, {}) if not turned or d >= turned) for p in new}
    views = {p: math_.total(home.get(p, {}), set(seen[p]))[0] for p in new}
    age = {p: (today - dt.date.fromisoformat(d[0])).days if d else 0 for p, d in seen.items()}
    since = min((d[0] for d in seen.values() if d), default=None)
    ready = unknown is None and all(views[p] >= math_.MIN_VIEWS or seen[p] and age[p] >= DAYS_IN for p in new)
    return {"number": number, "of": len(every), "files": files(traits, number, scores), "since": since,
            "days": max(age.values()), "views": views, "ready": ready, "unknown": unknown,
            "next": files(traits, number + 1, scores) if number < len(every) else None}


def lines(state: dict, traits: dict) -> list:
    def short(pictures):
        return ", ".join(hints.label(traits["pictures"], p) if p in traits["pictures"] else
                         "a picture this tool did not upload" for p in pictures)

    head = f"Home round {state['number']} of {state['of']}"
    out = []
    past = "If Roblox refused one of them, this moves on: roblox_art_stats.py turn <listing.json> --yes --anyway"
    if state["unknown"] is not None:
        out.append(f"Home is running a set that is not in the plan: {short(state['unknown']) or 'nothing'}. "
                   f"Nothing is turned until the five of this round are back. {past}")
    if not state["since"]:
        out.append(f"{head}: not started. In it: {short(state['files'])}.")
        return out
    counted = "; ".join(f"{short([p])} never shown (check that Roblox approved it)" if not v else
                        f"{short([p])} {v} of {math_.MIN_VIEWS} views" if v < math_.MIN_VIEWS else
                        f"{short([p])} {v} views" for p, v in state["views"].items())
    out.append(f"{head}, day {state['days']}: {counted}.")
    if state["unknown"] is not None:
        return out
    if not state["ready"]:
        out.append(f"{head} is not ready to turn: each of these needs {math_.MIN_VIEWS} views or {DAYS_IN} days.")
        out += [past] if not all(state["views"].values()) else []
    elif state["next"]:
        out.append(f"{head} is ready to turn. Next five: {short(state['next'])}. Turning it changes the live page: "
                   "roblox_art_stats.py turn <listing.json> --yes")
    else:
        out.append(f"{head} is the last and has had its time: every picture has had its round.")
    return out
