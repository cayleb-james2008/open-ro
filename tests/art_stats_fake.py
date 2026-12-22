"""A stand-in Roblox for the art stats tests: analytics, ads management and thumbnail personalization on
127.0.0.1. The real keyed HTTP calls run; nothing leaves the machine. Shapes from Roblox's OpenAPI, read 22 Dec 2026."""
import datetime as dt
import hashlib
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import roblox_art_stats as stats  # noqa: E402

UTC = dt.timezone.utc
DAY = dt.timedelta(days=1)
TODAY = dt.date(2027, 1, 20)
NAMES = [f"thumb_{i:02}.png" for i in range(1, 11)]
YARD = NAMES[:2]
BASE = "/thumbnail-personalization-api/v1/universes/5"


def asset(name: str) -> str:
    return str(700 + NAMES.index(name) + 1)


class Fake:
    def __init__(self):
        self.home = {}  # asset -> {date: (shown, played)}
        self.ads = {}  # ad id -> {date: (shown, clicked, spend)}
        self.campaigns = {}  # campaign id -> [(ad id, creative asset)]
        self.creative_names = {}  # asset -> name Roblox holds
        self.refuse = set()  # "home", "adsmetrics", "adsmanagement", "personalization" or one metric's name
        self.keys, self.writes, self.config, self.uploads = [], [], None, 0

    def put(self, name, day, shown, played):
        self.home.setdefault(asset(name), {})[day] = (shown, played)

    def metrics(self, asked):
        metric, wanted = asked["metric"], asked.get("breakdown", [])
        start, end = (dt.date.fromisoformat(asked[k][:10]) for k in ("startTime", "endTime"))
        ads = metric.startswith("SponsoredAds")
        column = {"ThumbnailImpressions": 0, "ThumbnailQualifiedPlays": 1, "SponsoredAdsImpressions": 0,
                  "SponsoredAdsClicks": 1, "SponsoredAdsSpendUsd": 2}.get(metric)
        series = []
        for who, days in (self.ads if ads else self.home).items():
            points = []
            for day, row in sorted(days.items()):
                if not start <= day < end or column is not None and row[column] is None:
                    continue
                point = {"time": f"{day}T00:00:00Z"}
                if column is not None:
                    point["value"] = row[column]
                elif metric == "ThumbnailWinningSegments":
                    point.update(value=0, stringValues=["HighCTR"])
                else:
                    point["value"] = 7.5 if "Session" in metric else ((row[1] or 0) / row[0] if row[0] else 0)
                points.append(point)
            if not points:
                continue
            labels = [{"dimension": "AdId" if ads else "ThumbnailAsset", "value": who}]
            labels += [{"dimension": extra, "value": "Phone" if extra == "Platform" else "13-17"}
                       for extra in wanted[1:]]
            series.append({"breakdowns": labels, "dataPoints": points})
        return {"done": True, "response": {"values": series}}

    def handle(self, method, path, query, body):
        """(status, reply)."""
        denied = 403, {"errors": [{"code": 0, "message": "Scope not authorized."}]}
        if method != "GET" and "analytics-query" not in path:
            self.writes.append((method, path, body))
        if path.endswith("/dimension-values"):
            if "icons" in self.refuse:
                return denied
            return 200, {"done": True, "response": {"values": []}}
        if path.endswith("/metrics"):
            asked = json.loads(body)
            group = "adsmetrics" if asked["metric"].startswith("Sponsored") else "home"
            if {group, asked["metric"]} & self.refuse:
                return denied
            return 200, self.metrics(asked)
        if path.startswith("/ads-management/v1/"):
            if "adsmanagement" in self.refuse:
                return denied
            tail = path.removeprefix("/ads-management/v1/")
            if tail == "campaigns":
                assert query["targetUniverseIds"] == ["5"]
                return 200, {"campaigns": [{"id": c, "name": f"campaign {c}"} for c in self.campaigns]}
            if tail.startswith("creatives/"):
                return 200, {"assetName": self.creative_names.get(tail.rsplit("/", 1)[1], "")}
            return 200, {"ads": [{"id": ad, "creativeAssetId": made} for ad, made in self.campaigns[tail.split("/")[1]]]}
        if path.startswith(BASE):
            if "personalization" in self.refuse:
                return denied
            if path == BASE + "/thumbnails/uploads":
                self.uploads += 1
                return 200, {"fileToOperationIdDict": {"f.png": f"op{self.uploads}"}}
            if path == BASE + "/thumbnails/uploads/status":
                op = query["operationIds"][0]
                return 200, {"uploadThumbnailStatusDict": {op: {
                    "homepageThumbnailId": "new-" + op, "assetId": 900 + int(op[2:]), "moderationStatus": "Approved"}}}
            if path == BASE + "/personalization":
                return 200, {"personalizedConfigs": [self.config] if self.config else []}
            sent = json.loads(body)
            self.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": i} for i in sent["homepageThumbnailIds"]]}
            return 200, "cfg"
        raise AssertionError(f"unexpected {method} {path}")


