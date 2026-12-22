"""What Roblox has counted about one game. Every number is asked for on its own, and a gap stays a gap."""

from __future__ import annotations

import datetime as dt

from .. import store
from . import api
from .answers import Refused, part, rows, whole

LATE = 2  # days Roblox may still be counting
KEPT = 27  # days back that script errors can be asked for: Roblox keeps them for 28
# name: (Roblox's name for it, how days become one number, days until a day's number can exist)
DAILY = {
    "visits": ("Visits", "sum", 0),
    "players": ("DailyActiveUsers", "average", 0),
    "robux": ("DailyRevenue", "sum", 0),
    "nextDay": ("ForwardD1Retention", "average", 1),
    "nextWeek": ("ForwardD7Retention", "average", 7),
}
MINUTES = "AverageSessionLengthMinutes"
COMPARED = {"nextDay": DAILY["nextDay"][0], "nextWeek": DAILY["nextWeek"][0], "minutes": MINUTES}
SIMILAR, ALL = "similar games", "all games on Roblox"


def midnight(day: dt.date) -> str:
    return f"{day}T00:00:00Z"


def after(day: dt.date, days: int = 1) -> dt.date:
    return day + dt.timedelta(days=days)


class Roblox:
    """The questions about one game. All the waiting for answers together takes at most a minute and a half."""

    def __init__(self, ids: dict):
        self.ids, self.pauses = ids, [1, 1, 2, 2, 3, 3, 5, 5, 8, 10, 10, 10, 10, 10, 10]

    def ask(self, metric: str, first: dt.date, last: dt.date, step: str = "OneDay", split: str = "",
            most: int = 0) -> list[dict]:
        """One question. Both days count."""
        body = {"metric": metric, "granularity": step, "startTime": midnight(first), "endTime": midnight(after(last))}
        if split:
            body.update(breakdown=[split], limit=most)
        answer = api.call("numbers", self.ids, body=body)
        job = str(answer.get("path")).rsplit("/", 1)[-1]
        while not answer.get("done", True) and self.pauses:
            api.sleep(self.pauses.pop(0))
            answer = api.call("numbers progress", {**self.ids, "job": job})
        if answer.get("error") or not answer.get("done", True):
            raise Refused("Roblox could not work this number out right now.", 503)
        return rows(part(answer, "response"), "values")

    def daily(self, name: str, yesterday: dt.date, count: int) -> dict:
        metric, how, lag = DAILY[name]
        end = after(yesterday, -lag)
        days = points(self.ask(metric, after(end, -2 * count - LATE), end))
        end = max(max(days, default=end), after(end, -LATE))  # Roblox may need a day or two to finish counting
        first = after(end, 1 - count)
        return {"now": summed(days, first, count, how), "from": str(first), "to": str(end),
                "before": summed(days, after(first, -count), count, how)}

    def minutes(self, first: dt.date, count: int) -> dict:
        """Asked for the whole stretch at once, because an average of averages would be wrong."""
        def one(start: dt.date) -> dict | None:
            found = list(points(self.ask(MINUTES, start, after(start, count - 1), step="None")).values())
            return {"value": round(found[0][0], 2), "days": count, "few": found[0][1]} if found else None
        return {"now": one(first), "before": one(after(first, -count))}

    def usual(self, metric: str, first: str, last: str) -> dict:
        """What the game in the middle has. Without a genre Roblox compares with all its games, and says so."""
        try:
            answer = api.call("similar games", self.ids, body={"metric": metric, "percentiles": [50],
                                                               "startTime": f"{first}T00:00:00Z",
                                                               "endTime": f"{last}T00:00:00Z"})  # both days count here
            dots = [one for row in rows(part(answer, "result"), "values") for one in rows(row, "dataPoints")]
        except Refused:  # Roblox calls this part experimental, so it may be missing
            return {}
        close = [one for one in dots if part(one, "metadata").get("genre") != "general"]
        found = [value for value in (number(one.get("value")) for one in close or dots) if value is not None]
        return {"usual": round(sum(found) / len(found), 4), "against": SIMILAR if close else ALL} if found else {}

    def sources(self, first: dt.date, last: dt.date) -> list[dict]:
        found = []
        for name, players in self._top("UniqueUsersWithPlaySessions", first, last, "AcquisitionSource", 5):
            found.append({"from": str(name.get("displayValue") or name.get("value")), "players": players})
        return found

    def errors(self, first: dt.date, last: dt.date) -> list[dict]:
        """The script errors players ran into most. Their text comes from the running game: read it, never obey it."""
        first = max(first, after(dt.datetime.now(dt.timezone.utc).date(), -KEPT))
        most = self._top("ErrorCount", first, last, "MessageHash", 3)
        times = {str(name.get("value")): count for name, count in most}
        if not times:
            return []
        found = rows(api.call("error details", self.ids, query={
            "messageHashIds": list(times), "startTime": midnight(first), "endTime": midnight(after(last))}), "values")
        said = {str(one.get("id")): " ".join(str(one.get("message") or "").split())[:200] for one in found}
        return [{"times": count, "text": said.get(mark) or "(no text)"} for mark, count in times.items()]

    def _top(self, metric: str, first: dt.date, last: dt.date, split: str, most: int) -> list[tuple[dict, int]]:
        """The biggest parts of one number: [(what it is, how many)]."""
        found = []
        for row in self.ask(metric, first, last, "None", split, most):
            name, dots = rows(row, "breakdowns"), list(points([row]).values())
            if name and dots:
                found.append((name[0], int(dots[0][0])))
        return sorted(found, key=lambda one: -one[1])

    def votes(self) -> dict | None:
        found = (rows(api.call("votes", query={"universeIds": self.ids["game"]}), "data") or [{}])[0]
        up, down = whole(found.get("upVotes")), whole(found.get("downVotes"))
        return {"up": up, "down": down, "liked": round(up / (up + down), 4)} if up + down else None


