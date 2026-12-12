#!/usr/bin/env python3
"""Smoke tests for voxel_grade objective measures (no vision calls, no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import voxel_grade as vg  # noqa: E402

try:
    from PIL import Image
except ImportError:
    Image = None


def test_panel_crops_compare_views():
    if Image is None:
        return
    compare = vg.EXAMPLE_DIR / "ember-warden/compare_views.png"
    panels = vg.panel_crops(Image.open(compare))
    assert len(panels) == 6, f"expected 6 panels, got {len(panels)}"


def test_objective_measures_shape():
    if Image is None:
        return
    folder = vg.EXAMPLE_DIR / "ember-warden"
    _, model_panels = vg.find_panels_for(folder)
    assert model_panels, "no model panels found for ember-warden"
    measures, score, _flags = vg.objective_measures(
        model_panels[0], model_panels[1] if len(model_panels) > 1 else None, vg.folder_measures(folder)
    )
    for key in ("colours_significant", "speckle_frac", "depth_ratio_torso_band", "head_height_ratio_est"):
        assert key in measures, f"missing measure {key}"
    assert 0.0 <= score <= 10.0


def test_objective_only_never_ships():
    if Image is None:
        return
    r = vg.grade_one(vg.EXAMPLE_DIR / "glowcap", None, None, "model", False, "unused")
    assert r["verdict"] in ("ITERATE", "SLOP")
    assert r["vision"] is None


if __name__ == "__main__":
    test_panel_crops_compare_views()
    test_objective_measures_shape()
    test_objective_only_never_ships()
    print("ok")
