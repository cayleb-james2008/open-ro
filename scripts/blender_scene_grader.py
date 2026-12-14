#!/usr/bin/env python3
"""Headless Blender 5.x multi-angle studio renderer & geometry grader (Open-Ro).

Grades `.obj` meshes (single files, directories, or JSON manifests) for:
  - Watertight manifold topology (`non_manifold_edges == 0`, `boundary_edges == 0`)
  - Triangle budget (`tris <= --max-tris`, default 8,000)
  - Bounding-box dimensions & aspect/proportion sanity

When rendering is enabled (default), launches `/usr/bin/blender -b --factory-startup`
with CPU `CYCLES`, 3-point studio lighting, and a shadow-catching ground plane to produce:
  - Per-asset 4-angle labeled contact sheets (`FRONT`, `3/4 HERO`, `SIDE`, `TOP`)
  - Optional multi-asset studio diorama overview (`--diorama out.png`)

Usage (from normal Python or directly via Blender):
  python3 scripts/blender_scene_grader.py grade --inputs asset.obj --out-dir out/ --json
  python3 scripts/blender_scene_grader.py grade --inputs dir_of_objs/ --out-dir out/ --diorama out/diorama.png --json report.json
  python3 scripts/blender_scene_grader.py grade --manifest assets.json --out-dir out/ --metrics-only --json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_BLENDER_BIN = "/usr/bin/blender"
DEFAULT_MAX_TRIS = 8000
DEFAULT_SAMPLES = 16
DEFAULT_TILE_SIZE = 384
DEFAULT_TIMEOUT_SEC = 180
MAX_ASPECT_RATIO = 40.0


def _in_blender() -> bool:
    try:
        import bpy  # type: ignore  # noqa: F401

        return True
    except ImportError:
        return False


def _load_font(size: int = 14, bold: bool = False):
    from PIL import ImageFont

    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def collect_obj_specs(
    inputs: list[str] | None,
    manifest: str | None,
    default_max_tris: int = DEFAULT_MAX_TRIS,
) -> list[dict[str, Any]]:
    """Resolve `.obj` files from CLI `--inputs` (files/dirs) and/or `--manifest` JSON."""
    specs: list[dict[str, Any]] = []
    seen: set[Path] = set()

    def _add(p: Path, name: str | None = None, max_tris: int | None = None) -> None:
        rp = p.resolve()
        if rp in seen:
            return
        if not rp.is_file():
            raise FileNotFoundError(f"OBJ asset not found: {p}")
        seen.add(rp)
        specs.append(
            {
                "name": (name or rp.stem).strip(),
                "path": str(rp),
                "max_tris": int(max_tris) if max_tris is not None else int(default_max_tris),
            }
        )

    for raw in inputs or []:
        p = Path(raw)
        if p.is_dir():
            for obj_fp in sorted(p.rglob("*.obj")):
                _add(obj_fp)
        else:
            _add(p)

    if manifest:
        mp = Path(manifest)
        if not mp.is_file():
            raise FileNotFoundError(f"manifest not found: {mp}")
        data = json.loads(mp.read_text(encoding="utf-8"))
        entries = data.get("assets", data) if isinstance(data, dict) else data
        if not isinstance(entries, list):
            raise ValueError("manifest JSON must be a list or an object containing an 'assets' list")
        base_dir = mp.parent
        for item in entries:
            if isinstance(item, str):
                fp = Path(item)
                if not fp.is_absolute():
                    fp = base_dir / fp
                _add(fp)
            elif isinstance(item, dict) and item.get("path"):
                fp = Path(str(item["path"]))
                if not fp.is_absolute():
                    fp = base_dir / fp
                _add(fp, name=item.get("name"), max_tris=item.get("max_tris"))
            else:
                raise ValueError(f"unsupported manifest entry: {item!r}")

    if not specs:
        raise ValueError("no .obj inputs found (pass --inputs or --manifest)")
    return specs


def inspect_obj_geometry(obj_path: Path) -> dict[str, Any]:
    """Parse an `.obj` file directly in Python to compute exact topology & bounding metrics."""
    verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    tri_count = 0

    for raw_line in obj_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("v "):
            parts = line.split()
            if len(parts) >= 4:
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif line.startswith("f "):
            tokens = line.split()[1:]
            idx_list: list[int] = []
            for tok in tokens:
                v_str = tok.split("/")[0]
                if not v_str:
                    continue
                vi = int(v_str)
                vi = (vi - 1) if vi > 0 else (len(verts) + vi)
                idx_list.append(vi)
            if len(idx_list) >= 3:
                faces.append(idx_list)
                tri_count += len(idx_list) - 2

    edge_counts: Counter[tuple[int, int]] = Counter()
    for face in faces:
        n = len(face)
        for i in range(n):
            a, b = face[i], face[(i + 1) % n]
            if a == b:
                continue
            edge = (a, b) if a < b else (b, a)
            edge_counts[edge] += 1

    boundary_edges = sum(1 for c in edge_counts.values() if c == 1)
    non_manifold_edges = sum(1 for c in edge_counts.values() if c > 2)

    if verts:
        xs = [v[0] for v in verts]
        ys = [v[1] for v in verts]
        zs = [v[2] for v in verts]
        # OBJ standard convention is Y-up (W=X, H=Y, D=Z); report Blender-imported Z-up equivalents cleanly too
        bmin = [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)]
        bmax = [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)]
        dx = max(xs) - min(xs)
        dy = max(ys) - min(ys)
        dz = max(zs) - min(zs)
    else:
        bmin = [0.0, 0.0, 0.0]
        bmax = [0.0, 0.0, 0.0]
        dx = dy = dz = 0.0

    dims_nonzero = [d for d in (dx, dy, dz) if d > 1e-6]
    max_dim = max(dx, dy, dz)
    min_dim = min(dims_nonzero) if dims_nonzero else 0.0
    max_aspect = (max_dim / min_dim) if min_dim > 1e-6 else float("inf")
    aspect_wh = round(dx / dy, 3) if dy > 1e-6 else 0.0
    aspect_wd = round(dx / dz, 3) if dz > 1e-6 else 0.0

    return {
        "verts": len(verts),
        "faces": len(faces),
        "tris": tri_count,
        "non_manifold_edges": non_manifold_edges,
        "boundary_edges": boundary_edges,
        "watertight": bool(tri_count > 0 and non_manifold_edges == 0 and boundary_edges == 0),
        "bbox_min": bmin,
        "bbox_max": bmax,
        "size_xyz": [round(dx, 4), round(dy, 4), round(dz, 4)],
        "max_dim": round(max_dim, 4),
        "aspect_wh": aspect_wh,
        "aspect_wd": aspect_wd,
        "max_aspect_ratio": round(max_aspect, 3) if math.isfinite(max_aspect) else None,
    }


def evaluate_geometry_report(
    spec: dict[str, Any],
    metrics: dict[str, Any],
    *,
    require_watertight: bool = True,
    max_aspect_ratio: float = MAX_ASPECT_RATIO,
) -> dict[str, Any]:
    """Apply quality gates (manifold/watertight, tri budget, aspect sanity) to mesh metrics."""
    max_tris = int(spec.get("max_tris", DEFAULT_MAX_TRIS))
    non_empty = metrics["tris"] > 0 and metrics["verts"] >= 3
    within_budget = metrics["tris"] <= max_tris
    watertight = bool(metrics["watertight"])
    ratio = metrics.get("max_aspect_ratio")
    non_degenerate_aspect = bool(non_empty and ratio is not None and ratio <= max_aspect_ratio)

    failures: list[str] = []
    if not non_empty:
        failures.append("EMPTY_MESH")
    if not within_budget:
        failures.append(f"OVER_TRI_BUDGET({metrics['tris']}>{max_tris})")
    if require_watertight and not watertight:
        failures.append(f"NOT_WATERTIGHT(nm={metrics['non_manifold_edges']},bd={metrics['boundary_edges']})")
    if not non_degenerate_aspect:
        failures.append(f"DEGENERATE_ASPECT({ratio})")

    return {
        "name": spec["name"],
        "path": spec["path"],
        "tri_budget": max_tris,
        **metrics,
        "checks": {
            "non_empty": non_empty,
            "within_budget": within_budget,
            "watertight": watertight,
            "non_degenerate_aspect": non_degenerate_aspect,
        },
        "failures": failures,
        "ok": len(failures) == 0,
    }


def stitch_four_angle_sheet(
    angle_images: list[tuple[str, Path]],
    report: dict[str, Any],
    out_png: Path,
    tile_size: int = DEFAULT_TILE_SIZE,
) -> Path:
    """Stitch 4 rendered studio angles (`FRONT`, `3/4 HERO`, `SIDE`, `TOP`) into a labeled 2x2 PNG."""
    from PIL import Image, ImageDraw

    pad = 14
    gap = 10
    header_h = 44
    footer_h = 48
    sheet_w = pad * 2 + tile_size * 2 + gap
    sheet_h = header_h + pad + tile_size * 2 + gap + footer_h + pad

    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 22, 32))
    draw = ImageDraw.Draw(sheet)
    title_font = _load_font(16, bold=True)
    badge_font = _load_font(12, bold=True)
    meta_font = _load_font(12, bold=False)

    status_ok = bool(report.get("ok"))
    accent = (62, 210, 126) if status_ok else (238, 72, 72)
    status_txt = "PASS" if status_ok else "FAIL"

    draw.rectangle((0, 0, sheet_w, header_h), fill=(26, 32, 46))
    draw.text((pad, 12), f"Blender Scene Grader | {report['name']}", fill=(244, 248, 255), font=title_font)
    badge_w = 72
    draw.rounded_rectangle(
        (sheet_w - pad - badge_w, 9, sheet_w - pad, header_h - 9),
        radius=5,
        fill=accent,
    )
    draw.text((sheet_w - pad - badge_w + 17, 15), status_txt, fill=(14, 18, 24), font=badge_font)

    for idx, (label, fp) in enumerate(angle_images[:4]):
        r, c = divmod(idx, 2)
        x0 = pad + c * (tile_size + gap)
        y0 = header_h + pad + r * (tile_size + gap)
        with Image.open(fp) as im:
            tile = im.convert("RGB").resize((tile_size, tile_size), Image.LANCZOS)
        sheet.paste(tile, (x0, y0))
        draw.rectangle((x0, y0, x0 + tile_size - 1, y0 + tile_size - 1), outline=(56, 68, 92), width=2)
        draw.rounded_rectangle((x0 + 8, y0 + 8, x0 + 108, y0 + 30), radius=4, fill=(16, 20, 30))
        draw.text((x0 + 14, y0 + 12), label, fill=(242, 246, 255), font=badge_font)

    fy = header_h + pad + tile_size * 2 + gap + 10
    sx, sy, sz = report["size_xyz"]
    line1 = (
        f"Tris: {report['tris']}/{report['tri_budget']}  |  "
        f"nm={report['non_manifold_edges']} bd={report['boundary_edges']}  |  "
        f"Size: {sx:.2f} x {sy:.2f} x {sz:.2f}  |  W/H={report['aspect_wh']:.2f}"
    )
    draw.text((pad, fy), line1, fill=(228, 234, 246), font=meta_font)
    if report.get("failures"):
        draw.text((pad, fy + 20), "Failures: " + ", ".join(report["failures"]), fill=(255, 130, 130), font=badge_font)
    else:
        draw.text((pad, fy + 20), "All topology, triangle budget, and aspect checks passed.", fill=(120, 232, 168), font=meta_font)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png, format="PNG")
    return out_png


def _blender_clear_scene() -> None:
    import bpy  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)


def _blender_setup_studio(samples: int = DEFAULT_SAMPLES, res_x: int = 384, res_y: int = 384) -> None:
    import bpy  # type: ignore

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = max(4, int(samples))
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.render.resolution_x = int(res_x)
    sc.render.resolution_y = int(res_y)
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("StudioWorld")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.48, 0.56, 0.66, 1.0)
        bg.inputs["Strength"].default_value = 0.35


def _blender_add_studio_lights_and_ground(center, radius: float, ground_z: float) -> None:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    sc = bpy.context.scene
    r = max(1.0, float(radius))
    c = Vector(center)

    # Shadow-catching mid-slate studio floor so silhouettes and ground shadows pop cleanly
    bpy.ops.mesh.primitive_plane_add(size=r * 14.0, location=(c.x, c.y, ground_z))
    floor = bpy.context.active_object
    floor.name = "StudioGround"
    fmat = bpy.data.materials.new("StudioGroundMat")
    fmat.use_nodes = True
    bsdf = fmat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.28, 0.32, 0.38, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.92
    floor.data.materials.append(fmat)

    def _aim(obj, target_vec) -> None:
        direction = target_vec - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    # 1. Warm Key Sun (crisp soft ground shadows)
    key_data = bpy.data.lights.new("KeySun", type="SUN")
    key_data.energy = 2.0
    key_data.color = (1.0, 0.95, 0.86)
    key_data.angle = math.radians(5.0)
    key_obj = bpy.data.objects.new("KeySun", key_data)
    sc.collection.objects.link(key_obj)
    key_obj.location = (c.x + r * 3.0, c.y - r * 3.2, ground_z + r * 4.5)
    _aim(key_obj, c)

    # 2. Cool Fill Area Light
    fill_data = bpy.data.lights.new("FillArea", type="AREA")
    fill_data.energy = 14.0 * (r * r) * 0.25
    fill_data.color = (0.72, 0.84, 1.0)
    fill_data.size = r * 2.4
    fill_obj = bpy.data.objects.new("FillArea", fill_data)
    sc.collection.objects.link(fill_obj)
    fill_obj.location = (c.x - r * 3.4, c.y - r * 2.0, ground_z + r * 2.2)
    _aim(fill_obj, c)

    # 3. Crisp Rim Area Light
    rim_data = bpy.data.lights.new("RimArea", type="AREA")
    rim_data.energy = 20.0 * (r * r) * 0.25
    rim_data.color = (0.95, 0.98, 1.0)
    rim_data.size = r * 1.8
    rim_obj = bpy.data.objects.new("RimArea", rim_data)
    sc.collection.objects.link(rim_obj)
    rim_obj.location = (c.x - r * 1.4, c.y + r * 3.6, ground_z + r * 2.8)
    _aim(rim_obj, c)


def _blender_import_obj(obj_path: Path) -> list[Any]:
    import bpy  # type: ignore

    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(obj_path))
    imported = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]

    # Assign warm studio clay fallback if an OBJ has no material
    clay_mat = None
    for obj in imported:
        if not obj.data.materials:
            if clay_mat is None:
                clay_mat = bpy.data.materials.new("StudioClayFallback")
                clay_mat.use_nodes = True
                bsdf = clay_mat.node_tree.nodes.get("Principled BSDF")
                if bsdf:
                    bsdf.inputs["Base Color"].default_value = (0.74, 0.68, 0.60, 1.0)
                    bsdf.inputs["Roughness"].default_value = 0.72
            obj.data.materials.append(clay_mat)
    return imported


def _blender_world_bounds(objs: list[Any]):
    from mathutils import Vector  # type: ignore

    xs, ys, zs = [], [], []
    for obj in objs:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            xs.append(wc.x)
            ys.append(wc.y)
            zs.append(wc.z)
    if not xs:
        return Vector((0, 0, 0)), Vector((0, 0, 0)), Vector((0, 0, 0)), 1.0
    bmin = Vector((min(xs), min(ys), min(zs)))
    bmax = Vector((max(xs), max(ys), max(zs)))
    center = (bmin + bmax) * 0.5
    radius = max(0.5, (bmax - bmin).length * 0.5)
    return bmin, bmax, center, radius


def _blender_bmesh_topology(objs: list[Any]) -> tuple[int, int, int]:
    import bmesh  # type: ignore

    tris = 0
    nm = 0
    bd = 0
    for obj in objs:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.edges.ensure_lookup_table()
        for e in bm.edges:
            lc = len(e.link_faces)
            if lc == 1:
                bd += 1
            elif lc > 2:
                nm += 1
        tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
        bm.free()
    return tris, nm, bd


def _blender_render_asset_angles(
    spec: dict[str, Any],
    report: dict[str, Any],
    angles_dir: Path,
    *,
    samples: int,
    tile_size: int,
) -> list[tuple[str, str]]:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    _blender_clear_scene()
    _blender_setup_studio(samples=samples, res_x=tile_size, res_y=tile_size)
    objs = _blender_import_obj(Path(spec["path"]))

    # Ground asset cleanly on Z=0 and center XY at origin
    bmin, bmax, center, radius = _blender_world_bounds(objs)
    shift = Vector((-center.x, -center.y, -bmin.z))
    for o in objs:
        o.location += shift
    bpy.context.view_layer.update()

    # Cross-check Blender bmesh topology against pure-Python parser
    bm_tris, bm_nm, bm_bd = _blender_bmesh_topology(objs)
    report["blender_bmesh"] = {"tris": bm_tris, "non_manifold_edges": bm_nm, "boundary_edges": bm_bd}

    bmin, bmax, center, radius = _blender_world_bounds(objs)
    _blender_add_studio_lights_and_ground(center, radius, ground_z=0.0)

    cam_data = bpy.data.cameras.new("GraderCam")
    cam_data.lens = 50.0
    cam_obj = bpy.data.objects.new("GraderCam", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    dist = radius * 3.15
    views = [
        ("FRONT", Vector((0.0, -dist, center.z + radius * 0.12))),
        ("3/4 HERO", Vector((dist * 0.72, -dist * 0.72, center.z + radius * 0.55))),
        ("SIDE", Vector((dist, 0.0, center.z + radius * 0.12))),
        ("TOP", Vector((0.0, -dist * 0.16, center.z + dist * 1.05))),
    ]

    angles_dir.mkdir(parents=True, exist_ok=True)
    angle_files: list[tuple[str, str]] = []
    for idx, (label, loc) in enumerate(views):
        cam_obj.location = loc
        direction = center - loc
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        fp = angles_dir / f"{spec['name']}_angle_{idx}.png"
        bpy.context.scene.render.filepath = str(fp)
        bpy.ops.render.render(write_still=True)
        angle_files.append((label, str(fp)))
    return angle_files


def _stamp_diorama_header(out_png: Path, asset_count: int) -> Path:
    from PIL import Image, ImageDraw

    with Image.open(out_png) as im:
        rgb = im.convert("RGB")
        draw = ImageDraw.Draw(rgb)
        font = _load_font(16, bold=True)
        draw.rectangle((0, 0, rgb.width, 36), fill=(18, 22, 32))
        draw.text((14, 9), f"Open-Ro Blender Studio Diorama ({asset_count} assets)", fill=(242, 246, 255), font=font)
        rgb.save(out_png, format="PNG")
    return out_png


def _blender_render_diorama(
    specs: list[dict[str, Any]],
    out_png: Path,
    *,
    samples: int,
) -> Path:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    _blender_clear_scene()
    _blender_setup_studio(samples=samples, res_x=1280, res_y=720)

    cols = max(1, math.ceil(math.sqrt(len(specs))))
    imported_groups: list[tuple[list[Any], float, float, float]] = []
    max_span = 1.0

    for spec in specs:
        objs = _blender_import_obj(Path(spec["path"]))
        bmin, bmax, center, _ = _blender_world_bounds(objs)
        w = max(0.5, bmax.x - bmin.x)
        d = max(0.5, bmax.y - bmin.y)
        h = max(0.5, bmax.z - bmin.z)
        max_span = max(max_span, w, d)
        shift = Vector((-center.x, -center.y, -bmin.z))
        for o in objs:
            o.location += shift
        imported_groups.append((objs, w, d, h))

    cell = max_span * 1.45
    all_objs: list[Any] = []
    for idx, (objs, _w, _d, _h) in enumerate(imported_groups):
        r, c = divmod(idx, cols)
        offset = Vector((c * cell, r * cell, 0.0))
        for o in objs:
            o.location += offset
            all_objs.append(o)

    bpy.context.view_layer.update()
    bmin, bmax, center, radius = _blender_world_bounds(all_objs)
    _blender_add_studio_lights_and_ground(center, radius, ground_z=0.0)

    cam_data = bpy.data.cameras.new("DioramaCam")
    cam_data.lens = 42.0
    cam_obj = bpy.data.objects.new("DioramaCam", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    dist = radius * 2.85
    cam_loc = Vector((center.x + dist * 0.68, center.y - dist * 0.78, center.z + dist * 0.56))
    cam_obj.location = cam_loc
    cam_obj.rotation_euler = (center - cam_loc).to_track_quat("-Z", "Y").to_euler()

    out_png.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    return out_png


def run_grade(
    specs: list[dict[str, Any]],
    out_dir: Path,
    *,
    require_watertight: bool = True,
    metrics_only: bool = False,
    samples: int = DEFAULT_SAMPLES,
    tile_size: int = DEFAULT_TILE_SIZE,
    diorama_path: Path | None = None,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
    raw_angles_dir: Path | None = None,
) -> dict[str, Any]:
    """Grade all `.obj` specs and optionally render 4-angle sheets + diorama via headless Blender."""
    out_dir.mkdir(parents=True, exist_ok=True)

    if not metrics_only and not _in_blender():
        # Render raw angles & diorama cleanly inside headless Blender (zero PIL dependency inside Blender),
        # then stitch labeled sheets + diorama header back in host Python with Pillow.
        resolved_blender = shutil.which(blender_bin) or blender_bin
        if not Path(resolved_blender).is_file():
            raise FileNotFoundError(f"Blender binary not found: {blender_bin}")
        with tempfile.TemporaryDirectory(prefix="bsg_run_") as td:
            td_path = Path(td)
            man_path = td_path / "manifest.json"
            rep_path = td_path / "blender_report.json"
            angles_tmp = td_path / "angles"
            man_path.write_text(json.dumps({"assets": specs}, indent=2), encoding="utf-8")
            cmd = [
                str(resolved_blender),
                "-b",
                "--factory-startup",
                "--python",
                str(Path(__file__).resolve()),
                "--",
                "grade",
                "--manifest",
                str(man_path),
                "--out-dir",
                str(out_dir.resolve()),
                "--raw-angles-dir",
                str(angles_tmp),
                "--samples",
                str(samples),
                "--tile-size",
                str(tile_size),
                "--json",
                str(rep_path),
            ]
            if not require_watertight:
                cmd.append("--allow-open")
            if diorama_path is not None:
                cmd.extend(["--diorama", str(diorama_path.resolve())])

            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=max(10, int(timeout_sec)),
            )
            if not rep_path.is_file():
                raise RuntimeError(
                    f"Blender render subprocess failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}"
                )
            payload = json.loads(rep_path.read_text(encoding="utf-8"))
            for asset in payload.get("assets", []):
                raw_angles = asset.pop("_raw_angles", None)
                if raw_angles:
                    sheet_png = out_dir / f"{asset['name']}_sheet.png"
                    stitch_four_angle_sheet(
                        [(lbl, Path(fp)) for lbl, fp in raw_angles],
                        asset,
                        sheet_png,
                        tile_size=tile_size,
                    )
                    asset["sheet_png"] = str(sheet_png)
            if diorama_path is not None and diorama_path.is_file():
                _stamp_diorama_header(diorama_path, len(specs))
                payload["diorama_png"] = str(diorama_path.resolve())
            return payload

    results: list[dict[str, Any]] = []
    for spec in specs:
        metrics = inspect_obj_geometry(Path(spec["path"]))
        rep = evaluate_geometry_report(spec, metrics, require_watertight=require_watertight)
        if not metrics_only:
            target_angles = raw_angles_dir or (out_dir / "_raw_angles")
            raw_angles = _blender_render_asset_angles(
                spec, rep, target_angles, samples=samples, tile_size=tile_size
            )
            if raw_angles_dir is not None:
                rep["_raw_angles"] = raw_angles
            else:
                try:
                    sheet_png = out_dir / f"{spec['name']}_sheet.png"
                    stitch_four_angle_sheet(
                        [(lbl, Path(fp)) for lbl, fp in raw_angles], rep, sheet_png, tile_size=tile_size
                    )
                    rep["sheet_png"] = str(sheet_png)
                except ImportError:
                    rep["raw_angles"] = [fp for _, fp in raw_angles]
        results.append(rep)

    diorama_out: str | None = None
    if diorama_path is not None and not metrics_only:
        _blender_render_diorama(specs, diorama_path, samples=samples)
        if raw_angles_dir is None:
            try:
                _stamp_diorama_header(diorama_path, len(specs))
            except ImportError:
                pass
        diorama_out = str(diorama_path)

    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    return {
        "ok": failed == 0,
        "engine": "METRICS_ONLY" if metrics_only else "CYCLES_CPU",
        "asset_count": len(results),
        "passed_count": passed,
        "failed_count": failed,
        "diorama_png": diorama_out,
        "assets": results,
    }


def _emit_json(arg_json: str | None, payload: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(payload, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gr = sub.add_parser("grade", help="grade .obj topology/budgets and render 4-angle studio sheets + optional diorama")
    gr.add_argument("--inputs", nargs="+", default=None, help="one or more .obj files or directories of .obj files")
    gr.add_argument("--manifest", default=None, help="JSON manifest listing .obj paths (and optional name/max_tris)")
    gr.add_argument("--out-dir", required=True, help="directory for rendered PNG contact sheets")
    gr.add_argument("--diorama", default=None, help="optional path to render a combined studio diorama overview PNG")
    gr.add_argument("--max-tris", type=int, default=DEFAULT_MAX_TRIS, help=f"default triangle cap (default: {DEFAULT_MAX_TRIS})")
    gr.add_argument("--allow-open", action="store_true", help="do not fail on boundary/non-watertight edges")
    gr.add_argument("--metrics-only", action="store_true", help="skip Blender rendering and run fast geometry grading only")
    gr.add_argument("--samples", type=int, default=DEFAULT_SAMPLES, help=f"Cycles CPU sample count (default: {DEFAULT_SAMPLES})")
    gr.add_argument("--tile-size", type=int, default=DEFAULT_TILE_SIZE, help=f"angle tile resolution in px (default: {DEFAULT_TILE_SIZE})")
    gr.add_argument("--blender-bin", default=DEFAULT_BLENDER_BIN, help=f"Blender binary path (default: {DEFAULT_BLENDER_BIN})")
    gr.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SEC, help=f"Blender subprocess timeout sec (default: {DEFAULT_TIMEOUT_SEC})")
    gr.add_argument("--raw-angles-dir", default=None, help=argparse.SUPPRESS)
    gr.add_argument("--json", nargs="?", const="-", default=None, help="print JSON to stdout ('-') or write report path")

    return parser


def _extract_cli_argv(argv: list[str] | None) -> list[str]:
    if argv is not None:
        return argv
    raw = sys.argv[1:]
    if "--" in raw:
        return raw[raw.index("--") + 1 :]
    return raw


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(_extract_cli_argv(argv))

    try:
        specs = collect_obj_specs(args.inputs, args.manifest, default_max_tris=args.max_tris)
        payload = run_grade(
            specs,
            Path(args.out_dir),
            require_watertight=not args.allow_open,
            metrics_only=args.metrics_only,
            samples=args.samples,
            tile_size=args.tile_size,
            diorama_path=Path(args.diorama) if args.diorama else None,
            blender_bin=args.blender_bin,
            timeout_sec=args.timeout,
            raw_angles_dir=Path(args.raw_angles_dir) if args.raw_angles_dir else None,
        )
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        err = {"ok": False, "error": str(exc)}
        _emit_json(getattr(args, "json", None), err)
        if getattr(args, "json", None) != "-":
            print(f"FAIL {exc}")
        return 1

    _emit_json(args.json, payload)
    if args.json != "-":
        status = "PASS" if payload["ok"] else "FAIL"
        print(
            f"{status} graded {payload['asset_count']} asset(s) "
            f"(passed={payload['passed_count']}, failed={payload['failed_count']}, engine={payload['engine']})"
        )
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
