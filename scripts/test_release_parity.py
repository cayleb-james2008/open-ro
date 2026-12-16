#!/usr/bin/env python3
"""Behavioral tests for scripts/release_parity.py.

Standalone (no pytest needed):  python3 scripts/test_release_parity.py
Under pytest:                   pytest scripts/test_release_parity.py
Covers the ways a release lock really lies: a changed file, a missing file, a
reused asset id, an upload that never reached the mapping, and a record step
that must never silently overwrite an id.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "release_parity.py"

_spec = importlib.util.spec_from_file_location("release_parity", MODULE_PATH)
rp = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(rp)


def _entry(root: Path, rel: str, asset_id: str | None = None) -> dict:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(f"bytes of {rel}".encode())
    entry = {
        "path": rel,
        "sha256": rp._sha256(path),
        "bytes": path.stat().st_size,
    }
    if asset_id:
        entry["assetId"] = asset_id
    return entry


def _write_lock(root: Path, assets: dict) -> Path:
    lock = root / "assets.lock.json"
    lock.write_text(json.dumps({"version": 1, "game": "test", "assets": assets}), encoding="utf-8")
    return lock


def test_valid_lock_passes() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(
            root,
            {
                "cards/a.png": _entry(root, "assets/images/cards/a.png", "rbxassetid://1"),
                "cards/b.png": _entry(root, "assets/images/cards/b.png", "rbxassetid://2"),
            },
        )
        result = rp.check(lock, root=root, assets_dir=Path("assets"))
        assert result["ok"], result["problems"]
        assert result["asset_count"] == 2 and result["uploaded_count"] == 2


def test_sha_mismatch_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        entry = _entry(root, "assets/a.png", "rbxassetid://1")
        lock = _write_lock(root, {"a": entry})
        (root / "assets/a.png").write_bytes(b"changed after the lock was written")
        result = rp.check(lock, root=root)
        assert not result["ok"]
        assert any("sha256 changed" in p for p in result["problems"]), result["problems"]


def test_missing_file_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        entry = _entry(root, "assets/a.png", "rbxassetid://1")
        lock = _write_lock(root, {"a": entry})
        (root / "assets/a.png").unlink()
        result = rp.check(lock, root=root)
        assert not result["ok"]
        assert any("missing" in p for p in result["problems"]), result["problems"]


def test_duplicate_asset_id_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(
            root,
            {
                "a": _entry(root, "assets/a.png", "rbxassetid://9"),
                "b": _entry(root, "assets/b.png", "rbxassetid://9"),
            },
        )
        result = rp.check(lock, root=root)
        assert not result["ok"]
        assert any("used by both" in p for p in result["problems"]), result["problems"]


def test_pending_lists_unuploaded() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(
            root,
            {
                "a": _entry(root, "assets/a.png", "rbxassetid://1"),
                "b": _entry(root, "assets/b.png"),
            },
        )
        result = rp.check(lock, root=root)
        assert result["pending"] == ["b"], result["pending"]


def test_mapping_parity() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(root, {"a": _entry(root, "assets/a.png", "rbxassetid://1")})
        good = root / "map.json"
        good.write_text(json.dumps({"a": "rbxassetid://1"}), encoding="utf-8")
        assert rp.check(lock, root=root, mapping_path=good)["ok"]

        bad = root / "bad.json"
        bad.write_text(json.dumps({"a": "rbxassetid://2"}), encoding="utf-8")
        result = rp.check(lock, root=root, mapping_path=bad)
        assert not result["ok"]
        assert any("mapping id" in p for p in result["problems"]), result["problems"]

        extra = root / "extra.json"
        extra.write_text(json.dumps({"a": "rbxassetid://1", "ghost": "rbxassetid://3"}), encoding="utf-8")
        result = rp.check(lock, root=root, mapping_path=extra)
        assert any("ghost" in p for p in result["problems"]), result["problems"]


def test_record_upload_refuses_conflict_and_backs_up() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(root, {"a": _entry(root, "assets/a.png")})
        first = rp.record_upload(lock, "a", "rbxassetid://1")
        assert first["changed"] and first["assetId"] == "rbxassetid://1"
        assert (root / "assets.lock.json.bak").is_file()

        again = rp.record_upload(lock, "a", "rbxassetid://1")
        assert not again["changed"]

        try:
            rp.record_upload(lock, "a", "rbxassetid://2")
        except SystemExit as err:
            assert "refusing" in str(err), str(err)
        else:
            raise AssertionError("a conflicting id must be refused without --force")

        forced = rp.record_upload(lock, "a", "rbxassetid://2", force=True)
        assert forced["assetId"] == "rbxassetid://2"
        data = json.loads(lock.read_text(encoding="utf-8"))
        assert data["assets"]["a"]["assetId"] == "rbxassetid://2", data


def test_orphan_warns_then_strict_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(root, {"a": _entry(root, "assets/a.png", "rbxassetid://1")})
        (root / "assets/orphan.png").write_bytes(b"never in the lock")
        result = rp.check(lock, root=root, assets_dir=Path("assets"))
        assert result["ok"], result["problems"]
        assert any("orphan" in w for w in result["warnings"]), result["warnings"]
        strict = rp.check(lock, root=root, assets_dir=Path("assets"), strict=True)
        assert not strict["ok"]
        assert any("orphan" in p for p in strict["problems"]), strict["problems"]


def test_cli_check_exit_codes() -> None:
    with tempfile.TemporaryDirectory(prefix="rp-test-") as td:
        root = Path(td)
        lock = _write_lock(root, {"a": _entry(root, "assets/a.png", "rbxassetid://1")})
        base = [sys.executable, str(MODULE_PATH), "check", "--lock", str(lock), "--root", str(root)]
        proc = subprocess.run(base, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stdout + proc.stderr

        (root / "assets/a.png").write_bytes(b"tampered")
        proc = subprocess.run(base, capture_output=True, text=True)
        assert proc.returncode == 1, proc.stdout + proc.stderr
        assert "FAIL" in proc.stdout, proc.stdout


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
        print(f"ok   {test.__name__}")
    print(f"\nall {len(tests)} release-parity tests passed")

def test_reject_wrong_destination_and_outside_file(tmp_path):
    lock = _write_lock(tmp_path, {"a": _entry(tmp_path, "assets/a.png", "42")})
    unbound = rp.check(lock, root=tmp_path, place_id=12)
    assert not unbound["ok"] and "add \"placeId\": 12 to assets.lock.json" in unbound["problems"][0]
    data = json.loads(lock.read_text())
    data.update(placeId="12", universeId=3)
    lock.write_text(json.dumps(data))
    assert rp.check(lock, root=tmp_path, place_id=12, universe_id=3)["ok"]
    assert not rp.check(lock, root=tmp_path, universe_id=4)["ok"]
    data["assets"]["a"]["path"] = "../escape.png"
    lock.write_text(json.dumps(data))
    assert "outside" in rp.check(lock, root=tmp_path)["problems"][0]


def test_identical_alias_requires_explicit_key_and_hash(tmp_path):
    a = _entry(tmp_path, "assets/base.png", "338")
    (tmp_path / "assets/day.png").write_bytes((tmp_path / "assets/base.png").read_bytes())
    b = _entry(tmp_path, "assets/day.png", "338")
    lock = _write_lock(tmp_path, {"day": b, "base": a})
    assert not rp.check(lock, root=tmp_path)["ok"]
    b["aliasOf"] = "base"
    lock = _write_lock(tmp_path, {"day": b, "base": a})
    assert rp.check(lock, root=tmp_path, strict=True)["ok"]
    (tmp_path / "assets/day.png").write_text("different")
    assert not rp.check(lock, root=tmp_path, strict=True)["ok"]


def test_strict_mapping_does_not_omit_pending(tmp_path):
    lock = _write_lock(tmp_path, {"a": _entry(tmp_path, "assets/a.png")})
    mapping = tmp_path / "map.json"
    mapping.write_text("{}")
    assert not rp.check(lock, root=tmp_path, mapping_path=mapping, strict=True)["ok"]