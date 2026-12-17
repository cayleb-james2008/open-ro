"""Repo invariants gate (O2): validate_pack, vault lint, strategic spine,
factory.py line ceiling, zero machine home paths, and the 2027 Roblox API
deadline audit (scripts/verify_invariants.py).
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_invariants.py"
sys.path.insert(0, str(ROOT / "scripts"))

import verify_invariants as vi

# Built by concatenation so this test file carries no literal machine path.
FAKE_HOME = "/home/" + "alice/repo"

SPINE = [
    "GLOSSARY.md",
    "SCOPE.md",
    "CODING_STANDARDS.md",
    "docs/adr/0001-real-ip-and-art-pipeline.md",
    "docs/adr/0002-studio-seat-and-player-panel-bar.md",
    "docs/adr/0003-trust-ladder-and-factory-decomposition.md",
]


def filler(title, lines=12):
    body = "\n".join(f"filler line {i} for {title}" for i in range(lines))
    return f"# {title}\n{body}\n"


def make_clean_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel in SPINE:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(filler(rel), encoding="utf-8")
    links = "\n".join(f"[{name}]({name})" for name in SPINE[:3]) + "\n"
    (root / "AGENTS.md").write_text("# Agents\n" + links, encoding="utf-8")
    (root / "Home.md").write_text("# Home\n" + links, encoding="utf-8")
    (root / "scripts").mkdir(exist_ok=True)
    (root / "scripts" / "factory.py").write_text("x = 1\n" * 5, encoding="utf-8")
    (root / "scripts" / "validate_pack.py").write_text(
        "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n", encoding="utf-8")
    (root / "playbook").mkdir(exist_ok=True)
    (root / "playbook" / "games.json").write_text(json.dumps(
        {"demo": {"active": True, "dir": "~/definitely-missing-openro-fixture"}}),
        encoding="utf-8")
    return root


def by_id(report):
    return {c["id"]: c for c in report["checks"]}


def test_clean_synthetic_repo_passes(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    report = vi.check_all(root, skip_games=True)
    assert report["ok"] is True, report["errors"]
    assert report["checked"] == 7
    assert report["passed"] == 7
    assert report["failed"] == 0
    assert report["error_count"] == 0

    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "--skip-games", "--json"],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert json.loads(out.stdout)["ok"] is True


def test_missing_spine_doc_and_adr_fail(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    (root / "SCOPE.md").unlink()
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["strategic_spine"]["ok"] is False
    assert report["ok"] is False

    root2 = make_clean_repo(tmp_path / "repo2")
    (root2 / SPINE[4]).unlink()
    report2 = vi.check_all(root2, skip_games=True)
    assert by_id(report2)["strategic_spine"]["ok"] is False


def test_factory_line_ceiling_boundary(tmp_path):
    assert vi.FACTORY_MAX_LINES == 1550
    root = make_clean_repo(tmp_path / "repo")
    factory = root / "scripts" / "factory.py"
    factory.write_text("x = 1\n" * vi.FACTORY_MAX_LINES, encoding="utf-8")
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["factory_line_ceiling"]["ok"] is True

    factory.write_text("x = 1\n" * (vi.FACTORY_MAX_LINES + 1), encoding="utf-8")
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["factory_line_ceiling"]["ok"] is False


def test_no_machine_home_paths(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    scope = root / "SCOPE.md"
    scope.write_text(scope.read_text(encoding="utf-8") + FAKE_HOME + "\n", encoding="utf-8")
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["no_machine_home_paths"]["ok"] is False

    make_clean_repo(root)
    tool = root / "scripts" / "tool.py"
    tool.write_text(f'ROOT = "{FAKE_HOME}"\n', encoding="utf-8")
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["no_machine_home_paths"]["ok"] is False

    tool.unlink()
    (root / "scripts" / "test_foo.py").write_text(
        f'FIXTURE = "{FAKE_HOME}"\n', encoding="utf-8")
    (root / "scripts" / "tool2.py").write_text(
        'PATTERN = r"/home/[^/\\s]+"\n', encoding="utf-8")
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["no_machine_home_paths"]["ok"] is True, report["errors"]


def test_violating_luau_game_root_fails_deadline_check(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    game = tmp_path / "game"
    (game / "src/client").mkdir(parents=True)
    (game / "src/client/Main.client.luau").write_text(
        "player.Character:Destroy()\n", encoding="utf-8")
    report = vi.check_all(root, game_roots=[game])
    assert by_id(report)["roblox_deadline_audit"]["ok"] is False
    assert report["ok"] is False

    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root),
         "--game-root", str(game), "--json"],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 1, out.stdout + out.stderr


def test_malformed_games_json_and_missing_explicit_game_root_fail_closed(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    (root / "playbook" / "games.json").write_text("{corrupt json", encoding="utf-8")
    bad_json = vi.check_all(root, skip_games=False)
    assert by_id(bad_json)["roblox_deadline_audit"]["ok"] is False
    assert bad_json["ok"] is False

    make_clean_repo(root)
    missing_game = tmp_path / "no-such-game"
    bad_root = vi.check_all(root, game_roots=[missing_game], skip_games=False)
    assert by_id(bad_root)["roblox_deadline_audit"]["ok"] is False
    assert by_id(bad_root)["launch_package_audit"]["ok"] is False
    assert bad_root["ok"] is False


def test_launch_package_audit_in_verify_invariants(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    game = tmp_path / "broken-game"
    (game / "src").mkdir(parents=True)
    (game / "src" / "Main.luau").write_text("return 1\n", encoding="utf-8")
    (game / "launch_package.json").write_text(json.dumps({"game": "broken-game"}), encoding="utf-8")

    rep = vi.check_all(root, game_roots=[game], skip_games=False)
    assert by_id(rep)["launch_package_audit"]["ok"] is False
    assert rep["ok"] is False


def test_broken_relative_link_fails_vault_lint(tmp_path):
    root = make_clean_repo(tmp_path / "repo")
    home = root / "Home.md"
    home.write_text(home.read_text(encoding="utf-8") + "[missing](no-such-file.md)\n",
                    encoding="utf-8")
    report = vi.check_all(root, skip_games=True)
    assert by_id(report)["vault_lint"]["ok"] is False
    assert report["ok"] is False


def test_live_repo_smoke():
    report = vi.check_all(ROOT)
    assert report["ok"] is True, report["errors"][:10]
    for script in ("scripts/validate_pack.py", "scripts/vault_lint.py"):
        out = subprocess.run([sys.executable, str(ROOT / script)],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        assert out.returncode == 0, out.stdout + out.stderr