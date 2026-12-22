#!/usr/bin/env python3
"""How sure each picture's number is (roblox_art_stats.py)."""
import math
import statistics

MIN_VIEWS = 1000  # as roblox_art_test and playbook/workflows/05-ads.md
MIN_SHARED = 3  # proposed(claude, 2026-12-22): fewer days together and one odd day could decide it
BEHIND = "clearly behind"
BETTER = "clearly better"


def total(days: dict, which=None) -> tuple[int, int]:
    cells = [cell for day, cell in days.items() if which is None or day in which]
    return int(sum(c["shown"] for c in cells)), int(sum(c["hits"] for c in cells))


def wilson(hits: int, shown: int) -> tuple[float, float]:
    """The 95% interval of a rate."""
    z, p = 1.96, min(hits / shown, 1.0)  # a play can be counted on a later day than its view
    middle = p + z * z / (2 * shown)
    half = z * math.sqrt(p * (1 - p) / shown + z * z / (4 * shown * shown))
    return max(0.0, (middle - half) / (1 + z * z / shown)), min(1.0, (middle + half) / (1 + z * z / shown))


def yard_total(data: dict, yardsticks: list, days: set) -> tuple[int, int]:
    pairs = [total(data.get(y, {}), days) for y in yardsticks]
    return sum(p[0] for p in pairs), sum(p[1] for p in pairs)


def compare(a: str, b: str, data: dict, yardsticks: list) -> float | None:
    """How many standard errors `a` leads `b` by, or None when nothing ties the two together.

    On days both were shown they are compared directly. Pictures from different rounds are compared through the
    yardsticks, which were shown in both, so a better week does not pass for a better picture."""
    shared = set(data[a]) & set(data[b])
    (na, xa), (nb, xb) = total(data[a], shared), total(data[b], shared)
    if len(shared) >= MIN_SHARED and na >= MIN_VIEWS and nb >= MIN_VIEWS:
        pooled = (xa + xb) / (na + nb)
        spread = math.sqrt(max(pooled * (1 - pooled), 0) * (1 / na + 1 / nb))
        if not spread:
            return 0.0
        z = (xa / na - xb / nb) / spread
        daily = statistics.median(data[a][d]["hits"] / data[a][d]["shown"] - data[b][d]["hits"] / data[b][d]["shown"]
                                  for d in shared)
        return z if daily * z > 0 else 0.0  # a lead made by one big day is no lead
    ratios, variance = [], 0.0
    for picture in (a, b):
        n, x = total(data[picture])
        yn, yx = yard_total(data, yardsticks, set(data[picture]))
        if not (x and yx and yn >= MIN_VIEWS):
            return None
        ratios.append(math.log((x / n) / (yx / yn)))
        variance += max(1 - x / n, 0) / x + max(1 - yx / yn, 0) / yx
    return (ratios[0] - ratios[1]) / math.sqrt(variance) if variance else None


def judge(data: dict, pictures: list, yardsticks: list, in_rounds: bool = True) -> list:
    """One result per picture, best first; under MIN_VIEWS views a picture is not ranked."""
    rows = []
    for picture in pictures:
        days = data.get(picture, {})
        shown, hits = total(days)
        row = {"picture": picture, "shown": shown, "hits": hits, "rate": hits / shown if shown else None,
               "interval": wilson(hits, shown) if shown else None, "against": None,
               "yardstick": picture in yardsticks, "days": set(days), "yard_hits": 0,
               "spend": sum(c["spend"] for c in days.values()),
               "minutes": (sum(c["minutes"] for c in days.values()) / n
                           if (n := sum(c["minute_plays"] for c in days.values())) else None)}
        yn, yx = yard_total(data, yardsticks, set(days))
        if shown >= MIN_VIEWS and yn >= MIN_VIEWS and yx:
            row["against"], row["yard_hits"] = (hits / shown) / (yx / yn) - 1, yx
        rows.append(row)
    ranked = [r for r in rows if r["shown"] >= MIN_VIEWS]
    by = "against" if ranked and all(r["against"] is not None for r in ranked) else "rate"
    ranked.sort(key=lambda r: r[by], reverse=True)
    rest = sorted((r for r in rows if r["shown"] < MIN_VIEWS), key=lambda r: r["shown"], reverse=True)
    for row in rest:
        row["verdict"] = "too few views to say" if row["shown"] else "not shown yet"
        row["action"] = "not known yet"
    if ranked:
        lead, others = ranked[0], ranked[1:]
        # the leader was picked for being highest, so the bar allows for every pair that could have been compared
        pairs = max(len(ranked) * len(others) // 2, 1)
        needed = statistics.NormalDist().inv_cdf(1 - 0.025 / pairs)
        clear, tied = bool(others), True
        for row in others:
            z = compare(lead["picture"], row["picture"], data, yardsticks)
            clear = clear and z is not None and z >= needed
            tied = tied and z is not None and z > -needed
            if z is None:
                row["verdict"], row["action"] = "not comparable yet", "not known yet"
            elif z >= needed:
                row["verdict"] = BEHIND
                row["action"] = "swap out after the last round" if row["yardstick"] and in_rounds else "swap out"
            else:
                row["verdict"], row["action"] = "behind, could be luck", "not known yet"
        if not others:
            lead["verdict"], lead["action"] = "nothing to compare with yet", "not known yet"
        elif clear:
            lead["verdict"], lead["action"] = BETTER, "keep"
        else:
            lead["verdict"] = "ahead, but could be luck" if tied else "not comparable yet"
            lead["action"] = "not known yet"
    return ranked + rest