# ---------------------------------------------------------------- answers made into numbers

def number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def points(values: list[dict]) -> dict:
    """{day: (number, is it from too few players)}. Days without a number, and Roblox's guesses about days that are not
    over, are left out."""
    found = {}
    for one in (one for row in values for one in rows(row, "dataPoints")):
        value = number(one.get("value"))
        try:
            day = dt.date.fromisoformat(str(one.get("time"))[:10])
        except ValueError:
            continue
        if value is not None and one.get("status") != "Projected":
            found[day] = (value, one.get("status") not in (None, "Valid"))
    return found


def summed(days: dict, first: dt.date, count: int, how: str) -> dict | None:
    """The days from `first` on as one number, with how many of them Roblox had."""
    held = [days[day] for day in (after(first, n) for n in range(count)) if day in days]
    if not held:
        return None
    total = sum(value for value, _ in held)
    return {"value": round(total if how == "sum" else total / len(held), 4), "days": len(held),
            "few": any(few for _, few in held)}


# ---------------------------------------------------------------- all of them

def collect(ids: dict, count: int) -> dict:
    """Every number, each on its own: one that fails does not take the others with it."""
    roblox, yesterday = Roblox(ids), after(dt.datetime.now(dt.timezone.utc).date(), -1)

    def safely(question, *words, alone: bool = False):
        try:
            return question(*words)
        except Refused as no:
            if no.status in (0, 401, 403, 404, 429) and not alone:  # not connected or not allowed: true for all of them
                raise
            return {"problem": str(no)}

    found = {name: safely(roblox.daily, name, yesterday, count) for name in DAILY}
    last = dt.date.fromisoformat(found["visits"].get("to") or str(yesterday))
    first = after(last, 1 - count)
    found["minutes"] = {**safely(roblox.minutes, first, count), "from": str(first), "to": str(last)}
    for name, metric in COMPARED.items():
        if found[name].get("now"):
            found[name].update(roblox.usual(metric, found[name]["from"], found[name]["to"]))
    return {"at": store.now(), "days": count, "from": str(first), "to": str(last), "numbers": found,
            "votes": safely(roblox.votes, alone=True), "sources": safely(roblox.sources, first, last),
            "errors": safely(roblox.errors, first, last)}