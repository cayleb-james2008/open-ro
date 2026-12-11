#!/usr/bin/env python3
"""Behavioral and security tests for scripts/luau_slop_audit.py.

Standalone (no pytest needed):  python3 scripts/test_luau_slop_audit.py
Under pytest:                   pytest scripts/test_luau_slop_audit.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "luau_slop_audit.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("luau_slop_audit", MODULE_PATH)
    assert spec is not None and spec.loader is not None, f"missing {MODULE_PATH}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(MODULE_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        check=False,
    )


def test_clean_repo_passes_with_zero_findings() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-") as td:
        root = Path(td)
        _write(root, "default.project.json", '{"name": "clean-game"}\n')
        _write(root, ".luaurc", '{"languageMode": "strict"}\n')
        _write(root, "selene.toml", 'std = "roblox"\n')
        _write(root, "features/README.md", "# Feature Map\n")
        _write(
            root,
            "src/server/GameLoop.luau",
            "\n".join(
                [
                    "--!strict",
                    "local GameLoop = {}",
                    "function GameLoop.step(dt: number): number",
                    "\treturn dt * 2",
                    "end",
                    "-- Wait for event rather than polling.",
                    "local label = 'RunService:IsStudio() -- hack wait() :: any'",
                    "local function idle()",
                    "\ttask.wait(5)",
                    "\treturn label",
                    "end",
                    "return GameLoop",
                ]
            )
            + "\n",
        )
        _write(root, "tests/test_game_loop.luau", "local ok = true\nassert(ok)\n")

        report = mod.audit_luau_repo(root)
        cb = report["codebase"]
        assert report["ok"] is True
        assert cb["files_scanned"] == 1
        assert cb["oversized_files"]["count"] == 0
        assert cb["studio_mocks"]["count"] == 0
        assert cb["wait_hacks"]["count"] == 0
        assert cb["type_bypasses"]["count"] == 0
        assert cb["workaround_comments"]["count"] == 0
        assert cb["duplicate_handlers"]["count"] == 0
        assert report["verification"]["has_tests"] is True
        assert report["verification"]["has_feature_map"] is True
        assert "features/README.md" in report["verification"]["feature_maps"]
        assert "luaurc" in report["static"]["detected_checks"]
        assert "selene" in report["static"]["detected_checks"]


def test_detects_all_slop_categories_and_ignores_tests_and_comments() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-") as td:
        root = Path(td)
        # 1. Oversized non-test file (> 1000 lines) + exact 1000-line boundary file
        _write(root, "src/ui/Monolith.luau", "\n".join(f"local v{i} = {i}" for i in range(1005)) + "\n")
        _write(root, "src/ui/Boundary.luau", "\n".join(f"local b{i} = {i}" for i in range(1000)) + "\n")
        # Oversized test file must NOT be flagged
        _write(root, "tests/test_giant.luau", "\n".join(f"local t{i} = {i}" for i in range(1100)) + "\n")
        # Ambient type definitions must NOT be flagged
        _write(root, "scripts/luau/globalTypes.d.luau", "\n".join(f"type T{i} = number" for i in range(1500)) + "\n")

        # 2. Studio mocks, wait hacks, type bypasses, workaround comments
        _write(
            root,
            "src/server/AfkService.luau",
            "\n".join(
                [
                    "--!nocheck",
                    "-- luacheck: ignore unused",
                    "local RunService = game:GetService('RunService')",
                    "-- Comment mentioning RunService:IsStudio() must not count",
                    "local msg = 'RunService:IsStudio() :: any wait(0)'",
                    "if RunService:IsStudio() then",
                    "\twait(0.5)",
                    "end",
                    "if game:GetService('RunService'):IsStudio() then",
                    "\ttask.wait()",
                    "\ttask.wait(0.05)",
                    "end",
                    "-- workaround: retry until profile exists",
                    "local raw = ({} :: any)",
                    "local ok = true -- FIXME: clean up",
                    "local x = 1 -- quick fix for race",
                    "local y = 2 -- hack: force refresh",
                    "local z = 3 -- do not remove",
                    "--[[ block comment with RunService:IsStudio() and wait(1) ]]",
                    "local child = workspace:WaitForChild('Map')",
                    "local done = Instance.new('BindableEvent')",
                    "done.Event:Wait()",
                    "return { msg = msg, raw = raw, ok = ok, x = x, y = y, z = z, child = child }",
                ]
            )
            + "\n",
        )

        # 3. task.wait cluster (3+ non-tiny waits within 20 lines)
        _write(
            root,
            "src/ui/Cutscene.luau",
            "\n".join(
                [
                    "local function play()",
                    "\ttask.wait(0.25)",
                    "\tlocal a = 1",
                    "\ttask.wait(0.35)",
                    "\tlocal b = 2",
                    "\ttask.wait(0.45)",
                    "\treturn a + b",
                    "end",
                    "return play",
                ]
            )
            + "\n",
        )

        # 4. Slop inside tests/ must be excluded from production slop counts
        _write(
            root,
            "tests/test_afk.luau",
            "\n".join(
                [
                    "--!nocheck",
                    "if RunService:IsStudio() then wait(0) end",
                    "-- workaround in test",
                    "local v = ({} :: any)",
                ]
            )
            + "\n",
        )

        report = mod.audit_luau_repo(root)
        cb = report["codebase"]
        assert cb["oversized_files"]["count"] == 1, cb["oversized_files"]
        assert "src/ui/Monolith.luau" in cb["oversized_files"]["samples"][0]

        assert cb["studio_mocks"]["count"] == 2, cb["studio_mocks"]
        assert any("src/server/AfkService.luau:6" in s for s in cb["studio_mocks"]["samples"])
        assert any("src/server/AfkService.luau:9" in s for s in cb["studio_mocks"]["samples"])

        # Legacy wait(0.5) + task.wait() + task.wait(0.05) + Cutscene cluster = 4
        assert cb["wait_hacks"]["count"] == 4, cb["wait_hacks"]
        assert any("src/server/AfkService.luau:7" in s for s in cb["wait_hacks"]["samples"])
        assert any("src/server/AfkService.luau:10" in s for s in cb["wait_hacks"]["samples"])
        assert any("src/server/AfkService.luau:11" in s for s in cb["wait_hacks"]["samples"])
        assert any("src/ui/Cutscene.luau:2" in s for s in cb["wait_hacks"]["samples"])

        # --!nocheck + luacheck: ignore + :: any = 3
        assert cb["type_bypasses"]["count"] == 3, cb["type_bypasses"]
        assert any("src/server/AfkService.luau:1" in s for s in cb["type_bypasses"]["samples"])
        assert any("src/server/AfkService.luau:2" in s for s in cb["type_bypasses"]["samples"])
        assert any("src/server/AfkService.luau:14" in s for s in cb["type_bypasses"]["samples"])

        # 5 workaround/hack/quick fix/do not remove/FIXME comments
        assert cb["workaround_comments"]["count"] == 5, cb["workaround_comments"]
        assert report["verification"]["has_feature_map"] is False


def test_detects_docs_feature_map_variant() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-") as td:
        root = Path(td)
        _write(root, "docs/feature-map.md", "# Game Feature Map\n")
        _write(root, "src/server/Main.luau", "return true\n")
        report = mod.audit_luau_repo(root)
        assert report["verification"]["has_feature_map"] is True
        assert "docs/feature-map.md" in report["verification"]["feature_maps"]


def test_skips_hidden_secrets_vendor_and_symlinks() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-repo-") as td_repo, tempfile.TemporaryDirectory(
        prefix="luau-audit-outside-"
    ) as td_out:
        root = Path(td_repo)
        outside = Path(td_out)
        _write(outside, "escaped.luau", "--!nocheck\nif RunService:IsStudio() then wait(0) end\n")
        _write(outside, "README.md", "# Fake external feature map\n")
        outside_dir = outside / "ext_dir"
        outside_dir.mkdir()
        _write(outside_dir, "bad.luau", "--!nocheck\nwait(0)\n")

        # Symlink file & symlink dir & symlinked feature map escaping root
        (root / "src").mkdir()
        os.symlink(outside / "escaped.luau", root / "src" / "linked.luau")
        os.symlink(outside_dir, root / "src" / "linked_dir")
        (root / "features").mkdir()
        os.symlink(outside / "README.md", root / "features" / "README.md")

        # Hidden dotfiles, secret-named files, build & Wally package directories
        _write(root, ".env", "API_KEY=super-secret\n")
        _write(root, ".hidden/secret.luau", "--!nocheck\nwait(0)\n")
        _write(root, "src/.dotfile.luau", "--!nocheck\nwait(0)\n")
        _write(root, "src/wallet_secrets.luau", "--!nocheck\nwait(0)\n")
        _write(root, "Packages/VendorLib.lua", "--!nocheck\nwait(0)\n")
        _write(root, "ServerPackages/ProfileStore.lua", "if RunService:IsStudio() then wait(0) end\n")
        _write(root, "build/compiled.luau", "--!nocheck\nwait(0)\n")
        _write(root, "docs/archive/OldPack.luau", "--!nocheck\nwait(0)\n")
        _write(root, "src/Clean.luau", "--!strict\nreturn 1\n")

        report = mod.audit_luau_repo(root)
        cb = report["codebase"]
        assert cb["files_scanned"] == 1
        assert cb["studio_mocks"]["count"] == 0
        assert cb["wait_hacks"]["count"] == 0
        assert cb["type_bypasses"]["count"] == 0
        assert report["verification"]["has_feature_map"] is False
        assert mod._no_symlink_components(root / "src" / "linked.luau", root.resolve()) is False
        assert mod._no_symlink_components(root / "src" / "linked_dir" / "bad.luau", root.resolve()) is False


def test_cli_flags_json_without_path_and_missing_path_scrub() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-cli-") as td:
        root = Path(td)
        _write(root, "src/Main.luau", "if RunService:IsStudio() then wait(0) end\n")

        # 1. --json without explicit path audits cwd cleanly
        res_cwd = _run_cli("--json", cwd=root)
        assert res_cwd.returncode == 0, res_cwd.stderr
        payload = json.loads(res_cwd.stdout)
        assert payload["ok"] is True
        assert payload["codebase"]["studio_mocks"]["count"] == 1
        assert payload["codebase"]["wait_hacks"]["count"] == 1

        # 2. --json before path AND after path both work
        res_before = _run_cli("--json", str(root))
        res_after = _run_cli(str(root), "--json")
        assert res_before.returncode == 0 and res_after.returncode == 0
        assert json.loads(res_before.stdout) == json.loads(res_after.stdout)

        # 3. Human-readable Trust Pyramid report
        res_human = _run_cli(str(root))
        assert res_human.returncode == 0
        assert "Trust Pyramid" in res_human.stdout
        assert "1. Codebase" in res_human.stdout
        assert "2. Static" in res_human.stdout
        assert "3. Verification" in res_human.stdout
        assert str(Path.home()) not in res_human.stdout

        # 4. Missing path exits non-zero and scrubs home paths
        fake_home_path = Path.home() / "does-not-exist-luau-audit-xyz"
        res_missing = _run_cli(str(fake_home_path))
        assert res_missing.returncode != 0
        assert str(Path.home()) not in res_missing.stderr
        assert "~/does-not-exist-luau-audit-xyz" in res_missing.stderr

        # Direct scrub helper check (without embedding literal host path strings)
        sample = os.path.join("/", "home", "alice", "projects", "game")
        assert mod._scrub_home(sample) == "~/projects/game"

        # Human output reports true remaining count even when total > MAX_SAMPLES
        many_casts = "\n".join(f"local x{i} = ({{}} :: any)" for i in range(20)) + "\n"
        _write(root, "src/ManyCasts.luau", many_casts)
        res_many = _run_cli(str(root))
        assert res_many.returncode == 0
        assert "(+17 more)" in res_many.stdout, res_many.stdout


def test_detects_duplicate_scripts_and_remote_handlers() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-dup-") as td:
        root = Path(td)
        # 1. Duplicate entry script basenames (classic double-merge / double-reward AI bug)
        _write(root, "src/server/Merge.server.luau", "Remotes.Merge.OnServerEvent:Connect(function() end)\n")
        _write(root, "src/server/legacy/Merge.server.luau", "Remotes.Merge.OnServerEvent:Connect(function() end)\n")
        # 2. Duplicate OnServerInvoke handler on the same remote
        _write(root, "src/server/ShopA.luau", "Remotes.BuyEgg.OnServerInvoke = function() return true end\n")
        _write(root, "src/server/ShopB.luau", "Remotes.BuyEgg.OnServerInvoke = function() return false end\n")
        # 3. Generic loop variables in distinct modules must NOT false-positive
        _write(root, "src/server/LoopA.luau", "for _, remote in ipairs(list) do remote.OnServerEvent:Connect(fn) end\n")
        _write(root, "src/server/LoopB.luau", "for _, remote in ipairs(list) do remote.OnServerEvent:Connect(fn) end\n")
        # 4. Duplicate scripts inside tests/ must be ignored
        _write(root, "tests/a/Merge.server.luau", "Remotes.Merge.OnServerEvent:Connect(function() end)\n")
        _write(root, "tests/b/Merge.server.luau", "Remotes.Merge.OnServerEvent:Connect(function() end)\n")

        report = mod.audit_luau_repo(root)
        dups = report["codebase"]["duplicate_handlers"]
        assert dups["count"] == 3, dups
        samples = " | ".join(dups["samples"])
        assert "Merge.server.luau" in samples
        assert "OnServerEvent:Remotes.Merge" in samples
        assert "OnServerInvoke:Remotes.BuyEgg" in samples
        assert "remote" not in samples.lower() or "remotes." in samples.lower()


def test_flags_studio_beta_particle_apis_but_not_comments_or_tests() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="luau-audit-beta-") as td:
        root = Path(td)
        _write(
            root,
            "src/client/HitFx.client.luau",
            "\n".join(
                [
                    'local ui = Instance.new("ParticleEmitter2D")',
                    "emitter.WarpEnabled = true",
                    "emitter.AlphaErosion = NumberSequence.new(0, 1)",
                    "local props = { DetailEnabled = true }",
                    "local fx = ui :: ParticleEmitter2D",
                    "-- ParticleEmitter2D and AlphaErosion only mentioned in a comment",
                    "if cfg.DetailSize == 2 then end",
                    "local myDetailSize = 4",
                    'label.Text = "Toggle WarpEnabled = on, see .AlphaErosion docs"',
                    "x = 1 --[[ emitter.WarpEnabled = true ]] y = 2",
                    "local DetailEnabled = false",
                    "",
                ]
            ),
        )
        _write(root, "tests/HitFx.spec.luau", "emitter.WarpEnabled = true\n")

        report = mod.audit_luau_repo(root)
        beta = report["codebase"]["beta_only_apis"]
        lines = sorted(int(s.split(":")[1].split(" ")[0]) for s in beta["samples"])
        assert lines == [1, 2, 3, 4, 5], beta
        assert any("studio-beta" in r["action"].lower() for r in report["recommendations"])
        assert "beta-only APIs" in mod.format_human(report)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
    print(f"test_luau_slop_audit: {len(tests)} passed")