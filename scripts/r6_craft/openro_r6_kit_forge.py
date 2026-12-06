"""Declarative single-command Modular Tripo-3D Roblox R6 Character Kit Forge.

Replaces manual procedural BMesh blocking and local ROCm models with:
  1. Tripo 3D generation (`tripo_studio` shared Camoufox default or `tripo_api` OpenAPI v3)
     or pre-generated GLBs (`input_glb` per part)
  2. Headless Blender `openro_mesh_retopo.py` (`--preserve-pbr` or `--force-concept-bake`)
  3. `parts.json` manifest + optional `--install-kit` into `assets/r6_kits/<char_id>/`
  4. `openro_r6_character.py` canonical R6 assembly + `openro_visual_audit.py` check
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS_ROOT = (
    SCRIPT_DIR.parent / "assets"
    if (SCRIPT_DIR.parent / "assets" / "r6_reference").is_dir()
    else SCRIPT_DIR.parents[1] / "assets"
)
R6_KITS_DIR = ASSETS_ROOT / "r6_kits"
R6_BASE_REF_IMAGE = ASSETS_ROOT / "r6_reference" / "r6_base_mannequin_ref.png"
R6_REF_SCRIPT = SCRIPT_DIR / "openro_render_r6_ref.py"
CHARACTER_SCRIPT = SCRIPT_DIR / "openro_r6_character.py"
RETOPO_SCRIPT = SCRIPT_DIR / "openro_mesh_retopo.py"
AUDIT_SCRIPT = SCRIPT_DIR / "openro_visual_audit.py"

sys.path.insert(0, str(SCRIPT_DIR))
from openro_image3d_forge import (  # noqa: E402
    DEFAULT_TRIPO_MODEL,
    _emit_trace,
    _extract_trailing_json,
    tripo_generate_glb,
)

SLOT_DEFAULTS: dict[str, dict[str, Any]] = {
    "hair": {
        "kind": "hair",
        "attach_to": "Head",
        "attachment_name": "HairAttachment",
        "max_tris": 3500,
        "target_height_studs": 1.85,
        "target_size_studs": [2.05, 1.80, 1.95],
        "offset_studs": [0.0, 0.10, 0.24],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "full_outfit": {
        "kind": "garment",
        "attach_to": "Torso",
        "attachment_name": "BodyFrontAttachment",
        "max_tris": 6500,
        "target_height_studs": 3.80,
        "target_size_studs": [2.56, 1.88, 3.84],
        "offset_studs": [0.0, -0.02, -0.82],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "upper_garment": {
        "kind": "garment",
        "attach_to": "Torso",
        "attachment_name": "BodyFrontAttachment",
        "max_tris": 5600,
        "target_height_studs": 2.25,
        "target_size_studs": [2.58, 1.66, 2.25],
        "offset_studs": [0.0, -0.02, 0.06],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "lower_garment": {
        "kind": "garment",
        "attach_to": "Torso",
        "attachment_name": "WaistCenterAttachment",
        "max_tris": 4800,
        "target_height_studs": 2.35,
        "target_size_studs": [2.30, 1.48, 2.35],
        "offset_studs": [0.0, 0.0, -1.78],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "shoulder_cuff": {
        "kind": "accessory",
        "attach_to": "LeftArm",
        "attachment_name": "LeftShoulderAttachment",
        "max_tris": 2400,
        "target_height_studs": 0.70,
        "target_size_studs": [1.42, 1.42, 0.56],
        "offset_studs": [0.0, 0.0, 0.62],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": True,
        "flip_front": False,
    },
    "pauldron": {
        "kind": "accessory",
        "attach_to": "LeftArm",
        "attachment_name": "LeftShoulderAttachment",
        "max_tris": 3000,
        "target_height_studs": 1.05,
        "target_size_studs": [1.56, 1.56, 1.05],
        "offset_studs": [-0.08, 0.0, 0.66],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": True,
        "flip_front": False,
    },
    "forearm_bracer": {
        "kind": "accessory",
        "attach_to": "LeftArm",
        "attachment_name": "LeftGripAttachment",
        "max_tris": 2400,
        "target_height_studs": 0.85,
        "target_size_studs": [1.46, 1.46, 0.78],
        "offset_studs": [0.0, 0.0, -0.44],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": True,
        "flip_front": False,
    },
    "back_prop": {
        "kind": "accessory",
        "attach_to": "Torso",
        "attachment_name": "BodyBackAttachment",
        "max_tris": 3800,
        "target_height_studs": 2.40,
        "target_size_studs": [2.40, 0.75, 2.60],
        "offset_studs": [0.0, 0.68, 0.15],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "cloak": {
        "kind": "garment",
        "attach_to": "Torso",
        "attachment_name": "BodyBackAttachment",
        "max_tris": 4200,
        "target_height_studs": 3.40,
        "target_size_studs": [2.75, 1.15, 3.60],
        "offset_studs": [0.0, 0.48, -0.58],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "halo": {
        "kind": "accessory",
        "attach_to": "Torso",
        "attachment_name": "BodyBackAttachment",
        "max_tris": 3200,
        "target_height_studs": 2.40,
        "target_size_studs": [2.50, 2.50, 0.24],
        "offset_studs": [0.0, 0.06, 2.38],
        "rot_deg": [62.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "headgear": {
        "kind": "accessory",
        "attach_to": "Head",
        "attachment_name": "HatAttachment",
        "max_tris": 2600,
        "target_height_studs": 0.75,
        "target_size_studs": [1.55, 1.35, 0.62],
        "offset_studs": [0.0, -0.10, 0.56],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": False,
        "flip_front": False,
    },
    "footwear": {
        "kind": "accessory",
        "attach_to": "LeftLeg",
        "attachment_name": "LeftFootAttachment",
        "max_tris": 2400,
        "target_height_studs": 0.90,
        "target_size_studs": [1.26, 1.48, 0.92],
        "offset_studs": [0.0, -0.08, -0.58],
        "rot_deg": [0.0, 0.0, 0.0],
        "fit_mode": "direct",
        "mirror_x": True,
        "flip_front": False,
    },
}


def _resolve_part(raw_part: dict[str, Any], spec_dir: Path) -> dict[str, Any]:
    slot = str(raw_part.get("slot") or "accessory")
    if slot not in SLOT_DEFAULTS:
        raise ValueError(f"Unknown R6 slot '{slot}'; expected one of {sorted(SLOT_DEFAULTS)}")
    merged = dict(SLOT_DEFAULTS[slot])
    merged.update(raw_part)
    merged.setdefault("concept_bake", False)
    concept_raw = Path(str(merged["concept"]))
    if not concept_raw.is_absolute():
        concept_raw = (spec_dir / concept_raw).resolve()
    merged["concept"] = str(concept_raw)
    if merged.get("concept_back"):
        cb = Path(str(merged["concept_back"]))
        if not cb.is_absolute():
            cb = (spec_dir / cb).resolve()
        merged["concept_back"] = str(cb)
    if merged.get("input_glb"):
        ig = Path(str(merged["input_glb"]))
        if not ig.is_absolute():
            ig = (spec_dir / ig).resolve()
        merged["input_glb"] = str(ig)
    return merged


def forge_kit(
    spec_path: Path,
    out_dir: Path,
    *,
    provider: str = "tripo_studio",
    model: str = DEFAULT_TRIPO_MODEL,
    install_kit: bool = False,
    skip_render: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    spec_path = spec_path.resolve()
    spec_dir = spec_path.parent
    raw_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    char_id = str(raw_spec["char_id"]).strip()
    display_name = str(raw_spec.get("display_name") or char_id)
    out_dir = out_dir.resolve()
    work_dir = out_dir / "work"
    kit_dir = out_dir / "kit"
    kit_qa_dir = kit_dir / "qa"
    kit_dir.mkdir(parents=True, exist_ok=True)
    kit_qa_dir.mkdir(parents=True, exist_ok=True)

    _emit_trace(
        "plan",
        f"Tripo R6 Kit Forge: {display_name}",
        f"Preparing {len(raw_spec.get('parts', []))} modular R6 slots ({provider})",
        role="lead_architect",
        status="running",
    )

    resolved_parts = [_resolve_part(p, spec_dir) for p in raw_spec.get("parts", [])]
    retopo_summaries: dict[str, Any] = {}
    manifest_parts: list[dict[str, Any]] = []

    for part in resolved_parts:
        pid = str(part["id"])
        final_glb = kit_dir / f"{pid}.glb"
        if not part.get("skip_3d"):
            src_glb = work_dir / "tripo" / f"{pid}.glb"
            if part.get("input_glb"):
                src_glb = Path(str(part["input_glb"]))
            elif not src_glb.is_file() or force:
                _emit_trace("tool_call", f"Tripo 3D ({provider}): {pid}", "Generating wearable PBR GLB", status="running")
                tripo_generate_glb(
                    Path(part["concept"]),
                    src_glb,
                    provider=provider,
                    model=model,
                    face_limit=int(part["max_tris"]),
                )
            if not src_glb.is_file():
                raise FileNotFoundError(f"Expected input GLB for {pid} at {src_glb}")

            retopo_out = work_dir / "retopo" / pid
            retopo_out.mkdir(parents=True, exist_ok=True)
            cmd = [
                "blender",
                "--background",
                "--python-exit-code",
                "1",
                "--python",
                str(RETOPO_SCRIPT),
                "--",
                "--input-glb",
                str(src_glb),
                "--concept-png",
                str(part["concept"]),
                "--name",
                pid,
                "--kind",
                str(part["kind"]),
                "--out-dir",
                str(retopo_out),
                "--max-tris",
                str(int(part["max_tris"])),
                "--target-height-studs",
                str(float(part["target_height_studs"])),
                "--attachment",
                str(part["attachment_name"]),
                "--force-concept-bake" if part.get("concept_bake") else "--preserve-pbr",
            ]
            if part.get("concept_back"):
                cmd.extend(["--concept-back-png", str(part["concept_back"])])
            if part.get("material_profile"):
                cmd.extend(["--material-profile", str(part["material_profile"])])
            if part.get("flip_front"):
                cmd.append("--flip-front")
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Blender retopo failed for {pid}:\n{proc.stdout}\n{proc.stderr}"
                )
            retopo_summaries[pid] = _extract_trailing_json(proc.stdout)
            shutil.copy2(retopo_out / f"{pid}.glb", final_glb)
            turnaround = retopo_out / "qa" / f"{pid}_turnaround.png"
            if turnaround.is_file():
                shutil.copy2(turnaround, kit_qa_dir / f"{pid}_turnaround.png")
            _emit_trace(
                "asset",
                f"Retopo: {pid}",
                f"{retopo_summaries[pid].get('triangle_count', '?')} tris -> {final_glb.name}",
                role="world_artist",
                tool_name="blender-retopo",
                preview_image=str(kit_qa_dir / f"{pid}_turnaround.png"),
            )

        manifest_entry: dict[str, Any] = {
            "id": pid,
            "glb": f"{pid}.glb",
            "attach_to": part["attach_to"],
            "attachment_name": part["attachment_name"],
            "mirror_x": bool(part.get("mirror_x", False)),
            "fit_mode": str(part.get("fit_mode", "direct")),
            "target_size_studs": [float(v) for v in part["target_size_studs"]],
            "offset_studs": [float(v) for v in part["offset_studs"]],
            "rot_deg": [float(v) for v in part.get("rot_deg", [0.0, 0.0, 0.0])],
        }
        if part.get("material_profile"):
            manifest_entry["material_profile"] = str(part["material_profile"])
        manifest_parts.append(manifest_entry)

    face_rel: str | None = None
    if raw_spec.get("face_plate"):
        src_face = Path(str(raw_spec["face_plate"]))
        if not src_face.is_absolute():
            src_face = (spec_dir / src_face).resolve()
        if not src_face.is_file():
            raise FileNotFoundError(f"Face plate not found: {src_face}")
        face_rel = f"face_{char_id}{src_face.suffix.lower() or '.png'}"
        shutil.copy2(src_face, kit_dir / face_rel)

    parts_manifest: dict[str, Any] = {
        "preset": char_id,
        "display_name": display_name,
        "pose": str(raw_spec.get("pose") or "r6_hero_upright"),
        "render_mode": str(raw_spec.get("render_mode") or "showcase"),
        "face_plate": face_rel,
        "skin_torso": raw_spec.get("skin_torso", "#f0c8a4"),
        "skin": raw_spec.get("skin") if isinstance(raw_spec.get("skin"), str) else (
            raw_spec.get("skin_torso")
            if isinstance(raw_spec.get("skin_torso"), str)
            else "#f0c8a4"
        ),
        "pants": raw_spec.get("pants", "#1f222a"),
        "sleeve": raw_spec.get("sleeve", "#16181f"),
        "collar": raw_spec.get("collar", "#1d1f26"),
        "belt": raw_spec.get("belt", "#14161c"),
        "boot": raw_spec.get("boot", "#111318"),
        "gold": raw_spec.get("gold", "#e7ba5a"),
        "trim": raw_spec.get("trim", "#58c4ff"),
        "arm_style": raw_spec.get("arm_style", "bare_skin"),
        "leg_style": raw_spec.get("leg_style", "trousers"),
        "arm_spacing_studs": float(raw_spec.get("arm_spacing_studs", 1.44)),
        "base_part_scales": raw_spec.get("base_part_scales", {}),
        "parts": manifest_parts,
    }
    parts_json_path = kit_dir / "parts.json"
    parts_json_path.write_text(json.dumps(parts_manifest, indent=2), encoding="utf-8")

    installed_dir: Path | None = None
    if install_kit:
        installed_dir = R6_KITS_DIR / char_id
        installed_dir.mkdir(parents=True, exist_ok=True)
        for item in kit_dir.iterdir():
            if item.is_file() and item.suffix.lower() in {".glb", ".png", ".jpg", ".json"}:
                shutil.copy2(item, installed_dir / item.name)
        _emit_trace(
            "asset",
            f"Installed Kit: {char_id}",
            f"Staged {len(manifest_parts)} parts into assets/r6_kits/{char_id}",
            role="lead_architect",
            tool_name="kit-installer",
        )

    char_manifest: dict[str, Any] = {}
    audit_report: dict[str, Any] = {}
    if not skip_render:
        char_out = out_dir / "character"
        char_proc = subprocess.run(
            [
                "blender",
                "--background",
                "--python-exit-code",
                "1",
                "--python",
                str(CHARACTER_SCRIPT),
                "--",
                "--char-id",
                char_id,
                "--out-dir",
                str(char_out),
                "--grade",
                "5",
                "--parts-json",
                str(parts_json_path),
            ],
            capture_output=True,
            text=True,
        )
        if char_proc.returncode != 0:
            raise RuntimeError(
                f"R6 character assembly failed for {char_id}:\n{char_proc.stdout}\n{char_proc.stderr}"
            )
        char_manifest = _extract_trailing_json(char_proc.stdout)

        audit_proc = subprocess.run(
            [sys.executable, str(AUDIT_SCRIPT), str(char_out)],
            capture_output=True,
            text=True,
        )
        if audit_proc.stdout.strip():
            audit_report = _extract_trailing_json(audit_proc.stdout)
        if installed_dir is not None:
            installed_qa = installed_dir / "qa"
            installed_qa.mkdir(parents=True, exist_ok=True)
            for fname in (
                f"{char_id}_studio_front_back.png",
                f"{char_id}_turnaround_1536x512.png",
                f"{char_id}_showcase_grade_5.png",
            ):
                src_qa = char_out / "qa" / fname
                if src_qa.is_file():
                    shutil.copy2(src_qa, installed_qa / fname)
            if audit_report:
                stored_audit = dict(audit_report)
                stored_audit["total_tris"] = char_manifest.get("total_tris", 0)
                stored_audit["max_tris"] = char_manifest.get("max_tris", 20000)
                (installed_dir / "audit.json").write_text(
                    json.dumps(stored_audit, indent=2),
                    encoding="utf-8",
                )
        studio_png = char_out / "qa" / f"{char_id}_studio_front_back.png"
        _emit_trace(
            "verify",
            f"Audit {char_id}: {audit_report.get('craft_grade', '?')} ({audit_report.get('craft_score', '?')})",
            f"defects={audit_report.get('defect_count', '?')}",
            role="qa_critic",
            tool_name="openro_visual_audit",
            preview_image=str(studio_png) if studio_png.is_file() else None,
        )

    result = {
        "ok": True,
        "char_id": char_id,
        "display_name": display_name,
        "provider": provider,
        "parts_json": str(parts_json_path),
        "installed_dir": str(installed_dir) if installed_dir else None,
        "retopo": retopo_summaries,
        "character": char_manifest,
        "audit": audit_report,
    }
    print(json.dumps(result, indent=2), flush=True)
    return result


def r6_concept_prompt_template(slot: str, description: str = "<describe outfit piece>") -> str:
    """Return a canonical R6-reference-anchored concept generation prompt for `slot`."""
    if slot not in SLOT_DEFAULTS:
        raise ValueError(f"Unknown R6 slot '{slot}'; expected one of {sorted(SLOT_DEFAULTS)}")
    return (
        f"Attach reference image: {R6_BASE_REF_IMAGE}\n"
        "Look at the attached blocky Roblox R6 3D base character. "
        f"I need a 3D wearable '{slot}' asset ({description}) tailored specifically to wrap "
        "THIS exact blocky rectangular Roblox R6 rig (straight vertical boxy 2x2x1 torso / "
        "blocky 1x2x1 rectangular limbs / cylindrical 1.2 head — ZERO tapered human waist or slim "
        "human anatomy). Render ONLY the isolated hollow wearable asset floating on a pure flat "
        "#FFFFFF white background (>=15% white margin on all four sides, zero body/mannequin inside, "
        "zero shadow, zero text) so it can be run straight through Tripo Image-to-3D."
    )


def ensure_r6_reference_image(out_path: Path = R6_BASE_REF_IMAGE) -> Path:
    if out_path.is_file():
        return out_path
    proc = subprocess.run(
        [
            "blender",
            "--background",
            "--python-exit-code",
            "1",
            "--python",
            str(R6_REF_SCRIPT),
            "--",
            "--out",
            str(out_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"Failed rendering R6 base reference image:\n{proc.stdout}\n{proc.stderr}")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Open-Ro Modular Tripo-3D R6 Kit Forge")
    parser.add_argument("--spec", type=Path, help="Path to kit_spec.json")
    parser.add_argument("--out-dir", type=Path, help="Output directory")
    parser.add_argument("--provider", default="tripo_studio", choices=("tripo_studio", "tripo_api"))
    parser.add_argument("--model", default=DEFAULT_TRIPO_MODEL)
    parser.add_argument("--install-kit", action="store_true", help="Copy kit to assets/r6_kits/<char_id>")
    parser.add_argument("--skip-render", action="store_true", help="Skip final R6 Blender assembly + visual audit")
    parser.add_argument("--emit-r6-ref", action="store_true", help="Ensure canonical R6 mannequin reference sheet exists and print its path")
    parser.add_argument("--prompt-template", type=str, help="Print the R6-reference-anchored concept prompt for a given slot")
    parser.add_argument("--force", action="store_true", help="Rebuild cached Tripo intermediate GLBs")
    args = parser.parse_args()
    if args.emit_r6_ref:
        ref = ensure_r6_reference_image()
        print(json.dumps({"ok": True, "r6_base_ref": str(ref)}), flush=True)
        if not args.spec and not args.prompt_template:
            return 0
    if args.prompt_template:
        print(r6_concept_prompt_template(args.prompt_template), flush=True)
        if not args.spec:
            return 0
    if not args.spec or not args.out_dir:
        parser.error("--spec and --out-dir are required unless using --emit-r6-ref or --prompt-template")
    forge_kit(
        args.spec,
        args.out_dir,
        provider=args.provider,
        model=args.model,
        install_kit=args.install_kit,
        skip_render=args.skip_render,
        force=args.force,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
