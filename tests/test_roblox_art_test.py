"""Art testing against a fake Roblox on 127.0.0.1: the real keyed HTTP calls run, nothing leaves the machine."""
import datetime as dt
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
import roblox_art_test as art  # noqa: E402

UTC = dt.timezone.utc
MONDAY = dt.date(2027, 1, 4)


def png(path: Path, width: int, height: int, tail: bytes = b""):
    path.write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + width.to_bytes(4, "big") + height.to_bytes(4, "big")
                     + path.name.encode() + tail)


class Fake:
    """Shapes from Roblox's Open Cloud reference, read 16 Dec 2026."""

    def __init__(self):
        self.visibility, self.icon, self.writes, self.uploads = "PUBLIC", "1", [], 0
        self.homes, self.config = 0, None
        self.users, self.qualified, self.thumbs = {}, {}, []  # date -> number; [(asset, shown, played)]
        self.sources = [{"value": "HomeRec", "displayValue": "Home Recommendations"},
                        {"value": "Charts", "displayValue": "Charts"}]
        self.queries = []

    def handle(self, method, path, query, body):
        if method != "GET" and "analytics-query" not in path:
            self.writes.append((method, path, body))
        if path == "/cloud/v2/universes/5":
            return {"visibility": self.visibility, "group": "groups/77", "rootPlace": "universes/5/places/50"}
        if path == "/assets/v1/assets" and method == "POST":
            self.uploads += 1
            return {"path": f"operations/{self.uploads}"}
        if path.startswith("/assets/v1/operations/"):
            return {"done": True, "response": {"assetId": str(900 + int(path.rsplit("/", 1)[1]))}}
        if path == "/assets/v1/assets/50":
            if method == "PATCH":
                self.icon = body.split(b'"icon": "assets/')[1].split(b'"')[0].decode()
            return {"icon": f"assets/{self.icon}"}
        base = "/thumbnail-personalization-api/v1/universes/5"
        if path == base + "/thumbnails/uploads":
            self.homes += 1
            return {"fileToOperationIdDict": {"f.png": f"op{self.homes}"}}
        if path == base + "/thumbnails/uploads/status":
            op = query["operationIds"][0]
            return {"uploadStatus": 2, "uploadThumbnailStatusDict": {
                op: {"homepageThumbnailId": "h" + op[2:], "assetId": 700 + int(op[2:]), "moderationStatus": "Approved"}}}
        if path == base + "/personalization":
            return {"personalizedConfigs": [self.config] if self.config else []}
        if path in (base + "/personalization/create", base + "/personalization/update"):
            sent = json.loads(body)
            self.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": i} for i in sent["homepageThumbnailIds"]]}
            return "cfg"
        if path.endswith("/dimension-values"):
            return {"done": True, "response": {"values": [{"dimension": "AcquisitionSource", "values": self.sources}]}}
        if path.endswith("/metrics"):
            asked = json.loads(body)
            self.queries.append(asked)
            metric = asked["metric"]
            if metric.startswith("Thumbnail"):
                column = 1 if metric == "ThumbnailImpressions" else 2
                series = [{"breakdowns": [{"dimension": "ThumbnailAsset", "value": row[0]}],
                           "dataPoints": [{"value": row[column]}]} for row in self.thumbs]
            else:
                table = self.users if metric == "UniqueUsersWithImpressions" else self.qualified
                series = [{"breakdowns": [], "dataPoints": [{"time": f"{d}T00:00:00Z", "value": v}
                                                            for d, v in table.items()]}]
            return {"done": True, "response": {"values": series}}
        raise AssertionError(f"unexpected {method} {path}")


