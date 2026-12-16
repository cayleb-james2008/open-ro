"""Unit tests for scripts/persona_playtest.py and playbook/personas/*.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import persona_playtest as pp  # noqa: E402

PERSONAS_DIR = ROOT / "playbook" / "personas"
EXPECTED_PERSONAS = [
    "01-impatient-dopamine-kid.md",
    "02-anime-otaku-purist.md",
    "03-steal-a-blank-veteran.md",
    "04-afk-grinder-optimizer.md",
    "05-confused-first-timer.md",
    "06-completionist-collector-whale.md",
]
REQUIRED_SECTIONS = (
    "## Who I Am",
    "## Why I Play",
    "## Instant Quit Triggers (0–60s)",
    "## 15–20 Min Playtest Agenda",
    "## Blind Cold-Play Rules",
    "## Output Rubric",
)


def test_all_six_persona_profiles_exist_and_have_required_sections() -> None:
    assert (PERSONAS_DIR / "README.md").is_file()
    for fname in EXPECTED_PERSONAS:
        p = PERSONAS_DIR / fname
        assert p.is_file(), f"missing persona profile {fname}"
        txt = p.read_text(encoding="utf-8")
        assert txt.startswith("---\n"), f"{fname} missing YAML frontmatter"
        assert "type: persona" in txt
        assert "status: active" in txt
        assert "updated:" in txt
        for sec in REQUIRED_SECTIONS:
            assert sec in txt, f"{fname} missing section {sec!r}"
        meta = pp.parse_persona_meta(p)
        assert meta["persona_id"] == p.stem
        assert meta["title"].startswith("Persona ")


def test_coordinate_clamping_and_pixel_mapping() -> None:
    assert pp.clamp_norm(-0.5) == 0.0
    assert pp.clamp_norm(1.75) == 1.0
    assert pp.clamp_norm(0.5) == 0.5
    assert pp.clamp_norm(float("nan")) == 0.5

    vbox = [100, 50, 1100, 650]  # 1000x600 viewport
    assert pp.norm_to_pixel(-0.2, 1.5, vbox) == (100, 649)
    assert pp.norm_to_pixel(0.5, 0.5, vbox) == (600, 350)


def test_dry_run_full_session_lifecycle_and_report_rendering(tmp_path: Path, capsys) -> None:
    fake_place = tmp_path / "TestGame.rbxlx"
    fake_place.write_text("<roblox></roblox>\n", encoding="utf-8")
    persona = PERSONAS_DIR / "03-steal-a-blank-veteran.md"
    session_dir = tmp_path / "session_03"

    # 1. start --dry-run
    rc = pp.main([
        "start",
        "--place", str(fake_place),
        "--persona", str(persona),
        "--out", str(session_dir),
        "--minutes", "15",
        "--dry-run",
        "--json",
    ])
    assert rc == 0
    st = json.loads(capsys.readouterr().out)
    assert st["ok"] is True
    assert st["capture_debug_hotkeys"] is False
    assert (session_dir / "frames" / "step_000.png").is_file()
    assert (session_dir / "session.json").is_file()

    # 2. look --dry-run
    assert pp.main(["look", "--session", str(session_dir), "--dry-run", "--json"]) == 0
    lk = json.loads(capsys.readouterr().out)
    assert lk["frame"] == "frames/step_001.png"
    assert (session_dir / "frames" / "step_001.png").is_file()

    # 3. act --dry-run (movement, jump, drag, clamped click, hover, tap, wait)
    assert pp.main([
        "act",
        "--session", str(session_dir),
        "--move", "w", "--sec", "1.5",
        "--jump",
        "--look-drag", "120", "-15",
        "--click", "1.4", "-0.2",
        "--hover", "0.5", "0.5",
        "--tap", "e",
        "--wait", "0.1",
        "--dry-run",
        "--json",
    ]) == 0
    ac = json.loads(capsys.readouterr().out)
    assert ac["frame"] == "frames/step_002.png"
    assert ac["action"]["click"] == [1.0, 0.0]  # clamped cleanly!
    assert (session_dir / "actions.jsonl").is_file()

    # 4. Forbidden debug hotkey F8 must fail cleanly
    assert pp.main(["act", "--session", str(session_dir), "--tap", "F8", "--dry-run", "--json"]) == 1
    err = json.loads(capsys.readouterr().out)
    assert err["ok"] is False and "forbidden" in err["error"].lower()

    # 5. note across all 3 time phases and severities
    notes_spec = [
        ("blocker", "map", 0.8, "Shop booth faces backwards with no overhead sign."),
        ("major", "animation", 4.5, "Character stands frozen while lifting weights on AFK pad."),
        ("polish", "ui", 11.2, "Rebirth counter text is slightly cramped."),
        ("delight", "feel", 14.0, "Card-flip multiplication into glowing egg ladder felt awesome!"),
    ]
    for sev, cat, mins, text in notes_spec:
        assert pp.main([
            "note",
            "--session", str(session_dir),
            "--severity", sev,
            "--category", cat,
            "--elapsed-min", str(mins),
            "--text", text,
            "--json",
        ]) == 0
        capsys.readouterr()

    journal_lines = (session_dir / "journal.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(journal_lines) == 4

    # 6. report compiles REPORT.md, summary.json, and highlights_sheet.png
    assert pp.main(["report", "--session", str(session_dir), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["verdict"] == "BLOCKED"
    assert rep["severity_counts"] == {"blocker": 1, "major": 1, "polish": 1, "delight": 1}

    report_md = (session_dir / "REPORT.md").read_text(encoding="utf-8")
    assert "## 0–2m FTUE" in report_md
    assert "## 2–8m Core Loop" in report_md
    assert "## 8–20m Progression & Rebirth" in report_md
    assert "## Severity-Ranked Fix Backlog" in report_md
    assert "## Delights" in report_md
    assert "Shop booth faces backwards" in report_md

    hl = session_dir / "highlights_sheet.png"
    assert hl.is_file()
    with Image.open(hl) as im:
        assert im.width > 400 and im.height > 200

    # 7. stop --dry-run
    assert pp.main(["stop", "--session", str(session_dir), "--dry-run", "--json"]) == 0
    stp = json.loads(capsys.readouterr().out)
    assert stp["ok"] is True
    assert stp["vinegar_instances"] == []
    assert json.loads((session_dir / "session.json").read_text())["active"] is False


def test_highlights_two_line_caption_wrapping_and_frame_resolution(tmp_path: Path, capsys) -> None:
    from PIL import ImageDraw

    im = Image.new("RGB", (400, 120), (15, 18, 26))
    draw = ImageDraw.Draw(im)
    font = pp._load_font(11, bold=False)

    # Medium caption wraps cleanly across 2 full lines without truncation
    med_text = (
        "In Aim Mode (step_000.png), top banner says HIT GREEN ZONE -> PERFECT SEAL "
        "but the timing bar hides the green sliver behind text."
    )
    width = int(draw.textlength(med_text, font=font) * 0.6)  # two lines in any font
    lines = pp._wrap_caption(draw, med_text, font, max_width=width, max_lines=2)
    assert len(lines) == 2
    assert all(draw.textlength(line, font=font) <= width for line in lines)
    assert " ".join(lines) == med_text

    # Very long caption wraps cleanly across 2 lines and adds crisp ellipsis
    very_long = med_text + " Also snow falls while the 3D plaza LIVE WEATHER billboard still says SUNNY SKIES."
    long_lines = pp._wrap_caption(draw, very_long, font, max_width=width, max_lines=2)
    assert len(long_lines) == 2
    assert all(draw.textlength(line, font=font) <= width for line in long_lines)
    assert long_lines[1].endswith("...")

    # Short caption stays on 1 line with no ellipsis
    short_lines = pp._wrap_caption(draw, "Crisp spawn sightline.", font, max_width=width, max_lines=2)
    assert short_lines == ["Crisp spawn sightline."]

    # Frame resolution honors explicit --frame and auto-detects cited existing step_NNN.png
    fake_place = tmp_path / "Game.rbxlx"
    fake_place.write_text("<roblox></roblox>\n", encoding="utf-8")
    session_dir = tmp_path / "sess_wrap"
    assert pp.main([
        "start", "--place", str(fake_place),
        "--persona", str(PERSONAS_DIR / "05-confused-first-timer.md"),
        "--out", str(session_dir), "--dry-run", "--json",
    ]) == 0
    capsys.readouterr()
    assert pp.main(["look", "--session", str(session_dir), "--dry-run", "--json"]) == 0
    capsys.readouterr()

    # Auto-bind step_000.png mentioned in text even though latest_frame is step_001.png
    assert pp.main([
        "note", "--session", str(session_dir),
        "--severity", "major", "--category", "ui",
        "--text", "Weather board mismatch in step_000.png while HUD reads BLIZZARD.",
        "--json",
    ]) == 0
    n1 = json.loads(capsys.readouterr().out)
    assert n1["entry"]["frame"] == "frames/step_000.png"

    # Explicit --frame overrides latest_frame
    assert pp.main([
        "note", "--session", str(session_dir),
        "--severity", "polish", "--category", "map",
        "--frame", "step_000.png",
        "--text", "Awning clips SELL UNITS subtitle on plaza kiosk.",
        "--json",
    ]) == 0
    n2 = json.loads(capsys.readouterr().out)
    assert n2["entry"]["frame"] == "frames/step_000.png"

    assert pp.main(["report", "--session", str(session_dir), "--json"]) == 0
    capsys.readouterr()
    with Image.open(session_dir / "highlights_sheet.png") as hl:
        assert hl.height >= 44 + 16 + 202 + 68 + 16


def test_weighted_retention_scoreboard_gates_and_summary_json(tmp_path: Path, capsys) -> None:
    # 1. Clean run with minor polish passes >= 8.5 and sets ready_for_owner = True
    clean = pp.compute_retention_scoreboard([
        {"severity": "polish", "category": "ui"},
        {"severity": "delight", "category": "loop"},
    ])
    assert clean["overall_score"] >= 8.5
    assert clean["ready_for_owner"] is True
    assert clean["gate_cap"] is None
    assert len(clean["scoreboard"]) == 5

    # 2. Hard blocker caps overall_score <= 5.0 and blocks ready_for_owner
    blocked = pp.compute_retention_scoreboard([
        {"severity": "blocker", "category": "ftue"},
    ])
    assert blocked["overall_score"] <= 5.0
    assert blocked["gate_cap"] == 5.0
    assert blocked["ready_for_owner"] is False

    # 3. Any major prevents ready_for_owner and caps below 8.5
    major = pp.compute_retention_scoreboard([
        {"severity": "major", "category": "ui"},
    ])
    assert major["overall_score"] < 8.5
    assert major["ready_for_owner"] is False

    # 4. Death-by-polish (< 8.5 overall) blocks ready_for_owner even with 0 blockers/majors
    too_many_polish = [{"severity": "polish", "category": cat} for cat in ("ftue", "loop", "animation", "ui", "map") for _ in range(4)]
    polish_fail = pp.compute_retention_scoreboard(too_many_polish)
    assert polish_fail["overall_score"] < 8.5
    assert polish_fail["ready_for_owner"] is False

    # 5. End-to-end report emits overall_score, ready_for_owner, and scoreboard in JSON + REPORT.md
    fake_place = tmp_path / "ScorePlace.rbxlx"
    fake_place.write_text("<roblox></roblox>\n", encoding="utf-8")
    sess = tmp_path / "sess_score"
    assert pp.main([
        "start", "--place", str(fake_place),
        "--persona", str(PERSONAS_DIR / "01-impatient-dopamine-kid.md"),
        "--out", str(sess), "--dry-run", "--json",
    ]) == 0
    capsys.readouterr()
    assert pp.main([
        "note", "--session", str(sess),
        "--severity", "delight", "--category", "feel",
        "--text", "Crisp 3-tone shockwave rings and hit-stop felt punchy.",
        "--json",
    ]) == 0
    capsys.readouterr()
    assert pp.main(["report", "--session", str(sess), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["overall_score"] == 10.0
    assert rep["ready_for_owner"] is True
    assert rep["verdict"] == "SHIP_READY"

    summary_disk = json.loads((sess / "summary.json").read_text(encoding="utf-8"))
    assert summary_disk["overall_score"] == 10.0
    assert summary_disk["ready_for_owner"] is True
    assert len(summary_disk["scoreboard"]) == 5

    report_md = (sess / "REPORT.md").read_text(encoding="utf-8")
    assert "## Ideal-Player Scoreboard (0–10 Weighted Rubric)" in report_md
    assert "FTUE / Sightline" in report_md
    assert "Core Loop / Feel" in report_md
    assert "VFX / Animation" in report_md
    assert "UI / Readability" in report_md
    assert "Map / Characters" in report_md
    assert "ready_for_owner=True" in report_md


def test_xvfb_and_wm_detach_with_start_new_session_and_stop_kills_tracked_pids(
    tmp_path: Path, monkeypatch
) -> None:
    calls: list[tuple[list[str], dict]] = []

    class FakeProc:
        def __init__(self, pid: int) -> None:
            self.pid = pid

    pids = iter([41001, 41002])

    def fake_popen(cmd, **kwargs):
        calls.append((list(cmd), dict(kwargs)))
        return FakeProc(next(pids))

    # Simulate Xvfb becoming ready right after Popen
    running_state = {"ready": False}

    def fake_xvfb_running(_display: str) -> bool:
        if running_state["ready"]:
            return True
        if calls:
            running_state["ready"] = True
            return True
        return False

    monkeypatch.setattr(pp.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(pp, "_xvfb_running", fake_xvfb_running)
    monkeypatch.setattr(pp, "_has_window_manager", lambda _d: False)
    monkeypatch.setattr(pp.time, "sleep", lambda _s: None)

    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True, exist_ok=True)

    xvfb_pid = pp._ensure_xvfb(":99", run_dir)
    wm_pid = pp._ensure_window_manager(":99", run_dir)

    assert xvfb_pid == 41001
    assert wm_pid == 41002
    assert len(calls) == 2
    assert calls[0][0][0] == "Xvfb"
    assert calls[0][1].get("start_new_session") is True
    assert calls[0][1].get("stdin") == pp.subprocess.DEVNULL
    assert calls[1][0][0] == "dbus-run-session"
    assert calls[1][1].get("start_new_session") is True
    assert calls[1][1].get("stdin") == pp.subprocess.DEVNULL
    assert (run_dir / "xvfb.pid").read_text().strip() == "41001"
    assert (run_dir / "xfwm4.pid").read_text().strip() == "41002"

    # Confirm cmd_stop terminates PIDs tracked in session.json cleanly even if pid files are absent
    (run_dir / "xvfb.pid").unlink()
    (run_dir / "xfwm4.pid").unlink()
    (tmp_path / "session.json").write_text(
        json.dumps({
            "session_id": "s-test",
            "display": ":99",
            "dry_run": False,
            "active": True,
            "pids": {"xvfb": 41001, "xfwm4": 41002, "vinegar_launcher": 41003},
        }),
        encoding="utf-8",
    )

    killed: list[tuple[int, int]] = []
    monkeypatch.setattr(pp.os, "kill", lambda pid, sig: killed.append((pid, sig)))
    monkeypatch.setattr(pp, "vinegar_instances", lambda: [])

    res = pp.cmd_stop(tmp_path, dry_run=False)
    assert res["ok"] is True
    assert killed == [(41003, 15), (41002, 15), (41001, 15)]
    updated = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    assert updated["active"] is False
    assert updated["pids"] == {}


def _seed_live_session(session_dir: Path, *, step_count: int = 5) -> None:
    frames_dir = session_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for i in range(step_count):
        Image.new("RGB", (160, 90), (20 + i * 20, 40, 80)).save(frames_dir / f"step_{i:03d}.png")
    session = {
        "session_id": "live-audit-test",
        "place": "/tmp/Test.rbxlx",
        "persona": str(PERSONAS_DIR / "01-impatient-dopamine-kid.md"),
        "persona_id": "01-impatient-dopamine-kid",
        "persona_title": "Persona 01: Impatient Dopamine Kid",
        "out_dir": str(session_dir),
        "display": ":99",
        "target_minutes": 15.0,
        "started_ts": 1700000000.0,
        "capture_debug_hotkeys": False,
        "dry_run": False,
        "viewport_box": [0, 0, 1280, 720],
        "step_count": step_count,
        "latest_frame": f"frames/step_{max(0, step_count - 1):03d}.png",
        "pids": {},
        "active": False,
    }
    (session_dir / "session.json").write_text(json.dumps(session, indent=2) + "\n", encoding="utf-8")


def test_live_session_blocks_default_ten_sycophancy_and_requires_10_point_visual_audit(
    tmp_path: Path, capsys
) -> None:
    assert len(pp.VISUAL_AUDIT_CHECKS) == 10

    # 1. 0-note live session with missing audit checks MUST NOT get 10.0 / ready_for_owner=True
    s1 = tmp_path / "live_missing"
    _seed_live_session(s1, step_count=6)
    assert pp.main(["report", "--session", str(s1), "--json"]) == 0
    rep1 = json.loads(capsys.readouterr().out)
    assert rep1["ready_for_owner"] is False
    assert rep1["verdict"] == "INCOMPLETE_AUDIT"
    assert rep1["overall_score"] <= pp.MAJOR_SCORE_CAP
    assert rep1["visual_audit"]["missing_count"] == 10
    assert "## Adversarial Visual Audit (10-Point Gate)" in (s1 / "REPORT.md").read_text(encoding="utf-8")

    # 2. Failed audit check blocks ready_for_owner even with 0 journal notes
    s2 = tmp_path / "live_fail"
    _seed_live_session(s2, step_count=6)
    for idx, chk in enumerate(pp.VISUAL_AUDIT_CHECKS):
        st = "fail" if chk == "walk_sprint_anatomy" else "pass"
        ev = "RightUpperArm bends backward over head in step_002.png" if st == "fail" else f"Verified clean on frame {idx}"
        assert pp.main([
            "audit", "--session", str(s2),
            "--check", chk,
            "--status", st,
            "--frame", f"step_{idx % 6:03d}.png",
            "--evidence", ev,
            "--json",
        ]) == 0
        capsys.readouterr()

    assert pp.main(["report", "--session", str(s2), "--json"]) == 0
    rep2 = json.loads(capsys.readouterr().out)
    assert rep2["ready_for_owner"] is False
    assert rep2["verdict"] == "NEEDS_POLISH"
    assert rep2["overall_score"] <= pp.MAJOR_SCORE_CAP
    assert rep2["visual_audit"]["failed"] == ["walk_sprint_anatomy"]
    assert rep2["visual_audit"]["passed_count"] == 9

    # 3. All 10 passing but < 5 frames still fails completeness
    s3 = tmp_path / "live_few_frames"
    _seed_live_session(s3, step_count=4)
    for chk in pp.VISUAL_AUDIT_CHECKS:
        assert pp.main([
            "audit", "--session", str(s3),
            "--check", chk, "--status", "pass",
            "--frame", "step_000.png",
            "--evidence", "Observed cleanly in frame.",
            "--json",
        ]) == 0
        capsys.readouterr()
    assert pp.main(["report", "--session", str(s3), "--json"]) == 0
    rep3 = json.loads(capsys.readouterr().out)
    assert rep3["ready_for_owner"] is False
    assert rep3["verdict"] == "INCOMPLETE_AUDIT"

    # 4. All 10 passing + >= 5 frames + 0 blockers/majors => ready_for_owner=True & SHIP_READY
    s4 = tmp_path / "live_pass"
    _seed_live_session(s4, step_count=5)
    for idx, chk in enumerate(pp.VISUAL_AUDIT_CHECKS):
        assert pp.main([
            "audit", "--session", str(s4),
            "--check", chk, "--status", "pass",
            "--frame", f"step_{idx % 5:03d}.png",
            "--evidence", f"Confirmed {chk} clean in live capture.",
            "--json",
        ]) == 0
        out_audit = json.loads(capsys.readouterr().out)
        assert out_audit["ok"] is True
        assert out_audit["entry"]["frame"] == f"frames/step_{idx % 5:03d}.png"

    assert pp.main(["report", "--session", str(s4), "--json"]) == 0
    rep4 = json.loads(capsys.readouterr().out)
    assert rep4["ready_for_owner"] is True
    assert rep4["verdict"] == "SHIP_READY"
    assert rep4["overall_score"] == 10.0
    assert rep4["visual_audit"]["passed_all"] is True
    assert rep4["visual_audit"]["passed_count"] == 10

    # 5. Empty evidence rejected cleanly
    assert pp.main([
        "audit", "--session", str(s4),
        "--check", "boot_hero_clarity", "--status", "pass",
        "--frame", "step_000.png", "--evidence", "   ", "--json",
    ]) == 1
    err = json.loads(capsys.readouterr().out)
    assert err["ok"] is False and "evidence" in err["error"].lower()
