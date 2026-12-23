"""The part of the pretend Roblox that counts players. It keeps the limits of Roblox's pages on analytics, benchmarks
and error reports. See test_roblox_standin.py."""

from __future__ import annotations

import datetime as dt

from test_roblox_standin_game import No

DAY = dt.timedelta(days=1)


def day(moment: str) -> dt.date:
    if not moment.endswith("T00:00:00Z"):
        raise AssertionError(f"{moment} is not the start of a day")
    return dt.date.fromisoformat(moment[:10])


class Numbers:
    def open_numbers(self) -> None:
        self.metrics, self.usual, self.slow, self.messages, self.votes = {}, {}, set(), {}, {}
        self.genre, self.votes_are_open = "adventure", False  # Roblox's page says the votes need a signed-in person

    def metric(self, one, game):
        body = one["body"]
        values = self.metrics.get(body["metric"])
        if values is None:
            raise No(400, {"done": True, "error": {"code": 1001, "message": "Unknown metric."}})
        first, end, today = day(body["startTime"]), day(body["endTime"]), dt.datetime.now(dt.timezone.utc).date()
        if first >= end:
            raise No(400, {"done": True, "error": {"code": 1002, "message": "The end is not after the start."}})
        if body["metric"] == "ErrorCount":
            if first < today - 28 * DAY:
                raise No(400, {"done": True, "error": {"code": 2001, "message": "Older than Roblox keeps it."}})
            if body.get("breakdown") != ["MessageHash"]:
                raise No(400, {"done": True, "error": {"code": 1003, "message": "Cannot be split like that."}})
        if body.get("limit") and body["granularity"] != "None":
            raise No(400, {"done": True, "error": {"code": 1004, "message": "A limit needs the whole stretch."}})
        if body["metric"] in self.slow:
            self.jobs["slow"] = [2, {"response": {"values": values(body)}}, None]
            return 202, {"path": f"v1/universes/{game}/operations/metrics/slow", "done": False}
        return 200, {"done": True, "response": {"values": values(body)}}

    def slow_metric(self, one, game, name):
        return self.progress(one, name)

    def benchmark(self, one, game):
        """Both days count here, unlike above."""
        body = one["body"]
        first, last, usual = day(body["startTime"]), day(body["endTime"]), self.usual.get(body["metric"])
        if last < first or not set(body.get("percentiles", [50])) <= {10, 50, 90}:
            raise No(400, {"code": "INVALID_ARGUMENT", "message": "Bad percentile or bad days."})
        if not usual:
            return 200, {"result": {}, "availableTypes": []}
        about = {"benchmarkType": "BENCHMARK_TYPE_GENRE", "genre": self.genre}
        rows = [{"breakdownValue": [{"dimension": "Percentile", "value": str(one)}],
                 "dataPoints": [{"time": f"{first + n * DAY}T00:00:00Z", "value": usual * one / 50, "metadata": about}
                                for n in range((last - first).days + 1)]} for one in body.get("percentiles", [50, 90])]
        return 200, {"result": {"values": rows}, "availableTypes": ["BENCHMARK_TYPE_GENRE"]}

    def details(self, one, game):
        return 200, {"values": [{"id": mark, "message": self.messages[mark]} for mark in one["query"]["messageHashIds"]]}

    def liked(self, one):
        if not self.votes_are_open:
            raise No(401, {"errors": [{"code": 0, "message": "User is not authenticated."}]})
        return 200, {"data": [{"id": number, **self.votes} for number in map(int, one["query"]["universeIds"])
                              if self.votes]}