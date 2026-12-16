#!/usr/bin/env python3
"""Behavioral tests for scripts/ui_readability_check.py.

Standalone (no pytest needed):  python3 scripts/test_ui_readability_check.py
Under pytest:                   pytest scripts/test_ui_readability_check.py

The checker judges TextSize *literals* only: drawn = canvas x phone scale,
floor 11pt drawn by default. Token/variable/function TextSize is counted as
non-literal and never judged; hard-coded topbar 36/58 near GuiService/topbar
code warns without failing.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "ui_readability_check.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("ui_readability_check", MODULE_PATH)
    assert spec is not None and spec.loader is not None, f"missing {MODULE_PATH}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(MODULE_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_clean_tree_passes_and_nonliterals_are_not_judged() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="ui-read-") as td:
        root = Path(td)
        _write(
            root,
            "src/ui/Hud.luau",
            "\n".join(
                [
                    "local a = { TextSize = 22 }",  # 14.3 drawn at 0.65: passes
                    "local b = { TextSize = 17 }",  # 11.05 drawn: passes
                    "local c = { TextSize = UiTokens.TEXT.caption }",
                    "local d = { TextSize = txtSz }",
                    "local e = { TextSize = function() return 9 end }",
                    "-- TextSize = 8 in a comment must not count",
                    'local s = "TextSize = 8 in a string must not count"',
                    "",
                ]
            ),
        )
        report = mod.scan_root(root / "src" / "ui", 0.65, 11.0)
        assert report["ok"] is True, report
        assert report["below_floor_count"] == 0
        assert report["textsize_literals"] == 2
        assert report["textsize_nonliteral"] == 3, report
        hist = {entry["canvas"]: entry["count"] for entry in report["histogram"]}
        assert hist == {22.0: 1, 17.0: 1}, hist


def test_subfloor_literals_fail_with_per_file_counts() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="ui-read-") as td:
        root = Path(td)
        _write(
            root,
            "src/ui/ForgeModal.luau",
            "local a = { TextSize = 12 }\nlocal b = { TextSize = 9 }\nlocal c = { TextSize = 20 }\n",
        )
        _write(root, "src/ui/Hud.luau", "local d = { TextSize = 17 }\n")
        report = mod.scan_root(root / "src" / "ui", 0.65, 11.0)
        assert report["ok"] is False
        assert report["below_floor_count"] == 2
        by_path = {entry["path"]: entry for entry in report["per_file"]}
        assert by_path["ForgeModal.luau"]["below_floor"] == 2
        assert by_path["ForgeModal.luau"]["literals"] == 3
        assert by_path["Hud.luau"]["below_floor"] == 0
        drawn = [site["drawn"] for site in by_path["ForgeModal.luau"]["sites"]]
        assert drawn == [7.8, 5.85], drawn
        assert "ForgeModal.luau: 2 below floor" in mod.format_human(report)
        # the factory gate shows these two keys when it fails
        assert report["error_count"] == 2
        assert report["problems"][0] == "ForgeModal.luau:1 TextSize 12 draws 7.8pt on a phone (floor 11)"


def test_phone_scale_changes_the_verdict() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="ui-read-") as td:
        root = Path(td)
        _write(root, "Hud.luau", "local a = { TextSize = 17 }\n")
        # 17 x 0.65 = 11.05 passes the phone floor; 17 x 0.5 = 8.5 fails it.
        assert mod.scan_root(root, 0.65, 11.0)["ok"] is True
        assert mod.scan_root(root, 0.5, 11.0)["ok"] is False
        assert mod.scan_root(root, 1.5, 11.0)["min_canvas_textsize"] == 7.33


def test_topbar_constants_warn_without_failing() -> None:
    mod = _load_module()
    with tempfile.TemporaryDirectory(prefix="ui-read-") as td:
        root = Path(td)
        _write(
            root,
            "Hud.luau",
            "\n".join(
                [
                    "local TOPBAR_H = 58",
                    "local inset = GuiService:GetGuiInset() + 36",
                    "local c = Color3.fromRGB(58, 66, 92)",  # no topbar context: no warn
                    "-- topbar height 58 in a comment must not warn",
                    "local ok = { TextSize = 22 }",
                    "",
                ]
            ),
        )
        report = mod.scan_root(root, 0.65, 11.0)
        assert report["topbar_warning_count"] == 2, report["topbar_warnings"]
        assert sorted(w["value"] for w in report["topbar_warnings"]) == [36, 58]
        assert report["ok"] is True  # warnings alone never fail the check


def test_cli_exit_codes_and_json() -> None:
    with tempfile.TemporaryDirectory(prefix="ui-read-") as td:
        root = Path(td)
        _write(root, "Hud.luau", "local a = { TextSize = 22 }\n")
        clean = _run_cli("--root", str(root), "--phone-scale", "0.65", "--floor", "11")
        assert clean.returncode == 0, clean.stdout + clean.stderr
        assert "Result: PASS" in clean.stdout

        _write(root, "Bad.luau", "local b = { TextSize = 10 }\n")
        dirty = _run_cli("--root", str(root))
        assert dirty.returncode == 1, dirty.stdout + dirty.stderr
        assert "Result: FAIL" in dirty.stdout

        payload = _run_cli("--root", str(root), "--json")
        assert payload.returncode == 1
        report = json.loads(payload.stdout)
        assert report["ok"] is False
        assert report["below_floor_count"] == 1
        assert report["phone_scale"] == 0.65

        positional = _run_cli(str(root))
        assert positional.returncode == 1
        assert "Below floor: 1" in positional.stdout

        missing = _run_cli("--root", str(root / "does-not-exist-xyz"))
        assert missing.returncode == 2
        assert "root not found" in missing.stderr


def test_self_test_mode_passes() -> None:
    res = _run_cli("--self-test")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "self-test: PASS" in res.stdout


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
    print(f"test_ui_readability_check: {len(tests)} passed")