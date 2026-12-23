"""Procedural 30fps pose animation for R6 blocky characters."""

from __future__ import annotations

import math


def apply_pose(rig: dict, pose: str, t: float) -> None:
    """Apply smooth procedural 30fps pose animation to an R6 rig."""
    hips, torso, head = rig["hips"], rig["torso"], rig["head"]
    al, ar, ll, lr = rig["arms"]["l"], rig["arms"]["r"], rig["legs"]["l"], rig["legs"]["r"]
    breathe = math.sin(t * 2.6) * 0.02
    hips.location = (0.0, 0.0, 0.74 + breathe * 0.5)
    hips.rotation_euler = (0.0, 0.0, 0.0)
    torso.rotation_euler = (breathe, 0.0, 0.0)
    head.rotation_euler = (breathe * 0.5, 0.0, 0.0)
    al.rotation_euler = (0.06, 0.0, 0.06)
    ar.rotation_euler = (0.06, 0.0, -0.06)
    ll.rotation_euler = (0.0, 0.0, 0.0)
    lr.rotation_euler = (0.0, 0.0, 0.0)

    if pose == "walk":
        sw = math.sin(t * 7.0) * 0.55
        ll.rotation_euler = (sw, 0, 0)
        lr.rotation_euler = (-sw, 0, 0)
        al.rotation_euler = (-sw * 0.75, 0, 0.05)
        ar.rotation_euler = (sw * 0.75, 0, -0.05)
        hips.location.z = 0.74 + abs(math.cos(t * 7.0)) * 0.05
    elif pose == "run":
        sw = math.sin(t * 11.5) * 0.85
        ll.rotation_euler = (sw, 0, 0)
        lr.rotation_euler = (-sw, 0, 0)
        al.rotation_euler = (-sw * 0.9, 0, 0.08)
        ar.rotation_euler = (sw * 0.9, 0, -0.08)
        torso.rotation_euler.x = 0.22
        hips.location.z = 0.76 + abs(math.cos(t * 11.5)) * 0.10
    elif pose == "kneel":
        hips.location.z = 0.44
        ll.rotation_euler = (-1.1, 0, 0)
        lr.rotation_euler = (0.9, 0, 0)
    elif pose in ("sit", "slump"):
        hips.location.z = 0.34
        ll.rotation_euler = (-1.45, 0, -0.10)
        lr.rotation_euler = (-1.45, 0, 0.10)
        if pose == "slump":
            torso.rotation_euler = (0.34, 0.0, 0.0)
            head.rotation_euler = (0.30, 0.0, 0.08)
            al.rotation_euler = (-0.35, 0.0, 0.22)
            ar.rotation_euler = (-0.35, 0.0, -0.22)
    elif pose == "sleep":
        hips.location.z = 0.26
        hips.rotation_euler = (-math.pi / 2 + 0.04, 0.0, 0.0)
        al.rotation_euler = (0.15, 0.0, 0.20)
        ar.rotation_euler = (0.15, 0.0, -0.20)
    elif pose == "shiver":
        jit = math.sin(t * 36.0) * 0.03
        hips.location.x = jit
        al.rotation_euler = (-0.85, 0.0, -0.35)
        ar.rotation_euler = (-0.85, 0.0, 0.35)
        head.rotation_euler = (0.18, 0.0, jit * 2.5)
    elif pose == "reach":
        ar.rotation_euler = (-1.35 + math.sin(t * 3.0) * 0.06, 0.0, -0.05)
        head.rotation_euler = (-0.22, 0.0, 0.0)
    elif pose == "hold":
        al.rotation_euler = (-0.95, 0.0, -0.28)
        ar.rotation_euler = (-0.95, 0.0, 0.28)
    elif pose == "lift":
        al.rotation_euler = (-2.35 + math.sin(t * 2.4) * 0.05, 0.0, -0.10)
        ar.rotation_euler = (-2.35 + math.sin(t * 2.4) * 0.05, 0.0, 0.10)
        head.rotation_euler = (-0.32, 0.0, 0.0)
    elif pose == "pour":
        al.rotation_euler = (-1.20, 0.0, -0.22)
        ar.rotation_euler = (-1.45, 0.35, 0.28)
        torso.rotation_euler = (0.18, 0.0, 0.0)
    elif pose == "cheer":
        wave = math.sin(t * 8.0) * 0.18
        al.rotation_euler = (-2.55 + wave, 0.0, 0.28)
        ar.rotation_euler = (-2.55 - wave, 0.0, -0.28)
        hips.location.z = 0.74 + abs(math.sin(t * 6.0)) * 0.10
    elif pose == "point":
        ar.rotation_euler = (-1.45, 0.0, -0.12)
        head.rotation_euler = (-0.08, 0.0, -0.15)
    elif pose == "look_up":
        head.rotation_euler = (-0.48, 0.0, 0.0)
        torso.rotation_euler = (-0.10, 0.0, 0.0)

    if rig["flame"]:
        f = rig["flame"]
        flick = 0.90 + 0.14 * math.sin(t * 14.0) + 0.08 * math.cos(t * 23.0)
        s = f["base_scale"] * flick
        f["root"].scale = (s, s, s * (1.0 + 0.08 * math.sin(t * 19.0)))
        f["light"].energy = f["base_energy"] * flick
