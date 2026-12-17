"""Factory gates deep module (O3, ADR-0003 Phase 2): scripts/factory_gates.py.

Covers the eight behaviours in deepen-core-spec.md Section 5 through the
public factory_gates interface only, with tmp_path homes/roots (never the
real factory home) and stdlib python commands (never Studio/X11/flatpak).
"""
import copy
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import factory_gates as fg


def make_repo(tmp_path, gate_code="print('{\"ok\": true}')"):
    repo = tmp_path / "game"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "a.luau").write_text("return 1\n", encoding="utf-8")
    entry = {"dir": str(repo), "checks": ["true"], "out": "build/game.rbxlx"}
    manifest = {"gates": [
        {"id": "sample", "scope": "game", "blocking": True,
         "command": ["python3", "-c", gate_code, "--json"]},
    ]}
    fake_root = tmp_path / "root"
    (fake_root / "scripts").mkdir(parents=True)
    return repo, entry, manifest, fake_root


def run_full(tmp_path, manifest, repo, entry, fake_root, key="test"):
    home = tmp_path / f"home-{key}"
    report = fg.run_gate_set(manifest, scope="game", key=key, repo_dir=repo,
                             full_checks=["true"], game=entry, root=fake_root, home=home)
    return report, home


# 1. parse_json_output -------------------------------------------------------

def test_parse_json_output_pure_prefixed_empty_non_dict_and_corrupt():
    assert fg.parse_json_output('{"ok": true, "n": 1}') == {"ok": True, "n": 1}
    assert fg.parse_json_output('INFO starting\n{"ok": false}\nfinished') == {"ok": False}
    assert fg.parse_json_output("") is None
    assert fg.parse_json_output("   \n") is None
    assert fg.parse_json_output("[]") is None
    assert fg.parse_json_output('{"ok": tru}') is None
    assert fg.parse_json_output("not json at all") is None


# 2. summarize_gate_output ---------------------------------------------------

def test_summarize_gate_output_bounds_samples_counts_and_tail():
    long_error = "e" * 300
    data = {
        "ok": False, "score": 12, "error_count": 9, "loudness_only": True,
        "errors": [long_error, "second", "third", "fourth", "fifth", "sixth"],
        "warnings": ["w1"],
        "problems": ["p1", "p2"],
        "pending": ["a", "b", "c"],
        "codebase": {"files_scanned": 10, "test_files_scanned": 2, "code_lines": 100,
                     "slop": {"count": 3}, "deep": {"count": 1}, "note": "ignored"},
        "layers": [{"id": "gameplay", "earned": 7, "max": 10}, {"id": "art", "earned": 3, "max": 5}],
        "missing_test_classes": [f"T{i}" for i in range(15)],
        "verification": {"has_tests": True, "has_feature_map": False},
    }
    summary, tail = fg.summarize_gate_output(data, "x" * 1000 + "ENDTAIL", "oops")
    assert summary["error_samples"][0] == "e" * 240
    assert len(summary["error_samples"]) == 5
    assert summary["error_samples"][1:] == ["second", "third", "fourth", "fifth"]
    assert summary["warning_samples"] == ["w1"]
    assert summary["problem_samples"] == ["p1", "p2"]
    assert summary["pending_count"] == 3
    assert summary["codebase"] == {"files_scanned": 10, "test_files_scanned": 2, "code_lines": 100,
                                   "slop": 3, "deep": 1}
    assert summary["layers"] == {"gameplay": "7/10", "art": "3/5"}
    assert summary["missing_test_classes"] == [f"T{i}" for i in range(12)]
    assert summary["has_tests"] is True and summary["has_feature_map"] is False
    assert summary["loudness_only"] is True
    assert tail is not None and len(tail) == 900 and tail.endswith("ENDTAIL")

    summary2, tail2 = fg.summarize_gate_output(None, "", "only-error")
    assert summary2 is None and tail2 == "only-error"


# 3. source_id ---------------------------------------------------------------