class ArtTest(unittest.TestCase):
    def setUp(self):
        fake = self.fake = Fake()

        class Handler(BaseHTTPRequestHandler):
            def serve(self):
                url = urllib.parse.urlparse(self.path)
                assert self.headers["x-api-key"] == "test-key"
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                reply = json.dumps(fake.handle(self.command, url.path.removeprefix("/apis"),
                                               urllib.parse.parse_qs(url.query), body)).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            do_GET = do_POST = do_PATCH = serve

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "key").write_text("test-key\n")
        env = mock.patch.dict("os.environ", {"ROBLOX_CLOUD_BASE": f"http://127.0.0.1:{server.server_port}",
                                             "ROBLOX_CLOUD_KEY_FILE": str(self.dir / "key"),
                                             "ROBLOX_CLOUD_POLL": "0"})
        env.start()
        self.addCleanup(env.stop)
        self.file = self.dir / "listing.json"
        self.listing(2)

    def listing(self, icons, homes=2):
        for i in range(icons):
            png(self.dir / f"icon{i}.png", 512, 512)
        for i in range(homes):
            png(self.dir / f"thumb{i}.png", 1920, 1080)
        self.file.write_text(json.dumps({"universeId": 5, "iconTest": [f"icon{i}.png" for i in range(icons)],
                                         "homeThumbnails": [f"thumb{i}.png" for i in range(homes)]}))

    def run_tool(self, *args, day=MONDAY, hour=0, code=0):
        out = io.StringIO()
        now = dt.datetime.combine(day, dt.time(hour, 5), UTC)
        with redirect_stdout(out), redirect_stderr(out):
            try:
                got = art.main([args[0], str(self.file), *args[1:]], now=now)
            except SystemExit as stop:
                print(stop.code)
                got = 1
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def turns(self, days, start=MONDAY, skip=()):
        for offset in range(days):
            if offset not in skip:
                self.run_tool("rotate", "--yes", day=start + offset * art.DAY)

    def test_every_icon_gets_every_weekday_once(self):
        for count in range(2, 8):
            seen = [(day.weekday(), index) for day, index in art.preview(MONDAY, count)]
            self.assertEqual(sorted(seen), [(w, i) for w in range(7) for i in range(count)], count)

    def test_a_private_game_or_a_missing_yes_changes_nothing(self):
        self.run_tool("rotate", code=2)
        self.run_tool("thumbnails", code=2)
        self.fake.visibility = "PRIVATE"
        self.assertIn("not public", self.run_tool("rotate", "--yes"))
        self.assertEqual(self.fake.writes, [])
        self.assertFalse(art.log_file(self.file).exists())
        self.run_tool("plan")
        self.assertEqual(self.fake.writes, [])

    def test_rotation_switches_daily_uploads_once_and_ignores_a_rerun(self):
        self.turns(4)
        files = [json.loads(line)["file"] for line in art.log_file(self.file).read_text().splitlines()]
        self.assertEqual(files, ["icon0.png", "icon1.png", "icon0.png", "icon1.png"])
        self.assertEqual(self.fake.uploads, 2)
        patches = len([w for w in self.fake.writes if w[0] == "PATCH"])
        self.run_tool("rotate", "--yes", day=MONDAY + 3 * art.DAY)
        self.assertEqual(len([w for w in self.fake.writes if w[0] == "PATCH"]), patches)

    def test_only_whole_days_count(self):
        self.turns(3)  # Mon icon0, Tue icon1, Wed icon0
        thursday = MONDAY + 3 * art.DAY
        self.run_tool("rotate", "--yes", day=thursday, hour=15)  # late: Wed's icon stays
        self.assertEqual(self.fake.icon, "901")
        self.fake.icon = "555"  # someone changes it by hand
        self.run_tool("rotate", "--yes", day=thursday + art.DAY)
        events = art.icon_events(art.read_log(self.file))
        got = [art.confirmed(events, MONDAY + i * art.DAY) for i in range(5)]
        # Thursday was changed by hand, Friday has no later turn yet
        self.assertEqual(got, ["901", "902", "901", None, None])
        friday = MONDAY + 4 * art.DAY
        ours, self.fake.icon = self.fake.icon, "555"  # changed during a day, seen, and put back
        self.run_tool("rotate", "--yes", day=friday, hour=15)
        self.fake.icon = ours
        self.run_tool("rotate", "--yes", day=friday + art.DAY)
        self.assertIsNone(art.confirmed(art.icon_events(art.read_log(self.file)), friday))

    def test_a_machine_never_on_at_midnight_still_rotates(self):
        for offset in range(5):
            self.run_tool("rotate", "--yes", day=MONDAY + offset * art.DAY, hour=15)
        files = [json.loads(line)["file"] for line in art.log_file(self.file).read_text().splitlines()]
        self.assertGreater(len(set(files)), 1)

    def clean_run(self, rates, users=500):
        self.turns(17)
        events = art.icon_events(art.read_log(self.file))
        for offset in range(17):
            day = MONDAY + offset * art.DAY
            asset = art.worn(events, day)
            self.fake.users[day.isoformat()] = users
            self.fake.qualified[day.isoformat()] = int(users * rates[int(asset) - 901]) + offset % 3
        return MONDAY + 17 * art.DAY

    def test_results_name_the_winner_from_balanced_days(self):
        today = self.clean_run([0.05, 0.12])
        text = self.run_tool("results", day=today)
        self.assertIn("winner: icon1.png", text)
        self.assertRegex(text, r"icon0\.png +7 +3500")
        self.assertRegex(text, r"icon1\.png +7 +3500")
        asked = next(q for q in self.fake.queries if q["metric"] == "UniqueUsersWithImpressions")
        self.assertEqual(asked["filter"][0]["values"], ["Charts"])

    def test_no_winner_without_evidence(self):
        today = self.clean_run([0.10, 0.10])
        self.assertIn("less than chance", self.run_tool("results", day=today))
        self.fake.users = {d: 10 for d in self.fake.users}
        self.assertIn("under 1000", self.run_tool("results", day=today))
        self.fake.sources = self.fake.sources[:1]
        self.assertIn("Home Recommendations", self.run_tool("results", day=today))
        self.assertIn("no winner", self.run_tool("results", day=MONDAY + 6 * art.DAY))

    def test_one_big_day_does_not_win(self):
        rows = [{"file": "a", "days": [1] * 7, "users": 5000, "qualified": 900, "rates": [0.05] * 6 + [0.9]},
                {"file": "b", "days": [1] * 7, "users": 5000, "qualified": 500, "rates": [0.1] * 7}]
        self.assertIn("few big days", art.verdict(rows)[1])

    def test_thumbnails_go_to_personalization_and_keep_their_statistics(self):
        self.run_tool("thumbnails", "--yes")
        self.assertEqual([t["homepageThumbnailId"] for t in self.fake.config["thumbnails"]], ["h1", "h2"])
        self.assertIn("already", self.run_tool("thumbnails", "--yes"))
        self.listing(2, homes=3)
        self.run_tool("thumbnails", "--yes")
        self.assertEqual(self.fake.homes, 3)
        self.assertTrue(self.fake.writes[-1][1].endswith("/personalization/update"))
        self.fake.thumbs = [("701", 1000, 50), ("702", 1000, 90)]
        text = self.run_tool("results", day=MONDAY)
        self.assertLess(text.index("thumb1.png"), text.index("thumb0.png"))
        self.assertIn("9.00%", text)

    def test_bad_candidates_are_named_before_anything_is_sent(self):
        png(self.dir / "icon1.png", 512, 300)
        png(self.dir / "thumb0.png", 1920, 1080, b"x" * art.THUMB_BYTES)
        self.assertIn("square", self.run_tool("rotate", "--yes", code=1))
        self.assertIn("under 3 MB", self.run_tool("thumbnails", "--yes", code=1))
        self.assertEqual(self.fake.writes, [])


if __name__ == "__main__":
    unittest.main()
