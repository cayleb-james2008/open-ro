"""CLI contracts: exercise real subprocesses, writes and stale results on disposable game roots."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import factory as f


def cli(*args, **env):
    return subprocess.run([sys.executable, str(Path(f.__file__)), *map(str, args)],
                          env={**os.environ, **env}, capture_output=True, text=True, timeout=90)


def test_default_portfolio_and_release_map():
    r = cli("status", "--json")
    rows = json.loads(r.stdout)
    assert {x["game"] for x in rows} == {"snipe-for-packs", "anime-pixel-x", "untitled-anime-card-game"}
    assert len(json.loads(cli("status", "--all", "--json").stdout)) > len(rows)
    a = f.load_games()["anime-pixel-x"]
    assert a["asset_map"] in a["build"] and a["asset_map"] in a["sources"]
    assert a["asset_lock"] in a["sources"]
    assert json.loads(cli("status", "steal-to-smelt", "--json").stdout)["game"] == "steal-and-smith"


def test_scaffold_is_real_and_respects_occupied_target(tmp_path):
    game = tmp_path / "orchard"
    args = ("scaffold", game, "--name", 'Apple "Cloud"', "--no-git", "--json")
    r = cli(*args, FACTORY_HOME=str(tmp_path))
    assert r.returncode == 0, r.stderr + r.stdout[-1500:]
    assert json.loads((game / "default.project.json").read_text())["name"] == 'Apple "Cloud"'
    assert (game / "tools/verify.sh").is_file()
    assert json.loads(r.stdout)["gate"]["ok"]
    assert cli(*args).returncode != 0
    assert cli("scaffold", tmp_path / "dup", "--name", "Anime Pixel X", "--register").returncode != 0
    assert not (tmp_path / "dup").exists()


def test_duplicate_registry_rejected(tmp_path):
    p = tmp_path / "games.json"
    p.write_text('{"a": {"dir":"one"},"a": {"dir":"two"}}')
    r = cli("status", FACTORY_GAMES=str(p))
    assert r.returncode and "duplicate" in r.stderr and "Traceback" not in r.stderr


def test_status_links_to_each_game_to_play_it():
    out = cli("status").stdout
    assert "play: https://www.roblox.com/games/92175045901710" in out
    assert "play: https://www.roblox.com/games/134477062755701" in out  # Snipe For Packs


def test_status_lists_upcoming_roblox_deadlines(tmp_path):
    notes = tmp_path / "tree" / "playbook" / "radar"
    notes.mkdir(parents=True)
    (notes / "deadlines.json").write_text(json.dumps([
        {"date": "2000-01-01", "claim": "Long gone.", "url": "https://devforum.roblox.com/t/a/1"},
        {"date": "2999-01-21", "claim": "ProductId stops being filled in.", "url": "https://devforum.roblox.com/t/b/2"}]))
    r = cli("status", OPENRO_RADAR_TREE=str(tmp_path / "tree"))
    assert "2999-01-21  ProductId stops being filled in." in r.stdout and "Long gone." not in r.stdout


def test_status_shows_the_research_waiting_to_be_built(tmp_path):
    notes = tmp_path / "tree" / "playbook" / "radar"
    notes.mkdir(parents=True)
    (notes / "backlog.md").write_text("# Radar: things to build\n\n- [ ] 2026-12-11 Use UIBlur. ([source](u), official)\n"
                                      "- [x] 2026-12-10 Already built. ([source](u), official)\n")
    out = cli("status", OPENRO_RADAR_TREE=str(tmp_path / "tree")).stdout
    assert "1 open research item" in out and "Use UIBlur." in out and "Already built." not in out


@pytest.fixture
def loop(tmp_path, monkeypatch):
    monkeypatch.setattr(f, "HOME", tmp_path / "cache")
    monkeypatch.setattr(f, "RUN_HOME", tmp_path)
    monkeypatch.setattr(f, "DATA_HOME", tmp_path / "data", raising=False)
    game = tmp_path / "game"
    (game / "src").mkdir(parents=True)
    (game / "src/a.luau").write_text("return 1")
    entry = {"dir": str(game), "state": "playbook/state/steal-and-smith.md",
             "checks": ["python3 -V"], "out": "build/game.rbxlx"}
    m = {"gates": [{"id": "sample", "scope": "game", "blocking": True,
                    "command": ["python3", "-c", """print('{"ok": true}')""", "--json"]}]}
    return m, game, entry


def checked(loop):
    m, repo, entry = loop
    return f.run_gate_set(m, scope="game", key="test", repo_dir=repo,
                          full_checks=entry["checks"], game=entry)


def test_status_invalidates_changed_inputs_without_git(loop):
    m, repo, e = loop
    assert checked(loop)["ok"]
    assert f.assess_game(m, "test", e)["gate"]["ok"]
    (repo / "src/a.luau").write_text("return 2")
    assert not f.assess_game(m, "test", e)["gate"]["ok"]
    assert checked(loop)["ok"]
    e["checks"] = ["false"]
    assert not f.assess_game(m, "test", e)["gate"]["ok"]


@pytest.mark.parametrize("output", ['{"ok": false}', '', 'not json'])
def test_gate_cannot_pass_on_exit_zero_alone(loop, output):
    m, repo, e = loop
    m["gates"][0]["command"][2] = f"print({output!r})"
    result = checked(loop)
    assert not result["ok"] and result["totals"]["fail"] == 1


def test_incomplete_receipt_and_unknown_publish(loop, tmp_path):
    m, repo, e = loop
    assert checked(loop)["ok"]
    log = tmp_path / "game-runs.jsonl"
    log.write_text('{"game":"test","version":null,"commit":"abc"}\n')
    status = f.assess_game(m, "test", e)
    assert status["stage"] != "live-ops" and "unknown" in status["reason"].lower()
    latest = f.HOME / "gates/test/latest.json"
    latest.write_text('{"ok":true, "full":true}')
    assert not f.assess_game(m, "test", e)["gate"]["ok"]
    latest.write_text("[]")
    assert not f.assess_game(m, "test", e).get("gate")


def test_sweep_keeps_going_and_does_not_touch_parked(tmp_path):
    p = tmp_path / "games.json"
    p.write_text(json.dumps({"missing": {"dir": str(tmp_path / "absent")},
                             "paused": {"dir": "not-a-game", "active": False},
                             "second": {"dir": str(tmp_path / "empty")}}))
    (tmp_path / "empty").mkdir()
    r = cli("sweep", "--json", FACTORY_GAMES=str(p), FACTORY_HOME=str(tmp_path / "out"))
    assert r.returncode == 1, r.stderr
    rows = json.loads(r.stdout)
    assert [row["game"] for row in rows] == ["missing", "second"]
    assert not any(row["ok"] for row in rows)
    assert (tmp_path / "out/gates/second/latest.json").exists()
def test_metrics_are_scoped_versioned_and_not_profit_by_default(tmp_path):
    data = {"game": "anime-pixel-x", "version": 18, "source": "Creator Hub", "start": "2026-01-01",
            "end": "2026-01-03", "funnel": [["join", 90], ["roll", 84], ["squad", 51]],
            "earned_robux": 10}
    path = tmp_path / "observed.json"
    def send(d):
        path.write_text(json.dumps(d))
        return cli("measure", "anime-pixel-x", path, "--json", FACTORY_HOME=str(tmp_path))
    r = send(data)
    assert r.returncode == 0, r.stderr
    result = json.loads(r.stdout)
    assert result["net_robux"] is None and "roll" in result["action"] and "squad" in result["action"]
    for bad in ({"game": "different"}, {"version": None}, {"source": "simulation"}, {"clicks": 7},
                {"start": "2030-01-01"}, {"earned_robux": True}, {"funnel": [["a", 1], ["b", 2]]},
                {"impressions": 2, "clicks": 3}, {"funnel": [["join", 10], ["join", 8]]},
                {"spent_robux": -1}, {"cost_usd": 2}, {"earned_robux": float("nan")}, {"note": ""}, {"note": 5}):
        assert send({**data, **bad}).returncode != 0, bad
    newer = {**data, "start": "2026-01-04", "end": "2026-01-06", "spent_robux": 14,
             "funnel": [["join", 90], ["roll", 84], ["squad", 77]], "note": "mixed versions"}
    r = send(newer)
    assert json.loads(r.stdout)["net_robux"] == -4 and json.loads(r.stdout)["note"] == "mixed versions"
    assert json.loads(r.stdout)["comparison"]["delta_pp"] > 30
    assert send(data).returncode == 0
    row = json.loads(cli("status", "anime-pixel-x", "--json", FACTORY_HOME=str(tmp_path)).stdout)
    assert row["metrics"]["end"] == newer["end"] and row["metrics"]["net_robux"] == -4

def test_quiet_sounds_stay_visible_but_do_not_stop_the_loop(loop):
    m, repo, e = loop
    e["build"] = "true"
    m["gates"].append({"id": "audio_suite", "scope": "game", "blocking": True, "command": [
        "python3", "-c", """print('{"ok": false, "errors": ["ui_click too quiet"], "loudness_only": true}')""",
        "--json"]})
    assert not checked(loop)["ok"]
    status = f.assess_game(m, "test", e)
    assert status["stage"] == "build" and "ui_click too quiet" in status["reason"]
    m["gates"][0]["command"][2] = """print('{"ok": false}')"""
    checked(loop)
    assert f.assess_game(m, "test", e)["stage"] == "art"

# --- cold review, 15 Dec 2026: each of these read as success before ---

def proof_folder(tmp_path, fixes1, fixes2=(), tamper=None):
    """Two complete panel receipts for one build, as player_panel writes them."""
    folder = tmp_path / "proof"
    for n, fixes in ((1, fixes1), (2, fixes2)):
        run = folder / f"panel-{n}"
        run.mkdir(parents=True)
        (run / "place.rbxlx").write_text("<roblox/>")
        for name in ("REPORT.md", "results.json", "panel.png"):
            (run / name).write_text(f"{name} {n}")
        sha = f.digest(run / "place.rbxlx")
        files = ("REPORT.md", "results.json", "panel.png", "place.rbxlx")
        (run / "panel.json").write_text(json.dumps({
            "schema": 1, "run_id": f"r{n}", "game": "test", "build_sha256": sha, "complete": True,
            "requested": ["07-casual-mobile"], "completed": ["07-casual-mobile"], "failures": [],
            "fixes": list(fixes), "digests": {name: f.digest(run / name) for name in files}}))
    if tamper:
        (folder / "panel-1" / tamper).write_text("")
    return folder, f.digest(folder / "panel-1" / "place.rbxlx")


def evidence(tmp_path, fixes1, fixes2=(), **kw):
    folder, sha = proof_folder(tmp_path, fixes1, fixes2, **kw)
    return f.player_evidence(folder, "test", sha, {})


def test_panel_findings_from_both_runs_count_and_only_serious_ones_block(tmp_path):
    blocker = {"fix": "buy button dead", "severity": "blocker", "why": "", "players": []}
    polish = {"fix": "brighter sky", "severity": "polish", "why": "", "players": []}
    proof = evidence(tmp_path, [blocker], [polish])
    assert proof["panels"] == 2
    assert [x["fix"] for x in proof["fixes"]] == ["buy button dead", "brighter sky"]
    assert [x["fix"] for x in proof["blocking"]] == ["buy button dead"]
    for no_reason in ("", "  ", None, False, 0, ["why"]):  # none of these is evidence
        (tmp_path / "proof" / "triage.json").write_text(json.dumps({"dismissed": {"buy button dead": no_reason}}))
        assert f.player_evidence(tmp_path / "proof", "test", f.digest(tmp_path / "proof/panel-1/place.rbxlx"),
                                 {})["blocking"], no_reason
    (tmp_path / "proof" / "triage.json").write_text(json.dumps(
        {"dismissed": {"buy button dead": "studio_drive: the tap bought it, the player tapped below"}}))
    assert f.player_evidence(tmp_path / "proof", "test", f.digest(tmp_path / "proof/panel-1/place.rbxlx"),
                             {})["blocking"] == []


@pytest.mark.parametrize("name", ["REPORT.md", "results.json", "panel.png"])
def test_a_panel_whose_files_changed_does_not_count(tmp_path, name):
    proof = evidence(tmp_path, [], tamper=name)
    assert proof["panels"] == 1 and "panel-1" in proof["missing"]


def test_every_file_rojo_can_build_is_part_of_the_inputs(loop):
    m, repo, e = loop
    (repo / "default.project.json").write_text(json.dumps(
        {"name": "g", "tree": {"$className": "DataModel", "Lib": {"$path": "lib"}}}))
    (repo / "lib").mkdir()
    before = f.source_id(repo, e, m)
    for path in ("src/shared/motd.txt", "lib/a.luau"):
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text("new")
        assert f.source_id(repo, e, m) != before, path
        before = f.source_id(repo, e, m)
    (repo / "tools/__pycache__").mkdir(parents=True)
    (repo / "tools/__pycache__/x.cpython-314.pyc").write_bytes(b"cache")
    assert f.source_id(repo, e, m) == before, "a check's own cache must not stale its result"


def test_a_known_destination_is_checked_with_the_default_lock(tmp_path):
    (tmp_path / "assets.lock.json").write_text("{}")
    m = f.load_manifest()
    plan = f.gate_plan(m, "game", "g", tmp_path, {"dir": str(tmp_path), "placeId": 5, "universeId": 6})
    args = next(a for g, a in plan if g["id"] == "release_parity")
    assert args[args.index("--placeId") + 1] == "5" and args[args.index("--universeId") + 1] == "6"


def test_a_new_game_cannot_take_another_games_alias(tmp_path):
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"old": {"dir": str(tmp_path), "aliases": ["steal-to-smelt"]}}))
    r = cli("scaffold", tmp_path / "n", "--name", "Steal to Smelt", "--register", "--no-git", "--no-gate",
            FACTORY_GAMES=str(games))
    assert r.returncode != 0 and not (tmp_path / "n").exists(), r.stdout


def test_an_edited_gate_report_does_not_pass(loop):
    m, repo, e = loop
    m["gates"][0]["command"][2] = """print('{"ok": false}')"""
    checked(loop)
    latest = f.HOME / "gates/test/latest.json"
    report = json.loads(latest.read_text())
    report["gates"][0].update(status="pass", exit_code=0)
    report["ok"] = True
    latest.write_text(json.dumps(report))
    gate = f.assess_game(m, "test", e)["gate"]
    assert not gate["ok"] and gate["stale"]


@pytest.mark.parametrize("log", [b'{"game":"test","version":1,"at":"x"}\n{"game":"test","ver\n',
                                 b'\xff\xfe not text\n'])
def test_a_damaged_publish_log_reads_as_unknown(loop, tmp_path, log):
    m, repo, e = loop
    (tmp_path / "game-runs.jsonl").write_bytes(log)
    status = f.assess_game(m, "test", e)
    assert status["stage"] == "release" and "unknown" in status["reason"].lower(), status["reason"]


def test_one_damaged_metrics_file_does_not_break_status(loop):
    m, repo, e = loop
    folder = f.HOME / "metrics/test"
    folder.mkdir(parents=True)
    (folder / "partial.json").write_text('{"game": "te')
    status = f.assess_game(m, "test", e)
    assert status["metrics"] is None and "partial.json" in status["metrics_error"]


def test_record_reports_the_window_it_was_given(tmp_path):
    import factory_metrics as fm
    base = {"game": "g", "version": 3, "source": "Creator Hub", "funnel": [["join", 9], ["roll", 5]]}
    for start, end in (("2026-01-08", "2026-01-09"), ("2026-01-01", "2026-01-02")):
        path = tmp_path / "obs.json"
        path.write_text(json.dumps({**base, "start": start, "end": end}))
        report = fm.record(tmp_path / "home", "g", path, f.atomic_write)
        assert report["end"] == end


def test_only_loudness_lets_the_loop_continue(loop):
    m, repo, e = loop
    e["build"] = "true"
    audio = {"id": "audio_suite", "scope": "game", "blocking": True, "command": [
        "python3", "-c", """print('{"ok": false, "errors": ["WIRING: no mute"], "loudness_only": false}')""",
        "--json"]}
    m["gates"].append(audio)
    checked(loop)
    assert f.assess_game(m, "test", e)["stage"] == "art"

def test_committing_the_checked_files_keeps_the_result(loop):
    m, repo, e = loop
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "start"], check=True)
    assert checked(loop)["ok"]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "the checked files"], check=True)
    gate = f.assess_game(m, "test", e)["gate"]
    assert gate["ok"] and not gate["stale"]


def test_a_stale_report_is_shown_as_stale(tmp_path, loop, capsys):
    m, repo, e = loop
    assert checked(loop)["ok"]
    (repo / "src/a.luau").write_text("return 2")
    assert f.gate_text(f.assess_game(m, "test", e)["gate"]).startswith("stale")

def test_the_open_audio_problem_says_how_many_files(loop):
    m, repo, e = loop
    e["build"] = "true"
    m["gates"].append({"id": "audio_suite", "scope": "game", "blocking": True, "command": [
        "python3", "-c", """print('{"ok": false, "total_files": 41, "passing_files": 6, "loudness_only": true, """
        """"errors": ["a.wav: true peak 0.00 dBTP", "b.wav: LUFS -30"]}')""", "--json"]})
    checked(loop)
    reason = f.assess_game(m, "test", e)["reason"]
    assert "35 of 41 sounds" in reason and "\n" not in reason, reason

