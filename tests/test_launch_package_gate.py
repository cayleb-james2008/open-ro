"""Unit & integration tests for scripts/launch_package_gate.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "launch_package_gate.py"
sys.path.insert(0, str(ROOT / "scripts"))

import anime_art_forge
import launch_package_gate as lpg
import poster_dedupe_check as pdc


def _draw_legible_image(path: Path, size: tuple[int, int], seed: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, (18 + (seed * 17) % 60, 24, 48 + (seed * 23) % 80))
    d = ImageDraw.Draw(im)
    w, h = size
    # Bold high-contrast geometric silhouette + badge so 150px downscale stays sharp
    d.rectangle((w // 6, h // 6, w * 5 // 6, h * 5 // 6), fill=(245, 195, 65), outline=(12, 12, 18), width=max(4, w // 40))
    d.ellipse((w // 3, h // 4, w * 2 // 3, h * 3 // 4), fill=(220, 45, 75), outline=(255, 255, 255), width=max(3, w // 50))
    d.polygon([(w // 2, h // 8), (w * 3 // 4, h // 2), (w // 4, h // 2)], fill=(65, 225, 255))
    im.save(path, "PNG")


def _make_video(path: Path, *, fps: int = 24, seconds: float = 6.5, with_audio: bool = False, unique_fps_source: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    src_rate = unique_fps_source or fps
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate={src_rate}:duration={seconds}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    vf = f"fps={fps}" if unique_fps_source else "null"
    cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if with_audio:
        cmd += ["-c:a", "aac"]
    else:
        cmd += ["-an"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True, timeout=30)


def _record_safety(game_root: Path, img_path: Path) -> None:
    anime_art_forge.record_art_review(
        img_path,
        game_root,
        reviewer="qa-bot",
        verdict="pass",
        notes="verified full size",
        full_size_review=True,
        content_safety="pass",
    )


def _build_valid_launch_game(tmp_path: Path) -> tuple[Path, Path]:
    game = tmp_path / "demo-game"
    art = game / "art" / "store"
    refs = game / "art" / "references"
    art.mkdir(parents=True)
    refs.mkdir(parents=True)

    icon = art / "icon.png"
    icon_b = art / "icon_b.png"
    _draw_legible_image(icon, (512, 512), seed=1)
    _draw_legible_image(icon_b, (512, 512), seed=2)

    thumbs = []
    for i in range(6):
        tp = art / f"thumb_{i+1}.png"
        _draw_legible_image(tp, (1920, 1080), seed=10 + i)
        thumbs.append(tp)

    for img in (icon, icon_b, *thumbs):
        _record_safety(game, img)

    poster_a = refs / "poster_a.jpg"
    poster_b = refs / "poster_b.jpg"
    poster_a.write_bytes(b"unique-poster-a-bytes-12345")
    poster_b.write_bytes(b"unique-poster-b-bytes-67890")

    video = art / "gameplay.mp4"
    _make_video(video, fps=24, seconds=6.5, with_audio=False)

    (game / "src").mkdir()
    (game / "src" / "Config.luau").write_text("return { Zones = 8, MaxLuck = 1000 }\n", encoding="utf-8")
    report_path = game / "goal_report.json"
    report_path.write_text(json.dumps({
        "goal": "Raise day-1 retention",
        "metric": "d1_pct",
        "better": "higher",
        "target": 25.0,
        "benchmark": "live-panel-v1",
        "before": {"value": 18.0, "benchmark": "live-panel-v1"},
        "after": {"value": 26.5, "benchmark": "live-panel-v1"},
    }), encoding="utf-8")

    listing = {
        "universeId": 123456,
        "name": "Demo Anime Clash",
        "description": "Explore 8 zones and roll with up to 1,000 luck! Join our Community Server.",
        "serverSize": 10,
        "icon": "art/store/icon.png",
        "thumbnails": [{"file": f"art/store/thumb_{i+1}.png", "alt": f"Scene {i+1}"} for i in range(5)],
        "iconTest": ["art/store/icon.png", "art/store/icon_b.png"],
        "homeThumbnails": [f"art/store/thumb_{i+1}.png" for i in range(4)],
    }
    (game / "listing.json").write_text(json.dumps(listing, indent=2), encoding="utf-8")

    manifest = {
        "schema": 1,
        "game": "demo-game",
        "listing": "listing.json",
        "gameplay_video": "art/store/gameplay.mp4",
        "goal_reports": ["goal_report.json"],
        "claims": [
            {"claim": "8 zones", "value": 8, "source": "src/Config.luau"},
            {"claim": "1000 luck", "value": 1000, "source": "src/Config.luau"},
        ],
        "benign_numbers": [1, 2, 3, 4, 5],
        "graphics_2_2_2": [
            {
                "category": "poster",
                "file": "art/store/thumb_1.png",
                "poster": {
                    "pin_url": "https://www.pinterest.com/pin/111000222333/",
                    "poster_file": "art/references/poster_a.jpg",
                    "poster_name": "Poster Alpha",
                    "search_query": "movie poster",
                },
            },
            {
                "category": "poster",
                "file": "art/store/thumb_2.png",
                "poster": {
                    "pin_url": "https://www.pinterest.com/pin/444000555666/",
                    "poster_file": "art/references/poster_b.jpg",
                    "poster_name": "Poster Beta",
                    "search_query": "movie posters",
                },
            },
            {
                "category": "reference_style",
                "file": "art/store/thumb_3.png",
                "reference_game": "Anime Crusaders X",
                "layout": "Left focal hero + right burst card",
            },
            {
                "category": "reference_style",
                "file": "art/store/thumb_4.png",
                "reference_game": "Anime Pixel Legends",
                "layout": "Split diagonal duel",
            },
            {
                "category": "fresh_concept",
                "file": "art/store/thumb_5.png",
                "concept": "Boss arena eclipse reveal",
            },
            {
                "category": "fresh_concept",
                "file": "art/store/thumb_6.png",
                "concept": "Pack rip starburst with silhouettes",
            },
        ],
    }
    (game / "launch_package.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    registry = tmp_path / "used-thumbnail-posters.json"
    return game, registry


def test_full_valid_launch_package_passes_and_supports_recorded_self_posters(tmp_path: Path) -> None:
    game, reg = _build_valid_launch_game(tmp_path)
    report = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert report["ok"] is True, report["errors"]
    assert report["checks"]["graphics_2_2_2"]["counts"] == {"poster": 2, "reference_style": 2, "fresh_concept": 2}
    assert report["checks"]["gameplay_video"]["summary"]["unique_fps"] >= 18.0

    # Recording this game's own posters into the global registry must still pass for this game
    pdc.record_posters([
        {
            "game": "demo-game",
            "thumbnail": "art/store/thumb_1.png",
            "poster_name": "Poster Alpha",
            "search_query": "movie poster",
            "pin_url": "https://www.pinterest.com/pin/111000222333/",
            "poster_file": str(game / "art/references/poster_a.jpg"),
        }
    ], registry_path=reg)
    report2 = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert report2["ok"] is True, report2["errors"]

    # CLI JSON mode exits 0
    cli = subprocess.run(
        [sys.executable, str(SCRIPT), "audit", "--game-root", str(game), "--poster-registry", str(reg), "--json"],
        capture_output=True, text=True, timeout=60,
    )
    assert cli.returncode == 0, cli.stdout + cli.stderr
    assert json.loads(cli.stdout)["ok"] is True


def test_icon_size_150px_legibility_and_listing_fields_fail_closed(tmp_path: Path) -> None:
    game, reg = _build_valid_launch_game(tmp_path)
    # Replace icon with flat single-color 256x256 image
    icon = game / "art" / "store" / "icon.png"
    Image.new("RGB", (256, 256), (120, 120, 120)).save(icon, "PNG")
    _record_safety(game, icon)

    rep = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert rep["ok"] is False
    assert any("512x512" in e for e in rep["errors"])
    assert any("150px legibility" in e for e in rep["errors"])

    # Missing iconTest / homeThumbnails fails
    listing = json.loads((game / "listing.json").read_text())
    del listing["iconTest"]
    del listing["homeThumbnails"]
    (game / "listing.json").write_text(json.dumps(listing))
    rep2 = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert any("iconTest" in e for e in rep2["errors"])
    assert any("homeThumbnails" in e for e in rep2["errors"])


def test_222_counts_poster_dedupe_and_safety_receipt_enforced(tmp_path: Path) -> None:
    game, reg = _build_valid_launch_game(tmp_path)

    # Tamper thumb_3 without updating its art-review sha256 receipt
    _draw_legible_image(game / "art/store/thumb_3.png", (1920, 1080), seed=99)

    # Change 2+2+2 balance and reuse poster pin across two thumbnails
    manifest = json.loads((game / "launch_package.json").read_text())
    manifest["graphics_2_2_2"][1]["poster"]["pin_url"] = manifest["graphics_2_2_2"][0]["poster"]["pin_url"]
    manifest["graphics_2_2_2"][3]["category"] = "fresh_concept"
    manifest["graphics_2_2_2"][3]["concept"] = "Oops extra fresh"
    (game / "launch_package.json").write_text(json.dumps(manifest))

    rep = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert rep["ok"] is False
    assert any("2/2/2" in e for e in rep["errors"])
    assert any("duplicate_pin_id_in_batch" in e for e in rep["errors"])
    assert any("missing content-safety receipt" in e for e in rep["errors"])


def test_unverified_numeric_claim_and_low_fps_or_audio_video_fail(tmp_path: Path) -> None:
    game, reg = _build_valid_launch_game(tmp_path)
    listing = json.loads((game / "listing.json").read_text())
    listing["description"] = "Over 99,999,999 damage and Discord link!"
    (game / "listing.json").write_text(json.dumps(listing))

    # Replace gameplay video with 2 unique FPS padded to 24 fps + audio stream
    _make_video(game / "art/store/gameplay.mp4", fps=24, seconds=6.5, with_audio=True, unique_fps_source=2)

    rep = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert rep["ok"] is False
    assert any("Discord" in e for e in rep["errors"])
    assert any("99,999,999" in e for e in rep["errors"])
    assert any("0 audio streams" in e for e in rep["errors"])
    assert any("unique FPS" in e for e in rep["errors"])


def test_factory_live_ops_stage_wires_launch_package_gate(tmp_path: Path) -> None:
    import factory_gates as fg
    game, _reg = _build_valid_launch_game(tmp_path)
    manifest = json.loads((ROOT / "playbook" / "factory.json").read_text(encoding="utf-8"))
    plan = fg.gate_plan(manifest, "game", "demo-game", game, {"dir": str(game)}, root=ROOT, stage="live-ops")
    assert [g["id"] for g, _ in plan] == ["launch_package"]
    assert plan[0][1] is not None and "launch_package_gate.py" in plan[0][1][1]


def test_listing_icon_path_traversal_fails_cleanly_without_uncaught_error(tmp_path: Path) -> None:
    game, reg = _build_valid_launch_game(tmp_path)
    outside_icon = tmp_path / "outside_icon.png"
    _draw_legible_image(outside_icon, (512, 512), seed=77)
    listing = json.loads((game / "listing.json").read_text(encoding="utf-8"))
    listing["icon"] = "../outside_icon.png"
    (game / "listing.json").write_text(json.dumps(listing), encoding="utf-8")

    rep = lpg.audit_launch_package(game, poster_registry_path=reg)
    assert rep["ok"] is False
    assert any("escapes game root" in e for e in rep["errors"]), rep["errors"]