def test_source_id_hashes_inputs_rojo_lock_and_gate_scripts_ignores_caches(tmp_path):
    repo, entry, manifest, fake_root = make_repo(tmp_path)
    (repo / "lib").mkdir()
    (repo / "lib" / "b.luau").write_text("return 2\n", encoding="utf-8")
    (repo / "default.project.json").write_text(json.dumps(
        {"tree": {"$path": "lib"}}), encoding="utf-8")
    (repo / "my.lock.json").write_text('{"v": 1}\n', encoding="utf-8")
    entry = {**entry, "asset_lock": "my.lock.json"}
    gate_script = fake_root / "scripts" / "check.py"
    gate_script.write_text("print('v1')\n", encoding="utf-8")
    manifest = {"gates": [{"id": "sample", "scope": "game", "blocking": True,
                           "command": ["python3", "scripts/check.py", "--json"]}]}

    before = fg.source_id(repo, entry, manifest, root=fake_root)

    (repo / "src" / "a.luau").write_text("return 9\n", encoding="utf-8")
    after_src = fg.source_id(repo, entry, manifest, root=fake_root)
    assert after_src != before

    (repo / "lib" / "b.luau").write_text("return 3\n", encoding="utf-8")
    after_rojo = fg.source_id(repo, entry, manifest, root=fake_root)
    assert after_rojo != after_src

    (repo / "my.lock.json").write_text('{"v": 2}\n', encoding="utf-8")
    after_lock = fg.source_id(repo, entry, manifest, root=fake_root)
    assert after_lock != after_rojo

    gate_script.write_text("print('v2')\n", encoding="utf-8")
    after_gate = fg.source_id(repo, entry, manifest, root=fake_root)
    assert after_gate != after_lock

    (repo / "src" / "junk.pyc").write_bytes(b"cache")
    (repo / "src" / "junk.log").write_text("log\n", encoding="utf-8")
    (repo / "src" / "__pycache__").mkdir()
    (repo / "src" / "__pycache__" / "a.cpython.pyc").write_bytes(b"cache")
    assert fg.source_id(repo, entry, manifest, root=fake_root) == after_gate


def test_source_id_rejects_symlinks(tmp_path):
    repo, entry, manifest, _root = make_repo(tmp_path)
    (repo / "src" / "link.luau").symlink_to(repo / "src" / "a.luau")
    with pytest.raises(ValueError):
        fg.source_id(repo, entry, manifest, root=tmp_path / "root")


# 4. gate_plan / expand_command ----------------------------------------------

def test_gate_plan_expands_skips_when_and_release_parity_args(tmp_path):
    repo = tmp_path / "game"
    repo.mkdir()
    fake_root = tmp_path / "root"
    manifest = {"gates": [
        {"id": "sample", "scope": "game", "blocking": True,
         "command": ["python3", "{root}/scripts/x.py", "{game_dir}/build", "{game}", "--json"]},
        {"id": "gated", "scope": "game", "blocking": True,
         "command": ["python3", "-c", "print(1)"], "when": ["needed.txt"]},
        {"id": "release_parity", "scope": "game", "blocking": True,
         "command": ["python3", "scripts/release_parity.py", "{asset_lock}", "--json"]},
        {"id": "pack_only", "scope": "pack", "blocking": True, "command": ["python3", "-V"]},
    ]}
    game = {"dir": str(repo), "asset_map": "map.json", "placeId": 5, "universeId": 6}
    plan = fg.gate_plan(manifest, "game", "mygame", repo, game, root=fake_root)
    by_id = {gate["id"]: args for gate, args in plan}
    assert "pack_only" not in by_id
    assert by_id["sample"] == ["python3", f"{fake_root}/scripts/x.py", f"{repo}/build", "mygame", "--json"]
    assert by_id["gated"] is None
    parity = by_id["release_parity"]
    assert parity[2] == str(repo / "assets.lock.json")
    assert parity[parity.index("--mapping") + 1] == str(repo / "map.json")
    assert "--strict" in parity
    assert parity[parity.index("--placeId") + 1] == "5"
    assert parity[parity.index("--universeId") + 1] == "6"

    (repo / "needed.txt").write_text("here\n", encoding="utf-8")
    plan2 = fg.gate_plan(manifest, "game", "mygame", repo, game, root=fake_root)
    assert dict((g["id"], a) for g, a in plan2)["gated"] is not None


# 5. execute_gate --------------------------------------------------------------

def test_execute_gate_json_failures_samples_missing_classes_and_skip(tmp_path):
    gate = {"id": "sample", "title": "Sample", "blocking": True}

    entry = fg.execute_gate((gate, ["python3", "-c", "print('hello')", "--json"]), cwd=tmp_path)
    assert entry["status"] == "fail"
    assert "expected a JSON report with ok=true" in (entry["tail"] or "")

    entry = fg.execute_gate((gate, ["python3", "-c", 'print(\'{"ok": false, "errors": ["boom", "bam"]}\')', "--json"]),
                            cwd=tmp_path)
    assert entry["status"] == "fail"
    assert entry["tail"] == "boom\nbam"

    entry = fg.execute_gate((gate, ["python3", "-c", 'print(\'{"ok": false, "missing_test_classes": ["Foo", "Bar"]}\')', "--json"]),
                            cwd=tmp_path)
    assert entry["status"] == "fail"
    assert entry["tail"] == "Missing: Foo, Bar"

    entry = fg.execute_gate((gate, ["python3", "-c", 'print(\'{"ok": true}\')', "--json"]), cwd=tmp_path)
    assert entry["status"] == "pass"

    entry = fg.execute_gate((gate, None), cwd=tmp_path)
    assert entry["status"] == "skip" and entry["exit_code"] is None
    assert entry["note"] == "no matching input"


