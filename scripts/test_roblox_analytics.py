"""Behaviour of roblox_analytics.py against a local stand-in for Roblox's Analytics Query API.

Only the network edge is faked: the real CLI, key loading, factory registry and metrics store run.
Response shapes follow https://create.roblox.com/docs/cloud/guides/analytics.
"""
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("roblox_analytics.py")
KEY = "fake-key-do-not-print"
NAMES = {"1": "joined", "2": "First roll", "3": "Squad filled"}
COUNTS = {"3": 28, "1": 55, "2": 44}  # deliberately out of order


class Roblox(http.server.BaseHTTPRequestHandler):
    seen: list = []
    refuse = False
    empty = False
    nulls = False
    refuse_keys: set = set()

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Roblox.seen.append(("GET", self.path, None, self.headers.get("x-api-key")))
        self.reply(200, {"done": True, "response": {"values": [
            {"breakdowns": [{"dimension": "FunnelStep", "value": k}], "dataPoints": [{"value": v}]}
            for k, v in ({} if Roblox.empty else COUNTS).items()]}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Roblox.seen.append(("POST", self.path, body, self.headers.get("x-api-key")))
        if Roblox.refuse or self.headers.get("x-api-key") in Roblox.refuse_keys:
            return self.reply(403, {"errors": [{"code": 0, "message": "Scope not authorized."}]})
        if self.path.endswith("/dimension-values"):
            if body["dimensions"] == ["FunnelName"]:
                values = [{"value": "Shop"}, {"value": "Onboarding"}]
            else:
                values = [{"value": k, "displayValue": v} for k, v in NAMES.items()]
            return self.reply(200, {"done": True, "response": {"values": [
                {"dimension": body["dimensions"][0], "values": values}]}})
        if body["metric"] == "FunnelUserTotalCount":
            return self.reply(202, {"done": False, "path": "v1/universes/7/operations/metrics/op1"})
        points = [{"value": 120}, {"value": 30}] if body["metric"] == "DailyRevenue" else [{"value": 0.0353}]
        if Roblox.nulls:
            points = [{"value": None}, {}]
        self.reply(200, {"done": True, "response": {"values": [{"breakdowns": [], "dataPoints": points}]}})

    def log_message(self, *args):
        pass


@pytest.fixture
def pull(tmp_path):
    Roblox.seen, Roblox.refuse, Roblox.empty, Roblox.nulls = [], False, False, False
    Roblox.refuse_keys = set()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"g": {"dir": str(tmp_path), "universeId": 7, "aliases": ["the-game"]}}))
    key = tmp_path / "key"
    key.write_text(KEY + "\n")
    env = {**os.environ, "FACTORY_GAMES": str(games), "FACTORY_HOME": str(tmp_path / "factory"),
           "GAME_RUN_HOME": str(tmp_path), "ROBLOX_CLOUD_KEY_FILE": str(key),
           "ROBLOX_CLOUD_BASE": f"http://127.0.0.1:{server.server_port}", "ROBLOX_CLOUD_POLL": "0"}

    def run(*args, home=None):
        given = dict(env)
        if home:  # find the key itself, as outside tests
            del given["ROBLOX_CLOUD_KEY_FILE"]
            given["HOME"] = str(home)
        done = subprocess.run([sys.executable, str(SCRIPT), *args], env=given, capture_output=True,
                              text=True, timeout=60)
        assert KEY not in done.stdout + done.stderr
        return done

    yield run
    server.shutdown()
    server.server_close()


def stored(tmp_path):
    return sorted((tmp_path / "factory" / "metrics").rglob("*.json"))


def test_records_the_real_funnel_in_order_and_names_the_biggest_drop(pull, tmp_path):
    done = pull("the-game", "--version", "64", "--end", "2026-12-14", "--json")
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report["funnel"] == [["joined", 55], ["first_roll", 44], ["squad_filled", 28]]
    assert report["source"] == "Open Cloud Analytics" and report["version"] == 64
    assert (report["start"], report["end"]) == ("2026-12-08", "2026-12-14")
    assert report["earned_robux"] == 150
    assert "first_roll" in report["action"] and "squad_filled" in report["action"]
    assert report["context"]["ForwardD1Retention"] == [0.0353]
    assert len(stored(tmp_path)) == 1 and "context" not in json.loads(stored(tmp_path)[0].read_text())
    queries = [b for method, path, b, _ in Roblox.seen if method == "POST"]
    assert all(b["startTime"] == "2026-12-08T00:00:00Z" and b["endTime"] == "2026-12-15T00:00:00Z" for b in queries)
    funnel = next(b for b in queries if b.get("metric") == "FunnelUserTotalCount" and b.get("breakdown"))
    assert funnel["filter"] == [{"dimension": "FunnelName", "values": ["Onboarding"], "operation": "In"}]
    assert {key for *_, key in Roblox.seen} == {KEY}


