"""Headless Blender entrypoint: builds one acted shot and renders 30fps PNGs or 3 look keyframes."""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

# Ensure sibling modules are importable when invoked via `blender -b --python render.py -- job.json`.
HERE = Path(__file__).resolve().parent
if str(HERE.parent.parent.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent.parent.parent))

from openro.video.blender_render import rig, sets, styles  # noqa: E402


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _camera_pose(cam_spec, target: Vector, t: float, total: float, side_deg: float) -> tuple[Vector, Vector]:
    if isinstance(cam_spec, str):
        shot_name, height, moves = cam_spec or "full", "eye", "in"
    else:
        shot_name = cam_spec.get("shot", "full")
        height = cam_spec.get("height", "eye")
        moves = cam_spec.get("moves", "in")

    dist_map = {
        "wide": 8.4,
        "full": 5.3,
        "half": 4.0,
        "close": 3.35,
        "window_low": 4.2,
        "low_hero": 4.1,
        "over_shoulder": 3.3,
        "shelf_low": 2.65,
    }
    z_map = {
        "wide": 2.4,
        "full": 1.68,
        "half": 1.62,
        "close": target.z - 0.18,
        "window_low": 0.82,
        "low_hero": 0.62,
        "over_shoulder": 1.80,
        "shelf_low": 2.45,
    }
    dist = dist_map.get(shot_name, 5.4)
    cam_z = z_map.get(shot_name, 1.68)
    if height == "low":
        cam_z = min(cam_z, 0.82)
    elif height == "high":
        cam_z += 1.6
    elif height == "top":
        cam_z += 3.6

    u = t / max(total, 0.001)
    ease = u * u * (3.0 - 2.0 * u)
    ang = math.radians(side_deg)
    if moves == "in":
        dist *= (1.0 - 0.12 * ease)
    elif moves == "out":
        dist *= (0.90 + 0.14 * ease)
    elif moves == "around":
        ang += (ease - 0.5) * 0.52
    elif moves == "slide":
        target = target + Vector(((ease - 0.5) * 0.9, 0.0, 0.0))
    elif moves == "up":
        cam_z += ease * 0.85
    shake = Vector((0, 0, 0))
    if moves == "shake":
        shake = Vector((math.sin(t * 41.0) * 0.06, 0.0, math.cos(t * 37.0) * 0.05))

    # For close-ups, shift aim slightly lower so the face sits above lower-third captions.
    look_offset = Vector((0.0, 0.0, -0.34)) if shot_name == "close" else Vector((0.0, 0.0, 0.0))
    pos = target + Vector((math.sin(ang) * dist, -math.cos(ang) * dist, cam_z - target.z)) + shake
    look_at = target + look_offset + shake * 0.5
    return pos, look_at


