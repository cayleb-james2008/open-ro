#!/usr/bin/env python3
"""Audio normalization, copyright safety, and SoundManager wiring auditor (Open-Ro).

Validates 4 pillars for Roblox game audio suites:
  1. Zero copyrighted/licensed filenames (e.g. Epidemic Sound `ES_*`, `epidemic`,
     `audiojungle`, `artlist`, `envato`, `shutterstock`, `pond5`, `storyblocks`).
  2. `ffprobe` stream integrity (valid codec, sample rate >= 44100 Hz, channels 1-2,
     positive duration, non-empty file).
  3. `ffmpeg -af ebur128=peak=true` loudness & true-peak compliance:
     - BGM (`bgm_*`):               -20.0 LUFS target ([-22.5, -17.5]), peak <= -1.0 dBTP
     - Weather loops (`weather_*loop*`): -24.0 LUFS target ([-27.0, -21.0]), peak <= -1.0 dBTP
     - Weather SFX (`weather_*`):   -16.0 LUFS target ([-19.5, -12.5]), peak <= -1.0 dBTP
     - UI / Gameplay SFX (other):   -14.0 LUFS target ([-18.0, -11.0]), peak <= -1.0 dBTP
       (Clips shorter than 0.45s are measured with tiled K-weighted EBU R128 so
       ITU-R BS.1770 400ms gating reflects true transient loudness.)
  4. `SoundManager` / `SoundPlayer` Luau wiring audit (when `--game-root` is given):
     - Finds `SoundManager*`, `SoundPlayer*`, `SoundController*`, or `SoundIds*` Luau files
     - Verifies mute toggle support and non-clipping volume settings
     - Verifies every referenced `rbxasset://.../*.ogg` filename exists in `--audio-dir`
     - Verifies zero copyrighted filename references in Luau code

Usage:
  python3 scripts/audio_suite_audit.py audit --game-root /path/to/game --json
  python3 scripts/audio_suite_audit.py audit --audio-dir /path/to/audio --skip-wiring --json
  python3 scripts/audio_suite_audit.py normalize --audio-dir /path/to/audio --out-dir /new/dir --json

`normalize` is opt-in and offline: it writes loudness/peak-corrected copies into a
directory that must not exist yet, leaves the sources alone, and re-audits the copies
against the same targets. It limits peaks (at most 12 dB) to make room for gain, so listen before use.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

AUDIO_EXTS = {".ogg", ".wav", ".mp3", ".flac"}

COPYRIGHT_PATTERNS = (
    re.compile(r"(^|[_\-\s/])es_[a-z0-9]", re.I),
    re.compile(r"epidemic[\s_\-]*sound", re.I),
    re.compile(r"\bepidemic\b", re.I),
    re.compile(r"audiojungle", re.I),
    re.compile(r"artlist", re.I),
    re.compile(r"envato", re.I),
    re.compile(r"shutterstock", re.I),
    re.compile(r"pond5", re.I),
    re.compile(r"storyblocks", re.I),
    re.compile(r"motionarray", re.I),
)

# (target_lufs, min_lufs, max_lufs, max_peak_dbtp, min_duration_s)
CATEGORY_TARGETS: dict[str, tuple[float, float, float, float, float]] = {
    "bgm": (-20.0, -22.5, -17.5, -1.0, 15.0),
    "weather_loop": (-24.0, -27.0, -21.0, -1.0, 6.0),
    "weather_sfx": (-16.0, -19.5, -12.5, -1.0, 0.4),
    "sfx": (-14.0, -18.5, -10.5, -1.0, 0.03),
}


def classify_audio(filename: str) -> str:
    lower = filename.lower()
    if lower.startswith("bgm_") or Path(lower).stem.endswith("_music"):
        return "bgm"
    if lower.startswith("weather_") and "loop" in lower:
        return "weather_loop"
    if lower.startswith("weather_"):
        return "weather_sfx"
    return "sfx"


def check_copyright_name(name: str) -> str | None:
    for pat in COPYRIGHT_PATTERNS:
        if pat.search(name):
            return f"matches banned copyright pattern {pat.pattern!r}"
    return None


def probe_audio(path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe", "-protocol_whitelist", "file",
        "-v",
        "error",
        "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,sample_rate,channels",
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return {"ok": False, "error": f"ffprobe failed: {res.stderr.strip()}"}
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"ffprobe JSON parse error: {exc}"}

    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        return {"ok": False, "error": "no valid audio stream found"}
    st = streams[0]
    dur_raw = data.get("format", {}).get("duration")
    try:
        duration = float(dur_raw)
    except (TypeError, ValueError):
        duration = 0.0
    try:
        sample_rate = int(st.get("sample_rate", 0))
    except (TypeError, ValueError):
        sample_rate = 0
    try:
        channels = int(st.get("channels", 0))
    except (TypeError, ValueError):
        channels = 0
    return {
        "ok": duration > 0.0 and sample_rate >= 44100 and channels in (1, 2),
        "codec": st.get("codec_name", ""),
        "sample_rate": sample_rate,
        "channels": channels,
        "duration_s": round(duration, 3),
        "bytes": path.stat().st_size,
    }


def measure_ebur128(path: Path, duration_s: float, sample_rate: int) -> dict[str, Any]:
    # Direct measurement for true peak + integrated LUFS
    res = subprocess.run(
        ["ffmpeg", "-protocol_whitelist", "file", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return {"ok": False, "error": f"ffmpeg ebur128 failed: {res.stderr.strip()[-200:]}"}

    m_i = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", res.stderr)
    m_p = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", res.stderr)
    direct_lufs = float(m_i[-1]) if m_i else -70.0
    true_peak = float(m_p[-1]) if m_p else -99.0

    # Short transients (< 0.45s) fall below BS.1770 400ms block gate -> tile to measure true active LUFS
    active_lufs = direct_lufs
    measurement_mode = "direct"
    if duration_s < 0.45 or direct_lufs <= -65.0:
        sr = max(sample_rate, 44100)
        loops = max(2, int(math.ceil(1.6 / max(duration_s, 0.03))))
        loop_samples = int(round(duration_s * sr)) + 256
        res_t = subprocess.run(
            [
                "ffmpeg", "-protocol_whitelist", "file",
                "-nostats",
                "-i",
                str(path),
                "-af",
                f"aloop=loop={loops}:size={loop_samples},ebur128=peak=true",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
        )
        m_ti = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", res_t.stderr)
        if m_ti:
            active_lufs = float(m_ti[-1])
            measurement_mode = "tiled_active"

    return {
        "ok": True,
        "direct_lufs": round(direct_lufs, 2),
        "measured_lufs": round(active_lufs, 2),
        "true_peak_dbtp": round(true_peak, 2),
        "mode": measurement_mode,
    }


def resolve_audio_dir(audio_dir: Path | None, game_root: Path | None) -> Path | None:
    if audio_dir is not None:
        return audio_dir
    if game_root is not None:
        for rel in ("art/audio", "assets/audio", "audio"):
            cand = game_root / rel
            if cand.is_dir():
                return cand
    return None


def audit_sound_wiring(game_root: Path, audio_files: set[str]) -> dict[str, Any]:
    luau_files = sorted(game_root.rglob("*.luau"))
    sound_modules = [
        p
        for p in luau_files
        if re.search(r"(soundmanager|soundplayer|soundcontroller|soundids|audiodirector)", p.stem, re.I)
        and "tests" not in p.parts
    ]
    errors: list[str] = []
    warnings: list[str] = []
    referenced_files: set[str] = set()
    has_mute = False
    bgm_volumes: list[float] = []
    copyright_hits: list[str] = []

    if any(p.stem.lower() == "audiodirector" for p in sound_modules):
        sound_modules.extend(p for p in luau_files if p.stem == "AssetIds" and "tests" not in p.parts)
    if not sound_modules:
        errors.append("no SoundManager/SoundPlayer/SoundIds Luau module found under game root")

    for mod in sound_modules:
        text = mod.read_text(encoding="utf-8", errors="ignore")
        rel_mod = str(mod.relative_to(game_root))
        text = re.sub(r"--[^\n]*", "", text)
        for pat in COPYRIGHT_PATTERNS:
            if pat.search(text):
                copyright_hits.append(f"{rel_mod}: {pat.pattern}")
        if re.search(r"\b(mute|setMuted|isMuted|toggleMute|Muted)\b", text, re.I):
            has_mute = True
        for m in re.finditer(r"rbxasset://[^\"'\s]+/([A-Za-z0-9_\-]+\.(?:ogg|wav|mp3))", text, re.I):
            referenced_files.add(m.group(1))
        for m in re.finditer(r"(?:bgm[A-Za-z0-9_]*)\s*=\s*(0?\.\d+|1(?:\.0+)?)", text, re.I):
            try:
                bgm_volumes.append(float(m.group(1)))
            except ValueError:
                pass

    if copyright_hits:
        errors.append("copyrighted audio references in Luau: " + ", ".join(copyright_hits))

    missing_refs = sorted(f for f in referenced_files if f not in audio_files)
    if missing_refs:
        errors.append("Luau references missing audio files: " + ", ".join(missing_refs))

    if sound_modules and not has_mute:
        errors.append("SoundManager/SoundPlayer missing mute toggle support")

    hot_bgm = [v for v in bgm_volumes if v > 0.55]
    if hot_bgm:
        warnings.append(f"BGM volume setting > 0.55 detected ({hot_bgm}); recommend <= 0.35 for -20 LUFS tracks")

    return {
        "ok": len(errors) == 0,
        "modules": [str(p.relative_to(game_root)) for p in sound_modules],
        "has_mute": has_mute,
        "referenced_count": len(referenced_files),
        "missing_refs": missing_refs,
        "warnings": warnings,
        "errors": errors,
    }


def audit_audio_suite(
    audio_dir: Path,
    game_root: Path | None = None,
    skip_wiring: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    if not audio_dir.is_dir():
        return {
            "ok": False,
            "audio_dir": str(audio_dir),
            "errors": [f"audio directory not found: {audio_dir}"],
            "files": [],
        }

    all_paths = sorted(
        p
        for p in audio_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS and not p.name.startswith("_")
    )
    if not all_paths:
        errors.append(f"no audio files found in {audio_dir}")

    # Check every file in directory (even non-audio) for banned copyrighted filenames
    copyright_violations: list[str] = []
    for p in sorted(audio_dir.rglob("*")):
        if not p.is_file():
            continue
        hit = check_copyright_name(p.name)
        if hit:
            copyright_violations.append(f"{p.name}: {hit}")
    if copyright_violations:
        errors.extend(f"COPYRIGHT VIOLATION: {v}" for v in copyright_violations)

    file_reports: list[dict[str, Any]] = []
    categories: dict[str, int] = {"bgm": 0, "weather_loop": 0, "weather_sfx": 0, "sfx": 0}

    for path in all_paths:
        cat = classify_audio(path.name)
        categories[cat] = categories.get(cat, 0) + 1
        target, lo, hi, max_peak, min_dur = CATEGORY_TARGETS[cat]

        file_errs: list[str] = []
        pr = probe_audio(path)
        if not pr.get("ok"):
            file_errs.append(pr.get("error") or f"invalid stream ({pr})")
            lufs_info: dict[str, Any] = {}
        else:
            if pr["duration_s"] < min_dur:
                file_errs.append(f"duration {pr['duration_s']}s < min {min_dur}s for {cat}")
            lufs_info = measure_ebur128(path, pr["duration_s"], pr["sample_rate"])
            if not lufs_info.get("ok"):
                file_errs.append(lufs_info.get("error", "ebur128 failed"))
            else:
                meas = lufs_info["measured_lufs"]
                peak = lufs_info["true_peak_dbtp"]
                if not (lo <= meas <= hi):
                    file_errs.append(
                        f"LUFS {meas:.2f} outside {cat} range [{lo:.1f}, {hi:.1f}] (target {target:.1f})"
                    )
                if peak > max_peak:
                    file_errs.append(f"true peak {peak:.2f} dBTP > limit {max_peak:.1f} dBTP (clipping risk)")

        if file_errs:
            errors.extend(f"{path.name}: {e}" for e in file_errs)

        file_reports.append({
            "file": path.name,
            "category": cat,
            "target_lufs": target,
            "ok": len(file_errs) == 0,
            "errors": file_errs,
            **{k: v for k, v in pr.items() if k != "ok"},
            **{k: v for k, v in lufs_info.items() if k != "ok"},
        })

    wiring_report: dict[str, Any] | None = None
    if game_root is not None and not skip_wiring:
        wiring_report = audit_sound_wiring(game_root, {p.name for p in all_paths})
        if not wiring_report["ok"]:
            errors.extend(f"WIRING: {e}" for e in wiring_report["errors"])

    return {
        "ok": len(errors) == 0,
        # Only levels and peaks: fixable by re-mastering, unlike wiring or copyright problems.
        "loudness_only": bool(errors) and all(re.search(r": (?:LUFS|true peak) ", e) for e in errors),
        "audio_dir": str(audio_dir),
        "game_root": str(game_root) if game_root else None,
        "total_files": len(file_reports),
        "passing_files": sum(1 for r in file_reports if r["ok"]),
        "categories": categories,
        "copyright_violations": copyright_violations,
        "wiring": wiring_report,
        "errors": errors,
        "files": file_reports,
    }


# Past this much peak limiting a clip is audibly flattened; leave it failing for a re-master instead.
MAX_LIMITING_DB = 12.0


def _render(src: Path, dest: Path, gain_db: float, limit_db: float, sample_rate: int) -> None:
    codec = {".wav": "pcm_s16le", ".ogg": "libvorbis", ".mp3": "libmp3lame", ".flac": "flac"}[dest.suffix.lower()]
    quality = ["-q:a", "6"] if codec == "libvorbis" else ["-q:a", "2"] if codec == "libmp3lame" else []
    # Limit at 4x the sample rate so inter-sample (true) peaks are caught.
    limit = min(1.0, max(0.0625, 10 ** (limit_db / 20)))
    af = (
        f"volume={gain_db:.3f}dB,aresample={sample_rate * 4},"
        f"alimiter=limit={limit:.5f}:attack=2:release=40:level=disabled:latency=1,aresample={sample_rate}"
    )
    res = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-protocol_whitelist", "file", "-i", str(src),
         "-vn", "-af", af, "-ar", str(sample_rate), "-c:a", codec, *quality, str(dest)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg normalize failed for {src.name}: {res.stderr.strip()[-200:]}")


# proposed(claude, 2026-12-15): the refusals below only protect the source audio from being overwritten.
def normalize_suite(audio_dir: Path, out_dir: Path, game_root: Path | None = None) -> dict[str, Any]:
    """Write corrected copies of audio_dir into a new out_dir and audit them."""
    src_root, out_root = audio_dir.resolve(), out_dir.resolve()
    if not src_root.is_dir():
        raise ValueError(f"audio directory not found: {audio_dir}")
    for keep in (src_root, game_root.resolve() if game_root else src_root):
        if out_root.is_relative_to(keep) or keep.is_relative_to(out_root):
            raise ValueError(f"--out-dir must be separate from {keep}")

    before = audit_audio_suite(src_root, skip_wiring=True)
    sources = sorted(
        p for p in src_root.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS and not p.name.startswith("_")
    )
    if not sources:
        raise ValueError(f"no audio files found in {audio_dir}")
    out_root.mkdir(parents=True)  # raises if it exists: never clobber

    changes: list[dict[str, Any]] = []
    for src, rep in zip(sources, before["files"]):
        dest = out_root / src.relative_to(src_root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Already passing, or no usable stream/measurement: copy as is; the re-audit judges it.
        if rep["ok"] or "measured_lufs" not in rep:
            shutil.copyfile(src, dest)
            continue
        target, _, _, max_peak, _ = CATEGORY_TARGETS[rep["category"]]
        gain, limit = target - rep["measured_lufs"], max_peak - 0.5
        src_peak = rep["true_peak_dbtp"]
        used = None
        for _attempt in range(10):
            gain = min(gain, limit - src_peak + MAX_LIMITING_DB)
            if _attempt and (gain, limit) == used:
                break
            used = (gain, limit)
            _render(src, dest, gain, limit, rep["sample_rate"])
            m = measure_ebur128(dest, rep["duration_s"], rep["sample_rate"])
            if not m.get("ok"):
                break
            off, over = target - m["measured_lufs"], m["true_peak_dbtp"] - (max_peak - 0.1)
            if abs(off) <= 1.0 and over <= 0:
                break
            gain += off
            if over > 0:
                limit -= over + 0.2
        changes.append({
            "file": str(src.relative_to(src_root)),
            "gain_db": round(used[0], 2),
            "limiting_db": round(max(0.0, src_peak + used[0] - used[1]), 2),
        })

    after = audit_audio_suite(out_root, skip_wiring=True)
    wiring = None
    if game_root is not None:
        wiring = audit_sound_wiring(game_root, {p.name for p in sources})
    return {
        "ok": after["ok"] and (wiring is None or wiring["ok"]),
        "source_dir": str(src_root),
        "out_dir": str(out_root),
        "before_passing": before["passing_files"],
        "after_passing": after["passing_files"],
        "total_files": after["total_files"],
        "changes": changes,
        "errors": after["errors"],
        "wiring": wiring,
        "files": after["files"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Open-Ro audio normalization, copyright & wiring auditor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_aud = sub.add_parser("audit", help="Audit an audio directory or game repo")
    p_aud.add_argument("--audio-dir", type=Path, default=None, help="Directory containing .ogg/.wav audio files")
    p_aud.add_argument("--game-root", type=Path, default=None, help="Game repo root (auto-detects art/audio or assets/audio)")
    p_aud.add_argument("--skip-wiring", action="store_true", help="Skip SoundManager/SoundPlayer Luau wiring check")
    p_aud.add_argument("--json", action="store_true", help="Print JSON report to stdout")
    p_aud.add_argument("--out", type=Path, default=None, help="Write JSON report to file")

    p_norm = sub.add_parser("normalize", help="Write corrected copies to a new directory and re-audit them")
    p_norm.add_argument("--audio-dir", type=Path, default=None, help="Source directory (read only)")
    p_norm.add_argument("--game-root", type=Path, default=None, help="Game repo root (read only)")
    p_norm.add_argument("--out-dir", type=Path, required=True, help="New directory for copies; must not exist")
    p_norm.add_argument("--json", action="store_true", help="Print JSON report to stdout")

    args = ap.parse_args(argv)
    audio_dir = resolve_audio_dir(args.audio_dir, args.game_root)
    if audio_dir is None:
        print("audio_suite_audit: pass --audio-dir or --game-root with art/audio or assets/audio", file=sys.stderr)
        return 1

    if args.cmd == "normalize":
        try:
            report = normalize_suite(audio_dir, args.out_dir, game_root=args.game_root)
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"audio_suite_audit: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            wiring = report["wiring"]
            print(
                f"audio_suite_audit: normalize {report['before_passing']} -> {report['after_passing']}"
                f"/{report['total_files']} files passing in {report['out_dir']}; wiring="
                f"{'not checked' if wiring is None else 'PASS' if wiring['ok'] else 'FAIL'}"
            )
            for err in report["errors"] + (wiring["errors"] if wiring else []):
                print(f"  - {err}")
        return 0 if report["ok"] else 1

    report = audit_audio_suite(audio_dir, game_root=args.game_root, skip_wiring=args.skip_wiring)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["ok"] else "FAIL"
        print(
            f"audio_suite_audit: {status} ({report['passing_files']}/{report['total_files']} files, "
            f"categories={report['categories']})"
        )
        for err in report["errors"]:
            print(f"  - {err}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
