#!/usr/bin/env python3
"""What the pictures' traits hint at, and what to try in the next update (roblox_art_stats.py)."""
import math
import statistics

import roblox_art_math as math_

# proposed(claude, 2026-12-22): a trait is a hint with a tenth more or less, and more than chance would give
MIN_GAP = 0.1
SAME_DAYS = 0.8  # proposed(claude, 2026-12-22): share of days in common to set raw rates side by side
ASKED = ("kind", "big_number", "words")  # what "try" may name
KINDS = {"game scene": "a game scene", "movie poster": "a movie poster", "free idea": "a free idea",
         "original game's style": "a picture in the original game's style"}


def label(traits: dict, picture: str) -> str:
    """The plain name in listing.art.json, else the file's."""
    return traits[picture].get("label") or picture.rsplit("/", 1)[-1]


def describe(row: dict) -> str:
    who = ", ".join(row["who"]) or "nobody"
    return (f"{row['kind']}; {who}; {'a big number' if row['big_number'] else 'no big number'}; "
            f"{'words' if row['words'] else 'no words'}; mostly {row['colour']}; figures: {row['figures']}")


def groups(traits: dict, pictures: list) -> list:
    """[(label, trait, value, pictures that have it)] for every trait value."""
    have = {}
    for picture in pictures:
        row = traits[picture]
        found = [(f"the kind '{row['kind']}'", "kind", row["kind"]),
                 (f"main colour {row['colour']}", "colour", row["colour"])]
        found += [(f"{who} on it", "who", who) for who in row["who"]]
        found += [("a big number", "big_number", True)] if row["big_number"] else []
        found += [("words", "words", True)] if row["words"] else []
        found += [("three or more figures", "figures", True)] if row["figures"] >= 3 else []
        for key in found:
            have.setdefault(key, set()).add(picture)
    return [(*key, holders) for key, holders in have.items()]


def chance(sides: list, same_days: bool) -> float:
    """How many standard errors apart the two piles of pictures are."""
    views, hits = ([sum(r[k] for r in side) for side in sides] for k in ("shown", "hits"))
    if same_days:
        pooled = sum(hits) / sum(views)
        spread = math.sqrt(max(pooled * (1 - pooled), 0) * (1 / views[0] + 1 / views[1]))
        return (hits[0] / views[0] - hits[1] / views[1]) / spread if spread else 0.0
    if not all(hits):
        return 0.0
    # against what the yardsticks did on each picture's own days
    ratios = [h / sum(r["hits"] / (1 + r["against"]) for r in side if r["hits"]) for h, side in zip(hits, sides)]
    yard = min(r["yard_hits"] for side in sides for r in side)
    return math.log(ratios[0] / ratios[1]) / math.sqrt(1 / hits[0] + 1 / hits[1] + 1 / yard)


def hints(results: list, traits: dict) -> list:
    """Traits that go with a higher or lower rate: two pictures with enough views on each side. Pictures from
    different weeks are set against the yardsticks, never raw."""
    seen = {r["picture"]: r for r in results if r["shown"] >= math_.MIN_VIEWS}
    if not seen:
        return []
    every = [r["days"] for r in seen.values()]
    same_days = len(set.intersection(*every)) >= SAME_DAYS * len(set.union(*every))
    if not same_days and any(r["against"] is None for r in seen.values()):
        return []
    tested, splits = [], set()
    for name, key, value, holders in groups(traits, list(seen)):
        split = frozenset((frozenset(holders), frozenset(seen) - holders))
        sides = [[r for p, r in seen.items() if (p in holders) is wanted] for wanted in (True, False)]
        if split in splits or min(map(len, sides)) < 2:
            continue  # or the same two piles of pictures under another name
        splits.add(split)
        means = [statistics.mean(r["rate" if same_days else "against"] for r in side) for side in sides]
        gap = (means[0] - means[1]) / (max(means) if same_days and max(means) else 1)
        tested.append({"label": name, "trait": key, "value": value, "with": means[0], "without": means[1],
                       "gap": gap, "z": chance(sides, same_days), "n": [len(s) for s in sides],
                       "raw": same_days})
    # many traits are looked at, so each must beat a higher bar
    needed = statistics.NormalDist().inv_cdf(1 - 0.025 / max(len(tested), 1))
    found = [h for h in tested if abs(h["gap"]) >= MIN_GAP and abs(h["z"]) >= needed and h["z"] * h["gap"] > 0]
    return sorted(found, key=lambda h: abs(h["gap"]), reverse=True)[:4]


def line(found: dict) -> str:
    if found["raw"]:
        rates = f"{found['with']:.1%}, without: {found['without']:.1%}"
    else:
        rates = f"{found['with']:+.0%} against the yardsticks, without: {found['without']:+.0%}"
    weeks = "" if found["raw"] else "different weeks, so no raw rates; "
    return (f"pictures with {found['label']}: {rates} ({found['n'][0]} against {found['n'][1]} pictures; "
            f"{weeks}a hint, not proof)")


def try_line(found: list, traits: dict) -> str:
    """One new mix, made only of what a hint named."""
    wanted = {}
    for hint in found:
        better = hint["gap"] > 0
        if hint["trait"] in ASKED and (hint["trait"] != "kind" or better):
            wanted.setdefault(hint["trait"], hint["value"] if hint["trait"] == "kind" else better)
    if not wanted:
        return "Try: nothing to suggest until the traits give a hint."
    what = KINDS.get(wanted.get("kind"), wanted.get("kind") or "a picture")
    with_ = [f"{'with' if wanted[k] else 'without'} {words}"
             for k, words in (("big_number", "a big number"), ("words", "words")) if k in wanted]
    what += " " + " and ".join(with_) if with_ else ""
    have = [p for p, row in traits.items() if all(row[k] == v for k, v in wanted.items())]
    said = f"{label(traits, have[0])} already has that" if have else "none of these pictures has that mix"
    return f"Try: {what}; {said} (a guess from the hints, not a measurement)."


def advice(results: dict, found: list, traits: dict) -> list:
    """For the next update: what to make more of, and one thing to try. results: {"home": [...], "ads": [...]}."""
    where = {"home": "Home, by plays", "ads": "ads, by clicks"}
    lines = [f"Make more like {label(traits, rows[0]['picture'])} ({where[place]}): "
             f"{describe(traits[rows[0]['picture']])}."
             for place, rows in results.items() if rows and rows[0]["verdict"] == math_.BETTER]
    return (lines or ["Make more like: not known yet, no picture is clearly ahead."]) + [try_line(found, traits)]
