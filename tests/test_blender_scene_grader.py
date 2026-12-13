"""Unit and headless Blender 5.3 integration tests for scripts/blender_scene_grader.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import blender_scene_grader as bsg  # noqa: E402


def _write_box_obj(
    path: Path,
    size: tuple[float, float, float] = (2.0, 2.0, 2.0),
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    *,
    drop_bottom: bool = False,
) -> Path:
    """Write a clean closed (or optionally open-bottom) box OBJ."""
    sx, sy, sz = size
    ox, oy, oz = offset
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    verts = [
        (ox - hx, oy, oz - hz),
        (ox + hx, oy, oz - hz),
        (ox + hx, oy + sy, oz - hz),
        (ox - hx, oy + sy, oz - hz),
        (ox - hx, oy, oz + hz),
        (ox + hx, oy, oz + hz),
        (ox + hx, oy + sy, oz + hz),
        (ox - hx, oy + sy, oz + hz),
    ]
    faces = [
        (1, 2, 3, 4),  # back
        (5, 8, 7, 6),  # front
        (1, 5, 6, 2),  # bottom
        (4, 3, 7, 8),  # top
        (1, 4, 8, 5),  # left
        (2, 6, 7, 3),  # right
    ]
    if drop_bottom:
        faces.pop(2)
    lines = ["# synthetic test box"]
    for vx, vy, vz in verts:
        lines.append(f"v {vx:.4f} {vy:.4f} {vz:.4f}")
    for f in faces:
        lines.append("f " + " ".join(str(i) for i in f))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_geometry_grading_watertight_open_budget_and_aspect(tmp_path: Path) -> None:
    good_obj = _write_box_obj(tmp_path / "shrine_pillar.obj", size=(2.0, 3.0, 2.0))
    open_obj = _write_box_obj(tmp_path / "open_shell.obj", size=(2.0, 2.0, 2.0), drop_bottom=True)
    needle_obj = _write_box_obj(tmp_path / "needle.obj", size=(0.05, 5.0, 0.05))

    m_good = bsg.inspect_obj_geometry(good_obj)
    assert m_good["verts"] == 8
    assert m_good["faces"] == 6
    assert m_good["tris"] == 12
    assert m_good["non_manifold_edges"] == 0
    assert m_good["boundary_edges"] == 0
    assert m_good["watertight"] is True
    assert m_good["size_xyz"] == [2.0, 3.0, 2.0]

    r_good = bsg.evaluate_geometry_report({"name": "shrine_pillar", "path": str(good_obj), "max_tris": 100}, m_good)
    assert r_good["ok"] is True
    assert r_good["failures"] == []

    # Over-budget failure
    r_over = bsg.evaluate_geometry_report({"name": "shrine_pillar", "path": str(good_obj), "max_tris": 8}, m_good)
    assert r_over["ok"] is False
    assert any("OVER_TRI_BUDGET" in f for f in r_over["failures"])

    # Open shell fails strict watertight check, passes when require_watertight=False
    m_open = bsg.inspect_obj_geometry(open_obj)
    assert m_open["boundary_edges"] == 4
    assert m_open["watertight"] is False
    r_open_strict = bsg.evaluate_geometry_report({"name": "open_shell", "path": str(open_obj), "max_tris": 100}, m_open, require_watertight=True)
    assert r_open_strict["ok"] is False
    assert any("NOT_WATERTIGHT" in f for f in r_open_strict["failures"])
    r_open_allow = bsg.evaluate_geometry_report({"name": "open_shell", "path": str(open_obj), "max_tris": 100}, m_open, require_watertight=False)
    assert r_open_allow["ok"] is True

    # Degenerate needle aspect fails aspect check
    m_needle = bsg.inspect_obj_geometry(needle_obj)
    r_needle = bsg.evaluate_geometry_report({"name": "needle", "path": str(needle_obj), "max_tris": 100}, m_needle)
    assert r_needle["ok"] is False
    assert any("DEGENERATE_ASPECT" in f for f in r_needle["failures"])


def test_manifest_and_metrics_only_cli(tmp_path: Path, capsys) -> None:
    a = _write_box_obj(tmp_path / "a.obj", size=(2.0, 2.0, 2.0))
    b = _write_box_obj(tmp_path / "b.obj", size=(2.0, 2.0, 2.0), drop_bottom=True)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"assets": [{"name": "AssetA", "path": "a.obj", "max_tris": 50}, {"name": "AssetB", "path": "b.obj"}]}),
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    rc_fail = bsg.main(["grade", "--manifest", str(manifest), "--out-dir", str(out_dir), "--metrics-only", "--json"])
    assert rc_fail == 1
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is False
    assert rep["passed_count"] == 1
    assert rep["failed_count"] == 1
    assert rep["assets"][0]["name"] == "AssetA" and rep["assets"][0]["ok"] is True
    assert rep["assets"][1]["name"] == "AssetB" and rep["assets"][1]["ok"] is False

    # Passing --allow-open succeeds with exit 0
    rc_pass = bsg.main(["grade", "--inputs", str(a), str(b), "--out-dir", str(out_dir), "--allow-open", "--metrics-only", "--json"])
    assert rc_pass == 0
    rep2 = json.loads(capsys.readouterr().out)
    assert rep2["ok"] is True
    assert rep2["passed_count"] == 2


@pytest.mark.skipif(not Path(bsg.DEFAULT_BLENDER_BIN).is_file(), reason="/usr/bin/blender not installed")
def test_real_headless_blender_four_angle_sheet_and_diorama(tmp_path: Path, capsys) -> None:
    a = _write_box_obj(tmp_path / "shrine_base.obj", size=(2.4, 1.8, 2.0))
    b = _write_box_obj(tmp_path / "lantern_pillar.obj", size=(1.2, 3.2, 1.2))
    out_dir = tmp_path / "renders"
    diorama = out_dir / "hub_diorama.png"

    rc = bsg.main([
        "grade",
        "--inputs", str(a), str(b),
        "--out-dir", str(out_dir),
        "--diorama", str(diorama),
        "--samples", "8",
        "--tile-size", "256",
        "--timeout", "90",
        "--json",
    ])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["engine"] == "CYCLES_CPU"
    assert rep["passed_count"] == 2
    assert rep["diorama_png"] == str(diorama.resolve()) or Path(rep["diorama_png"]).name == "hub_diorama.png"

    for asset in rep["assets"]:
        sheet = Path(asset["sheet_png"])
        assert sheet.is_file()
        assert asset["blender_bmesh"]["non_manifold_edges"] == 0
        assert asset["blender_bmesh"]["boundary_edges"] == 0
        with Image.open(sheet) as im:
            assert im.width >= 500 and im.height >= 550
            arr = np.asarray(im.convert("RGB"), dtype=np.float32)
            assert float(arr.std()) >= 12.0

    assert diorama.is_file()
    with Image.open(diorama) as dim:
        assert dim.size == (1280, 720)
        arr = np.asarray(dim.convert("RGB"), dtype=np.float32)
        assert float(arr.std()) >= 12.0
