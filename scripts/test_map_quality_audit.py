"""Tests for scripts/map_quality_audit.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_quality_audit as mqa


def _write_mesh(path: Path, tris_count: int) -> None:
    tris_lines = "\n".join(f"\t\t{{ {i+1}, {i+2}, {i+3} }}," for i in range(tris_count))
    path.write_text(
        f"local MeshData = {{\n\tverts = {{}},\n\ttris = {{\n{tris_lines}\n\t}},\n}}\nreturn MeshData\n",
        encoding="utf-8",
    )


def _make_rich_hub(path: Path) -> Path:
    im = Image.new("RGB", (320, 240), (96, 182, 255))
    draw = ImageDraw.Draw(im)
    # Top band: stylized sky + sunlit pagoda roofline
    draw.polygon([(20, 70), (160, 15), (300, 70)], fill=(212, 54, 62), outline=(20, 20, 28))
    # Middle band: vibrant landmarks & plots
    for x in range(10, 300, 45):
        draw.rectangle((x, 88, x + 32, 150), fill=(250, 198, 66), outline=(18, 22, 32), width=2)
    # Bottom band: grass, path, fences
    draw.rectangle((0, 160, 320, 240), fill=(68, 178, 86))
    for x in range(0, 320, 24):
        draw.rectangle((x, 168, x + 12, 232), fill=(172, 122, 74), outline=(42, 28, 16))
    im.save(path, format="PNG")
    return path


def test_audit_passes_for_valid_world_meshes_and_hub(tmp_path: Path, capsys) -> None:
    world = tmp_path / "WorldBuilder.luau"
    world.write_text(
        """
        local zMin, zMax = -88, -46
        local xMin, xMax = px - 13, px + 13
        """,
        encoding="utf-8",
    )
    meshes = tmp_path / "Meshes"
    meshes.mkdir()
    for i in range(6):
        _write_mesh(meshes / f"Landmark_Structure{i}.luau", 140)
    # Excluded character/weight/mount + trivial small prop should not inflate landmark count
    _write_mesh(meshes / "R6Bevel_Torso.luau", 200)
    _write_mesh(meshes / "Weight_Dumbbell.luau", 180)
    _write_mesh(meshes / "Landmark_SmallPebble.luau", 25)

    hub = _make_rich_hub(tmp_path / "hub.png")
    rc = mqa.main([
        "audit",
        "--world-luau", str(world),
        "--meshes-dir", str(meshes),
        "--hub-image", str(hub),
        "--min-pen-w", "24",
        "--min-pen-d", "38",
        "--min-landmark-meshes", "6",
        "--json",
    ])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["pen"]["width"] == 26.0
    assert rep["pen"]["depth"] == 42.0
    assert rep["meshes"]["nontrivial_landmark_count"] == 6
    assert len(rep["hub"]["bands"]) == 3
    assert rep["hub"]["richness_score"] > 30.0


def test_pen_dimension_fallback_parsers(tmp_path: Path) -> None:
    assert mqa.parse_pen_dimensions("local penWidth = 28\nlocal penDepth = 44") == {
        "width": 28.0,
        "depth": 44.0,
        "sources": ["penWidth_var", "penDepth_var"],
    }
    floor_luau = 'local floor = makePart(m, "PenFloor", Vector3.new(30, 1, 46), CFrame.new())'
    assert mqa.parse_pen_dimensions(floor_luau) == {
        "width": 30.0,
        "depth": 46.0,
        "sources": ["PenFloor", "PenFloor"],
    }
    slots_luau = """
    local slotPositions = {
        Vector3.new(-12, 0, -20),
        Vector3.new(12, 0, 20),
    }
    """
    assert mqa.parse_pen_dimensions(slots_luau) == {
        "width": 24.0,
        "depth": 40.0,
        "sources": ["slotPositions_span", "slotPositions_span"],
    }


def test_audit_fails_on_small_pen_few_landmarks_or_blank_hub(tmp_path: Path) -> None:
    meshes = tmp_path / "Meshes"
    meshes.mkdir()
    for i in range(4):
        _write_mesh(meshes / f"Landmark_{i}.luau", 120)

    small_world = tmp_path / "WorldSmall.luau"
    small_world.write_text("local xMin, xMax = -8, 8\nlocal zMin, zMax = -15, 15\n", encoding="utf-8")

    hub = _make_rich_hub(tmp_path / "hub.png")
    rep_json = tmp_path / "fail.json"
    rc = mqa.main([
        "audit",
        "--world-luau", str(small_world),
        "--meshes-dir", str(meshes),
        "--hub-image", str(hub),
        "--min-pen-w", "24",
        "--min-pen-d", "38",
        "--min-landmark-meshes", "6",
        "--json", str(rep_json),
    ])
    assert rc == 1
    rep = json.loads(rep_json.read_text())
    assert rep["ok"] is False
    assert any("pen width" in p for p in rep["problems"])
    assert any("pen depth" in p for p in rep["problems"])
    assert any("landmark mesh count" in p for p in rep["problems"])

    # Blank hub image also fails
    good_world = tmp_path / "WorldGood.luau"
    good_world.write_text("local penWidth = 26\nlocal penDepth = 42\n", encoding="utf-8")
    for i in range(4, 7):
        _write_mesh(meshes / f"Landmark_{i}.luau", 120)
    blank_hub = tmp_path / "blank_hub.png"
    Image.fromarray(np.full((120, 160, 3), 25, dtype=np.uint8), "RGB").save(blank_hub)
    assert mqa.main([
        "audit",
        "--world-luau", str(good_world),
        "--meshes-dir", str(meshes),
        "--hub-image", str(blank_hub),
    ]) == 1


def test_composition_standard_passes_open_map_and_fails_cramped_tunnel(tmp_path: Path, capsys) -> None:
    meshes = tmp_path / "Meshes"
    meshes.mkdir()
    for i in range(6):
        _write_mesh(meshes / f"Landmark_{i}.luau", 140)
    hub = _make_rich_hub(tmp_path / "hub.png")

    open_world = tmp_path / "OpenWorld.luau"
    open_world.write_text(
        """
        local penWidth = 26
        local penDepth = 42
        local runLaneWidth = 40
        local hubCenterWidth = 48
        local minBuildingGap = 20
        local gateArchHeight = 28
        """,
        encoding="utf-8",
    )
    rc_ok = mqa.main([
        "audit",
        "--world-luau", str(open_world),
        "--meshes-dir", str(meshes),
        "--hub-image", str(hub),
        "--composition-standard",
        "--json",
    ])
    assert rc_ok == 0
    rep_ok = json.loads(capsys.readouterr().out)
    assert rep_ok["ok"] is True
    assert rep_ok["hub"]["calm_negative_space_ratio"] >= 0.40
    assert rep_ok["composition"]["run_lane_width"] == 40.0

    cramped_world = tmp_path / "CrampedWorld.luau"
    cramped_world.write_text(
        """
        local penWidth = 26
        local penDepth = 42
        local runLaneWidth = 20
        local hubCenterWidth = 24
        local minBuildingGap = 8
        local gateArchHeight = 14
        for _, az in ipairs(archZList) do
            SteppedCaveArchway(az)
        end
        """,
        encoding="utf-8",
    )
    noisy_hub = tmp_path / "noisy_hub.png"
    rng = np.random.default_rng(7)
    arr = rng.integers(0, 255, size=(120, 160, 3), dtype=np.uint8)
    Image.fromarray(arr, "RGB").save(noisy_hub)

    rc_fail = mqa.main([
        "audit",
        "--world-luau", str(cramped_world),
        "--meshes-dir", str(meshes),
        "--hub-image", str(noisy_hub),
        "--composition-standard",
        "--json",
    ])
    assert rc_fail == 1
    rep_fail = json.loads(capsys.readouterr().out)
    assert rep_fail["ok"] is False
    joined = " | ".join(rep_fail["problems"])
    assert "run lane width" in joined
    assert "hub center width" in joined
    assert "building gap" in joined
    assert "arch height" in joined
    assert "mid-lane arch clutter" in joined
    assert "calm_negative_space_ratio" in joined