def test_uses_the_logged_publish_version(pull, tmp_path):
    (tmp_path / "game-runs.jsonl").write_text('{"game":"g","version":9}\n')
    done = pull("g", "--end", "2026-12-14", "--json")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["version"] == 9


@pytest.mark.parametrize("case", ["refused", "no-version", "empty"])
def test_records_nothing_when_it_cannot_measure(pull, tmp_path, case):
    Roblox.refuse, Roblox.empty = case == "refused", case == "empty"
    args = ["g", "--end", "2026-12-14"] + ([] if case == "no-version" else ["--version", "64"])
    done = pull(*args)
    assert done.returncode == 1, done.stdout + done.stderr
    expected = {"refused": "universe.analytics:read", "no-version": "--version", "empty": "no funnel"}[case]
    assert expected in done.stderr
    assert not stored(tmp_path)
    assert "Traceback" not in done.stderr

def test_the_window_starts_after_the_version_was_published(pull, tmp_path):
    (tmp_path / "game-runs.jsonl").write_text(
        '{"at":"2026-12-05T09:00:00+0000","game":"g","version":8}\n'
        '{"at":"2026-12-11T10:00:00+0000","game":"g","version":9}\n')
    done = pull("g", "--end", "2026-12-14", "--json")
    report = json.loads(done.stdout)
    assert (report["start"], report["end"]) == ("2026-12-12", "2026-12-14") and report["version"] == 9
    older = json.loads(pull("g", "--end", "2026-12-14", "--version", "8", "--json").stdout)
    assert (older["start"], older["end"]) == ("2026-12-08", "2026-12-10") and "note" not in older


def test_a_version_without_a_full_day_is_not_measured(pull, tmp_path):
    (tmp_path / "game-runs.jsonl").write_text('{"at":"2026-12-14T10:00:00+0000","game":"g","version":9}\n')
    done = pull("g", "--end", "2026-12-14")
    assert done.returncode == 1 and "no full day" in done.stderr and not stored(tmp_path)


def test_an_unlogged_publish_date_is_said_out_loud(pull, tmp_path):
    done = pull("g", "--end", "2026-12-14", "--version", "64", "--json")
    assert "may include other versions" in json.loads(done.stdout)["note"]


def test_null_data_points_are_unknown_not_a_crash(pull, tmp_path):
    Roblox.nulls = True
    done = pull("g", "--end", "2026-12-14", "--version", "64", "--json")
    assert done.returncode == 0, done.stderr
    assert "earned_robux" not in json.loads(done.stdout)

def test_a_later_publish_roblox_never_confirmed_ends_the_window(pull, tmp_path):
    (tmp_path / "game-runs.jsonl").write_text(
        '{"at":"2026-12-08T10:00:00+0000","game":"g","version":9}\n'
        '{"at":"2026-12-11T10:00:00+0000","game":"g","version":null}\n')
    done = pull("g", "--end", "2026-12-14", "--version", "9", "--json")
    report = json.loads(done.stdout)
    assert (report["start"], report["end"]) == ("2026-12-09", "2026-12-10"), done.stderr


@pytest.mark.parametrize("refused", [False, True])
def test_the_read_only_key_is_used_first_and_the_games_key_if_refused(pull, tmp_path, refused):
    config = tmp_path / "home/.config/openro-cloud/secrets"
    config.mkdir(parents=True)
    (config / "analytics_key").write_text("read-only-fake\n")
    (config / "opencloud_api_key").write_text(KEY + "\n")
    Roblox.refuse_keys = {"read-only-fake"} if refused else set()
    done = pull("g", "--end", "2026-12-14", "--version", "64", "--json", home=tmp_path / "home")
    assert done.returncode == 0, done.stderr
    assert "read-only-fake" not in done.stdout + done.stderr
    used = [key for *_, key in Roblox.seen]
    assert used[0] == "read-only-fake" and (KEY in used) == refused