def test_windows_from_different_sources_are_never_compared(tmp_path):
    import factory_metrics as fm
    base = {"game": "g", "version": 3, "funnel": [["join", 9], ["roll", 5]]}
    for source, start, end in (("Creator Hub", "2026-01-01", "2026-01-02"),
                               ("Open Cloud Analytics", "2026-01-03", "2026-01-04")):
        path = tmp_path / "obs.json"
        path.write_text(json.dumps({**base, "source": source, "start": start, "end": end}))
        report = fm.record(tmp_path / "home", "g", path, f.atomic_write)
    assert report["comparison"] is None, "Roblox counts these two differently"


# --- run 2 review, 15 Dec 2026 ---

def real_game(tmp_path):
    """A registered throwaway game with one commit, and a HOME with nothing in it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.txt").write_text("a")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run([*git, *command], check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"g": {"dir": str(repo)}}))
    env = {k: v for k, v in os.environ.items() if k not in ("GAME_RUN_HOME", "FACTORY_HOME")}
    env.update(HOME=str(tmp_path), FACTORY_GAMES=str(games))
    return head, env


def run_factory(env, *args):
    return subprocess.run([sys.executable, str(Path(f.__file__)), *args], env=env,
                          capture_output=True, text=True, timeout=90)


def test_the_release_log_is_durable_and_still_reads_the_old_place(tmp_path):
    head, env = real_game(tmp_path)
    old = tmp_path / "Work/scratch/game-runs.jsonl"
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({"game": "g", "version": 3, "commit": head}) + "\n")
    assert json.loads(run_factory(env, "status", "g", "--json").stdout)["publish"]["version"] == 3
    r = run_factory(env, "record-publish", "g", "--version", "5", "--commit", head[:7])
    assert r.returncode == 0, r.stderr
    log = tmp_path / ".local/share/openro/game-runs.jsonl"
    row = json.loads(log.read_text())
    assert (row["game"], row["version"], row["commit"]) == ("g", 5, head)
    assert json.loads(run_factory(env, "status", "g", "--json").stdout)["publish"]["version"] == 5
    for bad in (("--version", "4", "--commit", head),  # older than what is logged
                ("--version", "0", "--commit", head),
                ("--version", "6", "--commit", "deadbeef")):  # not a commit of this game
        r = run_factory(env, "record-publish", "g", *bad)
        assert r.returncode and "Traceback" not in r.stderr, bad
    assert len(log.read_text().splitlines()) == 1
    log.write_text(log.read_text() + '{"game":"g","ver')  # a write that was cut off
    assert run_factory(env, "record-publish", "g", "--version", "6", "--commit", head).returncode == 0
    assert json.loads(run_factory(env, "status", "g", "--json").stdout)["publish"]["version"] == 6


def test_a_quick_gate_keeps_the_full_result(loop):
    m, repo, e = loop
    assert checked(loop)["ok"]
    quick = f.run_gate_set(m, scope="game", key="test", repo_dir=repo, game=e)
    assert quick["ok"] and Path(quick["evidence"]).is_file()
    assert f.read_latest_gate("test")["full"] is True
    assert f.assess_game(m, "test", e)["gate"]["full"]
    (repo / "src/a.luau").write_text("return 2")  # other inputs: the full result says nothing about them
    f.run_gate_set(m, scope="game", key="test", repo_dir=repo, game=e)
    assert f.read_latest_gate("test")["full"] is False


def test_a_quick_gate_that_disagrees_replaces_the_full_result(loop, tmp_path):
    m, repo, e = loop
    flag = tmp_path / "tool-broke"
    m["gates"][0]["command"][2] = (f"import pathlib; print('{{\"ok\": false}}' if pathlib.Path({str(flag)!r}).exists() "
                                   "else '{\"ok\": true}')")
    assert checked(loop)["ok"]
    flag.write_text("")
    f.run_gate_set(m, scope="game", key="test", repo_dir=repo, game=e)
    assert not f.assess_game(m, "test", e)["gate"]["ok"]


def screen(path, size):
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.radial_gradient("L").resize(size).convert("RGB").save(path)


def test_the_panels_first_frames_become_the_proof_captures(tmp_path):
    folder, sha = proof_folder(tmp_path, [])
    screen(folder / "panel-1/07-casual-mobile/frames/step_000.png", (844, 390))
    screen(folder / "panel-2/07-casual-mobile/frames/step_000.png", (1920, 1080))
    proof = f.player_evidence(folder, "test", sha, {})
    assert "desktop.png" not in proof["missing"] and "mobile.png" not in proof["missing"]
    assert f.digest(folder / "mobile.png") == f.digest(folder / "panel-1/07-casual-mobile/frames/step_000.png")
    (folder / "desktop.png").write_bytes(b"mine")
    f.player_evidence(folder, "test", sha, {})
    assert (folder / "desktop.png").read_bytes() == b"mine", "a capture someone put there is kept"


def test_the_release_stage_says_what_to_run(loop, monkeypatch):
    m, repo, e = loop
    e.update(studio=["true"], placeId=2, universeId=1)
    (repo / "build").mkdir()
    (repo / "build/game.rbxlx").write_text("<roblox/>")
    (f.HOME / "builds").mkdir(parents=True)
    (f.HOME / "builds/test.json").write_text(json.dumps(
        {"game": "test", "source_sha256": "s", "sha256": f.digest(repo / "build/game.rbxlx")}))
    monkeypatch.setattr(f, "player_evidence", lambda *a: {"missing": [], "blocking": []})
    stage, reason = f.next_after_checks("test", e, {"source_sha256": "s"}, None, {})
    assert stage == "release" and "python3 scripts/game_run.py test --publish" in reason


def bot_game(tmp_path, script):
    data = tmp_path / "bot"
    (data / "discord").mkdir(parents=True)
    (data / "discord" / "state.json").write_text(json.dumps({"guild_id": "1", "managed": {"channel:general": "2"}}))
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"with-bot": {"dir": str(tmp_path), "discord": str(data), "report": "short"},
                                 "without": {"dir": str(tmp_path)}}))
    stub = tmp_path / "openro-rs"
    stub.write_text("#!/bin/sh\n" + script)
    stub.chmod(0o755)
    env = {"FACTORY_GAMES": str(games), "FACTORY_HOME": str(tmp_path), "GAME_RUN_HOME": str(tmp_path),
           "OPENRO_DIGEST_BIN": str(stub)}
    return lambda *args: cli(*args, **env), tmp_path / "openro-games" / "reports"


def test_player_reports_are_private_files_that_status_points_at(tmp_path):
    run, reports = bot_game(tmp_path, "printf '# Player reports\\n- member words\\n'\n")
    done = run("digests")
    assert done.returncode == 0 and "member words" in (reports / "short.md").read_text(), done.stderr
    status = run("status").stdout
    assert "discord bot: set up" in status and "discord bot: not set up" in status
    assert str(reports / "short.md") in status
    assert "member words" not in status + done.stdout + done.stderr


def test_a_failed_or_in_repo_digest_writes_nothing(tmp_path):
    run, reports = bot_game(tmp_path, "echo '- member words'; exit 1\n")
    done = run("digests")
    assert done.returncode == 1 and "member words" not in done.stdout + done.stderr
    assert not reports.exists()
    (reports.parent / ".git").mkdir(parents=True)
    (reports.parent / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    assert "inside a git repository" in run("digests").stderr


def test_a_new_game_gets_its_bot_folder_with_reading_on(tmp_path, monkeypatch):
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"other": {"dir": str(tmp_path)}}))
    monkeypatch.setattr(f, "ROOT", tmp_path)
    monkeypatch.setattr(f, "GAMES_PATH", games)
    monkeypatch.setattr(f, "GAMES_HOME", tmp_path / "private")
    f.register_game({}, "orchard", "orchard", tmp_path, "Orchard")
    entry = f.load_games()["orchard"]
    assert (f.discord_dir(entry) / "discord" / "agent_reads_messages").is_file()
    assert not f.bot_is_set_up(entry)


def still_running(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@pytest.mark.parametrize("path", ["gate", "relay", "relay_logged"])
def test_a_timed_out_check_leaves_nothing_running(tmp_path, monkeypatch, path):
    pid_file = tmp_path / "pid"
    command = f"sleep 60 & echo $! > '{pid_file}'; wait"
    if path == "gate":
        assert f.run_command(["sh", "-c", command], tmp_path, 1)["timeout"]
    else:
        if path == "relay_logged":
            monkeypatch.setattr(sys, "stdout", sys.stdout)
            monkeypatch.setattr(sys, "stderr", sys.stderr)
            f.keep_output(tmp_path / "log")
        with pytest.raises(subprocess.TimeoutExpired):
            f.relay(command, 1, whole=True, shell=True, cwd=tmp_path)
    pid = int(pid_file.read_text())
    deadline = time.monotonic() + 5  # a kill takes a moment to land on a busy machine
    while still_running(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    left = still_running(pid)
    if left:
        os.kill(pid, 9)
    assert not left