class StandIn(unittest.TestCase):
    """A listing with ten pictures and an icon, the stand-in Roblox and a state folder of its own."""

    def setUp(self):
        fake = self.fake = Fake()

        class Handler(BaseHTTPRequestHandler):
            def serve(self):
                url = urllib.parse.urlparse(self.path)
                fake.keys.append(self.headers["x-api-key"])
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, reply = fake.handle(self.command, url.path.removeprefix("/apis"),
                                            urllib.parse.parse_qs(url.query), body)
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = serve

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name) / "the-game"
        self.dir.mkdir()
        (self.dir.parent / "key").write_text("test-key\n")
        env = mock.patch.dict("os.environ", {"ROBLOX_CLOUD_BASE": f"http://127.0.0.1:{server.server_port}",
                                             "ROBLOX_CLOUD_KEY_FILE": str(self.dir.parent / "key"),
                                             "ROBLOX_CLOUD_POLL": "0",
                                             "OPENRO_ART_STATS": str(self.dir.parent / "state")})
        env.start()
        self.addCleanup(env.stop)
        self.listing = self.dir / "listing.json"
        self.write_game()

    def write_game(self):
        log = []
        for i, name in enumerate([*NAMES, "icon.png"]):
            size = (512, 512) if name == "icon.png" else (1920, 1080)
            data = (b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + size[0].to_bytes(4, "big") + size[1].to_bytes(4, "big")
                    + name.encode())
            (self.dir / name).write_bytes(data)
            if name in NAMES:
                log.append({"kind": "thumbnail", "sha": hashlib.sha256(data).hexdigest(), "file": name,
                            "id": f"h{i + 1}", "asset": asset(name)})
        self.listing.write_text(json.dumps({"universeId": 5, "homeThumbnails": NAMES[:5]}))
        (self.dir / "listing.arttest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in log))
        pictures = {name: {"surface": "thumbnail", "kind": "movie poster" if i in (2, 3) else "game scene",
                           "who": ["sniper"], "big_number": i % 2 == 0, "words": i > 5, "colour": "blue",
                           "figures": 2} for i, name in enumerate(NAMES)}
        pictures["icon.png"] = {"surface": "icon", "kind": "free idea", "who": [], "big_number": False,
                                "words": False, "colour": "blue", "figures": 1}
        self.traits = {"yardsticks": YARD, "home_order": NAMES[2:], "pictures": pictures}
        (self.dir / "listing.art.json").write_text(json.dumps(self.traits))

    def run_tool(self, *args, day=TODAY, code=0):
        out = io.StringIO()
        now = dt.datetime.combine(day, dt.time(6), UTC)
        with redirect_stdout(out), redirect_stderr(out):
            try:
                got = stats.main([args[0], str(self.listing), *args[1:]], now=now)
            except SystemExit as stop:
                print(stop.code)
                got = 1
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def state(self, name="numbers.jsonl"):
        return self.dir.parent / "state" / "5" / name

    def text(self, day=TODAY):
        self.run_tool("report", day=day)
        return self.state("report.txt").read_text()

    def row(self, text, name, place="HOME"):
        """The report's line for one picture in the Home or the ads section."""
        section = text.split(f"== {place}", 1)[1].split("\n== ", 1)[0]
        return next(line for line in section.splitlines() if name in line)

    def fill(self, names, first, last, shown, rate):
        day = first
        while day <= last:
            for name in names:
                value = rate[name] if isinstance(rate, dict) else rate
                self.fake.put(name, day, shown, round(shown * value))
            day += DAY
