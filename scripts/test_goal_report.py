from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goal_report as gr

BASE = {"goal": "parse 200k log lines 100x faster", "metric": "seconds", "better": "lower",
        "target": 0.17, "benchmark": "python3 bench.py logs_200k.txt"}


def rep(**kw):
    r = dict(BASE)
    r.update(kw)
    return r


def test_target_hit_with_numbers_passes():
    assert gr.check(rep(before={"value": 17.0}, after={"value": 0.15})) == []


def test_claimed_speedup_without_numbers_fails():
    probs = gr.check(rep(after={"value": 0.15}))
    assert any("before AND after" in p for p in probs)


def test_short_of_target_needs_floor_proof():
    probs = gr.check(rep(before={"value": 17.0}, after={"value": 0.3}))
    assert probs and "prove the floor" in probs[0]


def test_floor_must_survive_a_fresh_challenge():
    floor = {"bottleneck": "disk read", "evidence": "profile: 95% in read()",
             "tried": [{"what": "regex precompile", "value": 0.5}, {"what": "mmap", "value": 0.3}]}
    r = rep(before={"value": 17.0}, after={"value": 0.3}, floor=floor)
    assert any("not challenged" in p for p in gr.check(r))
    floor["challenge"] = {"by": "fresh agent", "result": "beaten", "value": 0.12}
    assert any("wasn't the floor" in p for p in gr.check(r))
    floor["challenge"] = {"by": "fresh agent", "result": "held", "value": 0.31}
    assert gr.check(r) == []


def test_benchmark_must_not_change():
    r = rep(before={"value": 17.0, "benchmark": "bench_small.py"}, after={"value": 0.1})
    assert any("different benchmark" in p for p in gr.check(r))


def test_edited_existing_test_is_caught(tmp_path):
    g = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)
    g("init", "-q", "-b", "main")
    g("config", "user.email", "t@t"); g("config", "user.name", "t")
    (tmp_path / "test_speed.py").write_text("assert True\n")
    (tmp_path / "app.py").write_text("x = 1\n")
    g("add", "-A"); g("commit", "-qm", "base")
    g("checkout", "-qb", "work")
    (tmp_path / "app.py").write_text("x = 2\n")
    (tmp_path / "test_new.py").write_text("assert True\n")       # new tests are fine
    g("add", "-A"); g("commit", "-qm", "work")
    assert gr.touched_protected(tmp_path, "main") == []
    (tmp_path / "test_speed.py").write_text("pass\n")            # loosening an old one is not
    assert gr.touched_protected(tmp_path, "main") == ["test_speed.py"]
    assert any("edited" in p for p in gr.check(rep(before={"value": 1}, after={"value": 0.1}), ["test_speed.py"]))


def test_compare_needs_three_fresh_runs_and_picks_by_measure():
    res = gr.compare({"metric": "speedup", "better": "higher",
                      "variants": {"make it faster": [24, 30, 42], "100x + prove the floor": [104, 110, 121]}})
    assert res["winner"] == "100x + prove the floor" and res["margin"] == "clear"
    assert gr.compare({"better": "higher", "variants": {"a": [1, 2], "b": [3, 4, 5]}})["problems"]