# 6. run_gate_set / agrees_with_full / read_latest_gate ----------------------

def test_run_gate_set_writes_evidence_and_quick_agreement_rules(tmp_path):
    repo, entry, manifest, fake_root = make_repo(tmp_path)
    report, home = run_full(tmp_path, manifest, repo, entry, fake_root)
    assert report["ok"] is True
    latest = fg.read_latest_gate("test", home=home)
    assert latest is not None and latest["full"] is True
    assert latest["checksum"] == fg.checksum(latest)
    evidence = Path(latest["evidence"])
    assert evidence.is_file()
    assert evidence.parent == home / "gates" / "test"
    assert (home / "gates" / "test" / "latest.json").is_file()

    # Quick run over the same inputs agrees: the full latest.json is kept.
    quick = fg.run_gate_set(manifest, scope="game", key="test", repo_dir=repo,
                            game=entry, root=fake_root, home=home)
    assert quick["ok"] is True
    assert fg.read_latest_gate("test", home=home)["full"] is True

    # Quick run over changed inputs replaces latest.json.
    (repo / "src" / "a.luau").write_text("return 2\n", encoding="utf-8")
    fg.run_gate_set(manifest, scope="game", key="test", repo_dir=repo,
                    game=entry, root=fake_root, home=home)
    assert fg.read_latest_gate("test", home=home)["full"] is False


def test_run_gate_set_disagreeing_quick_replaces_full_latest(tmp_path):
    flag = tmp_path / "tool-broke"
    code = ("import pathlib; print('{\"ok\": false}' if pathlib.Path(" + repr(str(flag)) +
            ").exists() else '{\"ok\": true}')")
    repo, entry, manifest, fake_root = make_repo(tmp_path, gate_code=code)
    _report, home = run_full(tmp_path, manifest, repo, entry, fake_root)
    assert fg.read_latest_gate("test", home=home)["full"] is True
    flag.write_text("", encoding="utf-8")
    fg.run_gate_set(manifest, scope="game", key="test", repo_dir=repo,
                    game=entry, root=fake_root, home=home)
    latest = fg.read_latest_gate("test", home=home)
    assert latest["full"] is False and latest["ok"] is False


def test_run_gate_set_mid_run_input_change_fails_closed(tmp_path):
    repo, entry, manifest, fake_root = make_repo(tmp_path)
    mutator = tmp_path / "mutator.py"
    mutator.write_text(
        "import pathlib, sys\n"
        f"pathlib.Path({str(repo / 'src' / 'a.luau')!r}).write_text('changed\\n')\n"
        "print('{\"ok\": true}')\n", encoding="utf-8")
    manifest = {"gates": [{"id": "sample", "scope": "game", "blocking": True,
                           "command": ["python3", str(mutator), "--json"]}]}
    report = fg.run_gate_set(manifest, scope="game", key="test", repo_dir=repo,
                             game=entry, root=fake_root, home=tmp_path / "home", write=False)
    inputs = [e for e in report["gates"] if e["id"] == "inputs"]
    assert inputs and inputs[0]["blocking"] is True and inputs[0]["status"] == "fail"
    assert report["ok"] is False


def test_agrees_with_full_rules():
    full = {"full": True, "source_sha256": "abc", "gates": [{"id": "g1", "status": "pass"}]}
    full["checksum"] = fg.checksum(full)
    quick = {"full": False, "source_sha256": "abc", "gates": [{"id": "g1", "status": "pass"}]}
    assert fg.agrees_with_full(full, quick) is True
    assert fg.agrees_with_full(full, {**quick, "source_sha256": "other"}) is False
    assert fg.agrees_with_full(full, {**quick, "gates": [{"id": "g1", "status": "fail"}]}) is False
    assert fg.agrees_with_full({**full, "gates": [{"id": "g1", "status": "pass"}]}, quick) is True
    tampered = copy.deepcopy(full)
    tampered["gates"][0]["status"] = "fail"
    assert fg.agrees_with_full(tampered, quick) is False
    assert fg.agrees_with_full(None, quick) is False
    assert fg.agrees_with_full(full, {**quick, "full": True}) is False


