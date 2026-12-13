"""Tests for scripts/voxel_forge_blender.py (manifold voxel grid + voxel-only Luau map audit)."""

import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voxel_forge_blender as vfb


def test_diagonal_contact_repair_eliminates_kissing_corners():
    occ = np.zeros((3, 3, 2), dtype=bool)
    occ[0, 0, 0] = True
    occ[1, 1, 0] = True
    fixed = vfb.fix_diagonal_contacts(occ)
    # Must bridge at least one adjacent cell so no edge-only corner kiss remains
    assert fixed[1, 0, 0] or fixed[0, 1, 0]


def test_audit_luau_flags_non_voxel_and_ignores_comments():
    bad = """
    -- WedgePart in comment must be ignored
    local w = Instance.new("WedgePart")
    p.Material = Enum.Material.WoodPlanks
    c.Shape = Enum.PartType.Cylinder
    """
    findings = vfb.audit_luau_text(bad, "bad.luau")
    kinds = {f["kind"] for f in findings}
    assert "WedgePart" in kinds
    assert "NonVoxelMaterial" in kinds
    assert "SmoothPartType" in kinds
    assert len(findings) == 3

    clean = """
    -- Voxel-only builder
    local b = Instance.new("Part")
    b.Shape = Enum.PartType.Block
    b.Material = Enum.Material.SmoothPlastic
    b.TopSurface = Enum.SurfaceType.Studs
    """
    assert vfb.audit_luau_text(clean, "clean.luau") == []


def test_emit_luau_and_scale_tiers():
    assert set(vfb.SCALE_TIERS.keys()) == {"accessory", "prop", "building", "map"}
    assert vfb.SCALE_TIERS["map"]["vox"] > vfb.SCALE_TIERS["building"]["vox"] > vfb.SCALE_TIERS["prop"]["vox"]
    luau = vfb.emit_luau_mesh_module(
        "DemoProp",
        {
            "verts": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
            "uvs": [[0, 0], [1, 0], [0, 1]],
            "tris": [[1, 2, 3]],
            "triUvs": [[1, 2, 3]],
            "size": [1.0, 1.0, 1.0],
        },
        asset_prefix="rbxasset://flyspace/models/",
    )
    assert 'id = "DemoProp"' in luau
    assert 'texture = "rbxasset://flyspace/models/DemoProp.png"' in luau


def test_audit_luau_files_cli_directory():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "Map.luau"
        p.write_text('local a = Instance.new("Part")\na.Material = Enum.Material.Cobblestone\n', encoding="utf-8")
        assert len(vfb.audit_luau_files([Path(td)])) == 1
        p.write_text('local a = Instance.new("Part")\na.Material = Enum.Material.SmoothPlastic\n', encoding="utf-8")
        assert vfb.audit_luau_files([Path(td)]) == []
