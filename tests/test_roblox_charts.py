"""Chart snapshot, breakouts and competitor count against a local stand-in; no network, no sign-in."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "roblox_charts.py"
NOW = datetime.now(timezone.utc)


def iso(days_ago):
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


GAMES = {1: ("Steal an Anime", 900, 3), 2: ("Anime Card Clash", 400, 400), 3: ("New Forge", 5000, 10),
         4: ("Old Giant", 90000, 900), 5: ("Steal a Meme Anime", 50, 500)}


class Roblox(BaseHTTPRequestHandler):
    throttled = []

    def reply(self, code, body, **headers):
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        url = urlparse(self.path)
        query = {key: value[0] for key, value in parse_qs(url.query).items()}
        if url.path == "/apis/explore-api/v1/get-sorts":
            if "sortsPageToken" not in query:
                return self.reply(200, {"sorts": [{"sortId": "filters", "contentType": "Filters"},
                                                  {"sortId": "up-and-coming", "contentType": "Games"}],
                                        "nextSortsPageToken": "p2"})
            return self.reply(200, {"sorts": [{"sortId": "top-earning", "contentType": "Games"}]})
        if url.path == "/apis/explore-api/v1/get-sort-content":
            ids = {"up-and-coming": [3, 1], "top-earning": [4, 3]}.get(query["sortId"], [])
            return self.reply(200, {"games": [{"universeId": i, "name": GAMES[i][0], "playerCount": GAMES[i][1],
                                               "totalUpVotes": 90, "totalDownVotes": 10} for i in ids]})
        if url.path == "/games/v1/games":
            if not self.throttled:
                self.throttled.append(1)
                return self.reply(429, {}, **{"Retry-After": "0"})
            ids = [int(i) for i in query["universeIds"].split(",")]
            return self.reply(200, {"data": [{"id": i, "name": GAMES[i][0], "playing": GAMES[i][1], "visits": 1000 * i,
                                              "created": iso(GAMES[i][2]), "updated": iso(0), "genre_l1": "Sim",
                                              "maxPlayers": 8, "rootPlaceId": i * 10} for i in ids]})
        if url.path == "/apis/search-api/omni-search":
            def group(i):
                return {"contentGroupType": "Game", "contents": [{"universeId": i, "name": GAMES[i][0],
                        "playerCount": GAMES[i][1], "isSponsored": False, "rootPlaceId": i * 10}]}
            if not query.get("pageToken"):
                return self.reply(200, {"searchResults": [group(1), group(2),
                                                          {"contentGroupType": "User", "contents": [{}]}],
                                        "nextPageToken": "s2"})
            return self.reply(200, {"searchResults": [group(5), group(1)], "nextPageToken": ""})
        self.reply(404, {})

    def log_message(self, *args):
        pass


class ChartsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.dir = Path(tempfile.mkdtemp())
        cls.env = dict(os.environ, ROBLOX_CLOUD_BASE=f"http://127.0.0.1:{cls.server.server_port}",
                       ROBLOX_CHARTS_PAUSE="0")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def run_tool(self, *args):
        out = subprocess.run([sys.executable, str(TOOL), *args], env=self.env, capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return out.stdout

    def test_snapshot_reads_every_sort_page_and_ranks_new_games(self):
        file = self.dir / "snap.json"
        text = self.run_tool("snapshot", "--out", str(file), "--days", "30")
        data = json.loads(file.read_text())
        self.assertEqual([g["universeId"] for g in data["sorts"]["up-and-coming"]], [3, 1])
        self.assertIn("top-earning", data["sorts"])  # from the second page of sorts
        self.assertNotIn("filters", data["sorts"])
        # game 4 is 900 days old; 3 (10 days, 5000 playing) outranks 1 (3 days, 900)
        self.assertEqual([g["universeId"] for g in data["breakouts"]], [3, 1])
        self.assertEqual(data["breakouts"][0]["sorts"], ["up-and-coming", "top-earning"])
        self.assertLess(text.index("New Forge"), text.index("Steal an Anime"))

    def test_competitors_counts_named_matches_once(self):
        data = json.loads(self.run_tool("competitors", "steal anime", "--json"))
        self.assertEqual(data["results"], 3)  # 1, 2, 5 once each; the user group is not a game
        self.assertEqual(data["matches"], 2)  # "Steal an Anime" and "Steal a Meme Anime"
        self.assertEqual(data["matchPlayers"], 950)
        self.assertEqual([g["universeId"] for g in data["top"]], [1, 5])
        self.assertEqual(data["newMatches"], 1)  # only game 1 is under 30 days old
        self.assertFalse(data["capped"])


if __name__ == "__main__":
    unittest.main()
