"""Tests for scripts/ui_kit_forge.py (8-piece UI kit generation, 9-slice math & quality gate)."""

import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ui_kit_forge as ukf


def test_build_full_voxel_and_pixel_kits():
    for style in ("voxel", "pixel"):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "ui"
            luau = Path(td) / "UiKitSlices.luau"
            res = ukf.build_kit(
                out_dir=out,
                theme_name="seal" if style == "voxel" else "fly",
                style_mode=style,
                asset_prefix="rbxasset://seal/ui/",
                luau_out=luau,
            )
            assert len(res["pieces"]) == len(ukf.KIT_SPECS)
            text = luau.read_text(encoding="utf-8")
            assert "Enum.ScaleType.Slice" in text
            assert "Enum.ScaleType.Fit" in text
            expected_resample = "Enum.ResamplerMode.Pixelated" if style == "pixel" else "Enum.ResamplerMode.Default"
            assert expected_resample in text
            for kind, entry in res["pieces"].items():
                assert (out / entry["filename"]).is_file(), kind
                assert max(entry["size"]) <= 1024
                assert entry["audit"]["passed"] is True


def test_nine_slice_quality_gate_catches_busy_interior_and_oversize_corners():
    # Noisy textured center must fail uniform interior gate
    arr = np.random.default_rng(42).integers(0, 255, size=(128, 256, 4), dtype=np.uint8)
    arr[:, :, 3] = 255
    noisy_im = Image.fromarray(arr, "RGBA")
    audit_noisy = ukf.audit_nine_slice_plate(noisy_im, [20, 20, 236, 108], scale_type="Slice")
    assert not audit_noisy["passed"]
    assert any("textured/busy" in msg for msg in audit_noisy["issues"])

    # Clean dark solid interior with huge 40% borders on each side fails corner-crush gate
    clean = np.zeros((100, 200, 4), dtype=np.uint8)
    clean[:, :, :3] = (20, 24, 38)
    clean[:, :, 3] = 255
    big_corners_im = Image.fromarray(clean, "RGBA")
    audit_crushed = ukf.audit_nine_slice_plate(big_corners_im, [72, 16, 128, 84], scale_type="Slice")
    assert not audit_crushed["passed"]
    assert any("too thick" in msg or "too small" in msg for msg in audit_crushed["issues"])