# 7. gate_status / gate_text ---------------------------------------------------

def test_gate_status_fresh_tamper_schema_count_and_edited_source(tmp_path):
    repo, entry, manifest, fake_root = make_repo(tmp_path)
    report, _home = run_full(tmp_path, manifest, repo, entry, fake_root)
    fresh = fg.gate_status(manifest, "test", entry, report, root=fake_root)
    assert fresh["ok"] is True and fresh["stale"] is False and fresh["full"] is True
    assert fresh["failed"] == [] and fresh["quality_only"] is False
    assert fg.gate_text(fresh).startswith("PASS full")

    tampered = copy.deepcopy(report)
    tampered["ok"] = False
    status = fg.gate_status(manifest, "test", entry, tampered, root=fake_root)
    assert status["stale"] is True and status["ok"] is False
    assert fg.gate_text(status).startswith("stale")

    for field, value in (("schema", 99), ("game", "other"), ("kind", "pack")):
        wrong = copy.deepcopy(report)
        wrong[field] = value
        wrong["checksum"] = fg.checksum(wrong)
        status = fg.gate_status(manifest, "test", entry, wrong, root=fake_root)
        assert status["stale"] is True and status["ok"] is False, field

    short = copy.deepcopy(report)
    short["gates"] = short["gates"][:-1]
    short["checksum"] = fg.checksum(short)
    assert fg.gate_status(manifest, "test", entry, short, root=fake_root)["stale"] is True

    (repo / "src" / "a.luau").write_text("return 2\n", encoding="utf-8")
    status = fg.gate_status(manifest, "test", entry, report, root=fake_root)
    assert status["stale"] is True and status["ok"] is False
    assert fg.gate_status(manifest, "test", entry, None, root=fake_root) is None


def _audio_report(tmp_path, loudness_only, errors_json, extra=""):
    repo, entry, manifest, fake_root = make_repo(tmp_path)
    entry = {**entry, "build": "true"}
    code = ("print('{\"ok\": false, \"loudness_only\": " + ("true" if loudness_only else "false") +
            ", \"errors\": " + errors_json + extra + "}')")
    manifest["gates"].append({"id": "audio_suite", "scope": "game", "blocking": True,
                              "command": ["python3", "-c", code, "--json"]})
    report, _home = run_full(tmp_path, manifest, repo, entry, fake_root, key="audio")
    return fg.gate_status(manifest, "audio", entry, report, root=fake_root)


def test_gate_status_audio_quality_only_loudness_wording(tmp_path):
    status = _audio_report(tmp_path / "loud", True, '["a.wav too loud"]',
                           extra=', "total_files": 41, "passing_files": 6')
    assert status["quality_only"] is True and status["ok"] is False and status["stale"] is False
    assert any(d.startswith("35 of 41 sounds are too loud, too quiet or clip, e.g. a.wav too loud")
               for d in status["details"]), status["details"]

    status2 = _audio_report(tmp_path / "wiring", False, '["WIRING: no mute"]')
    assert status2["quality_only"] is False
    assert any("WIRING: no mute" in d for d in status2["details"])


def test_gate_text_none_is_never_run():
    assert fg.gate_text(None) == "never run"


# 8. run_command timeout kills the tree ---------------------------------------

def test_run_command_timeout_kills_child_tree_without_orphans(tmp_path):
    pid_file = tmp_path / "child.pid"
    script = tmp_path / "sleeper.py"
    script.write_text(
        "import subprocess, time, pathlib\n"
        "child = subprocess.Popen(['sleep', '30'])\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(str(child.pid))\n"
        "time.sleep(30)\n", encoding="utf-8")
    result = fg.run_command([sys.executable, str(script)], cwd=tmp_path, timeout=2)
    assert result["timeout"] is True and result["exit_code"] is None
    child_pid = int(pid_file.read_text(encoding="utf-8").strip())
    try:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            raise AssertionError(f"grandchild sleep pid {child_pid} survived the timeout kill")
    finally:
        try:
            os.kill(child_pid, 9)
        except (ProcessLookupError, PermissionError):
            pass


def test_factory_gates_does_not_import_factory():
    source = (ROOT / "scripts" / "factory_gates.py").read_text(encoding="utf-8")
    assert "import factory" not in source
    assert "from factory" not in source