def _aim(cam: bpy.types.Object, pos: Vector, target: Vector) -> None:
    cam.location = pos
    direction = target - pos
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _render_job(job: dict) -> None:
    _clear_scene()
    scene = bpy.context.scene
    style_name = job.get("style", "storybook-knit")
    width, height = int(job.get("width", 720)), int(job.get("height", 1280))
    samples = int(job.get("samples", 8))
    styles.configure_scene(scene, style_name, width, height, samples)

    sc = job.get("scene", {})
    env = sc.get("in", "street")
    mood = sc.get("light", "sunny")
    outline_mat = styles.make_outline_mat()
    sets.build_set(env, mood, style_name, outline_mat)

    cast_spec = job.get("cast", {})
    out_dir = Path(job["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    total = float(job.get("seconds", 1.5))
    frames = int(job.get("frames", max(1, round(total * 30))))

    with tempfile.TemporaryDirectory() as tex_tmp:
        tex_dir = Path(tex_tmp)
        actors = []
        for idx, who in enumerate(sc.get("who", [])):
            cid = who["is"]
            r = rig.build_character(
                f"{cid}_{idx}",
                cast_spec.get(cid, {}),
                style_name,
                outline_mat,
                tex_dir,
                emotion=who.get("face", "neutral"),
                talks=bool(who.get("talks", False)),
            )
            at = who.get("at", [0.0, 0.0])
            to = who.get("to")
            r["root"].location = (float(at[0]), float(at[1]), float(who.get("up", 0.0)))
            actors.append({"id": cid, "rig": r, "at": at, "to": to, "does": who.get("does", "stand"),
                           "up": float(who.get("up", 0.0)), "faces": who.get("faces")})

        props = {}
        for p in sc.get("things", []):
            obj = sets.add_prop(p, style_name, outline_mat)
            if obj is not None:
                props[p.get("name") or p.get("is", "prop")] = (obj, p)

        # Camera setup
        cam_spec = sc.get("camera", {})
        cam_data = bpy.data.cameras.new("StoryCam")
        cam_data.lens = 38.0 if (isinstance(cam_spec, dict) and cam_spec.get("shot") in ("close", "half")) else 32.0
        cam_data.clip_end = 120.0
        cam = bpy.data.objects.new("StoryCam", cam_data)
        bpy.context.collection.objects.link(cam)
        scene.camera = cam

        def update_at(t: float) -> None:
            u = max(0.0, min(1.0, t / max(total, 0.001)))
            for a in actors:
                if a["to"]:
                    x = a["at"][0] + (a["to"][0] - a["at"][0]) * u
                    y = a["at"][1] + (a["to"][1] - a["at"][1]) * u
                    a["rig"]["root"].location = (x, y, a["up"])
                    ang = math.atan2(a["to"][0] - a["at"][0], -(a["to"][1] - a["at"][1]))
                    a["rig"]["root"].rotation_euler = (0.0, 0.0, ang)
                rig.apply_pose(a["rig"], a["does"], t)

            # Determine camera focus target
            shot_name = cam_spec.get("shot", "full") if isinstance(cam_spec, dict) else (cam_spec or "full")
            aim_h = 1.80 if shot_name == "close" else 1.38
            target = Vector((0.0, 0.0, aim_h))
            on = cam_spec.get("on") if isinstance(cam_spec, dict) else None
            if isinstance(on, list) and on:
                pts = []
                for nm in on:
                    for a in actors:
                        if a["id"] == nm:
                            pts.append(a["rig"]["root"].location + Vector((0.0, 0.0, aim_h * a["rig"]["scale"])))
                    if nm in props:
                        pts.append(props[nm][0].location + Vector((0.0, 0.0, 0.45)))
                if pts:
                    target = sum(pts, Vector((0, 0, 0))) / len(pts)
            elif actors:
                a0 = actors[0]
                target = a0["rig"]["root"].location + Vector((0.0, 0.0, aim_h * a0["rig"]["scale"]))
            elif props:
                p0 = next(iter(props.values()))[0]
                target = p0.location + Vector((0.0, 0.0, 0.65))

            side_deg = float(cam_spec.get("from", 0.0)) if isinstance(cam_spec, dict) else 0.0
            pos, look_at = _camera_pose(cam_spec, target, t, total, side_deg)
            _aim(cam, pos, look_at)

        if job.get("mode") == "look":
            pts = job.get("look_points", [0.08, 0.5, 0.92])
            for idx, part in enumerate(pts):
                update_at(part * total)
                scene.render.filepath = str(out_dir / f"look-{idx:02}.png")
                bpy.ops.render.render(write_still=True)
        else:
            for f in range(frames):
                update_at(f / 30.0)
                scene.render.filepath = str(out_dir / f"{f:05d}.png")
                bpy.ops.render.render(write_still=True)


def main() -> None:
    argv = sys.argv
    job_file = Path(argv[argv.index("--") + 1])
    job = json.loads(job_file.read_text(encoding="utf-8"))
    _render_job(job)


if __name__ == "__main__":
    main()
