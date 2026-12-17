"""Unit & CLI tests for scripts/nb_batch_adapter.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "nb_batch_adapter.py"
sys.path.insert(0, str(ROOT / "scripts"))

import nb_batch_adapter as nba


def _make_png(path: Path, size: tuple[int, int] = (256, 256), color: tuple[int, int, int] = (40, 120, 220)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, color)
    # Add varying pixels so PNG exceeds 2000 bytes for valid_output()
    px = im.load()
    for y in range(0, size[1], 2):
        for x in range(0, size[0], 2):
            px[x, y] = ((x * 7 + y) % 255, (y * 5) % 255, (x + y * 3) % 255)
    im.save(path, "PNG")
    return path


def test_stage_refs_neutral_names_and_forbids_real_ip_originals(tmp_path: Path) -> None:
    good_ref = _make_png(tmp_path / "refs" / "gojo_style_anchor.png", (512, 512))
    folder, staged = nba.stage_refs([good_ref], tmp_path / "stage")
    assert [p.name for p in staged] == ["ref1.jpg"]
    assert staged[0].is_file()

    forbidden = _make_png(tmp_path / "art" / "ip-pack" / "secret_hero.png", (128, 128))
    with pytest.raises(ValueError, match="forbidden"):
        nba.stage_refs([forbidden], tmp_path / "stage")


def test_prompt_guard_blocks_franchise_terms(tmp_path: Path) -> None:
    terms_file = tmp_path / "terms.txt"
    terms_file.write_text("# comment\nnaruto\ngoku\n", encoding="utf-8")
    terms = nba.load_blocked_terms(terms_file)
    nba.check_prompt_terms("blocky hero with orange cloak", terms)
    with pytest.raises(ValueError, match="blocked terms"):
        nba.check_prompt_terms("draw Naruto in action pose!", terms)


def test_plan_chunks_separates_videos_and_caps_16_images(tmp_path: Path) -> None:
    jobs = [
        nba.normalize_job({"id": f"img_{i}", "prompt": f"draw card {i}", "refs": []}, tmp_path)
        for i in range(18)
    ] + [
        nba.normalize_job({"id": "vid_1", "kind": "video", "seconds": 6, "prompt": "animate hero", "refs": []}, tmp_path),
        nba.normalize_job({"id": "vid_2", "kind": "video", "seconds": 4, "prompt": "animate boss", "refs": []}, tmp_path),
    ]
    chunks = nba.plan_chunks(jobs, chunk=16, max_refs=10, mode="zip")
    assert [len(c) for c in chunks] == [16, 2, 1, 1]
    assert chunks[2][0]["kind"] == "video"
    assert chunks[3][0]["kind"] == "video"


def test_chatgpt_primary_falls_back_to_nano_banana_batch_and_tracks_manifest(tmp_path: Path) -> None:
    project = tmp_path / "game"
    ref_a = _make_png(project / "art" / "refs" / "style.png", (256, 256))

    # Stub chatgpt-imagegen: succeeds for first job, returns exit 6 (quota) for any later call
    cg_state = tmp_path / "cg_calls.txt"
    cg_cli = tmp_path / "chatgpt-imagegen"
    cg_cli.write_text(
        f"""#!/usr/bin/env python3
import json, sys
from pathlib import Path
from PIL import Image
state = Path({str(cg_state)!r})
calls = int(state.read_text()) if state.is_file() else 0
state.write_text(str(calls + 1))
out = Path(sys.argv[sys.argv.index("-o") + 1])
if calls == 0:
    im = Image.new("RGB", (256, 256), (90, 40, 200))
    px = im.load()
    for y in range(0, 256, 2):
        for x in range(0, 256, 2):
            px[x, y] = ((x * 3) % 255, (y * 5) % 255, (x + y) % 255)
    im.save(out, "PNG")
    print(json.dumps({{"ok": True, "model": "chatgpt-instant", "seconds_total": 1.2}}))
    sys.exit(0)
print(json.dumps({{"ok": False, "exit": 6, "error": "rate limit reached"}}))
sys.exit(6)
""",
        encoding="utf-8",
    )
    cg_cli.chmod(0o755)

    # Stub nb_batch.sh: verifies neutral ref names (ref1.jpg), writes valid PNGs and results-*.json
    nb_cli = tmp_path / "nb_batch.sh"
    nb_cli.write_text(
        """#!/usr/bin/env python3
import json, sys
from pathlib import Path
from PIL import Image
jobs_path = Path(sys.argv[sys.argv.index("--jobs") + 1])
jobs = json.loads(jobs_path.read_text())
rows = []
for j in jobs:
    for r in j["refs"]:
        assert Path(r).name.startswith("ref"), f"expected neutral ref name, got {r}"
    out = Path(j["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (256, 256), (10, 200, 110))
    px = im.load()
    for y in range(0, 256, 2):
        for x in range(0, 256, 2):
            px[x, y] = ((x * 9) % 255, (y * 7) % 255, (x + y) % 255)
    im.save(out, "PNG")
    rows.append({"id": j["id"], "ok": True, "out": str(out), "model": "Nano Banana 3", "seconds": 2.5})
res_path = jobs_path.parent / ("results-" + jobs_path.stem[len("jobs-"):] + ".json")
res_path.write_text(json.dumps({"jobs": rows}))
print(json.dumps({"ok": True, "n_jobs": len(jobs), "n_ok": len(jobs)}))
""",
        encoding="utf-8",
    )
    nb_cli.chmod(0o755)

    jobs = [
        nba.normalize_job({"id": "card_1", "prompt": "hero one", "refs": [str(ref_a)], "out": str(project / "art/out/card_1.png")}, project),
        nba.normalize_job({"id": "card_2", "prompt": "hero two", "refs": [str(ref_a)], "out": str(project / "art/out/card_2.png")}, project),
        nba.normalize_job({"id": "card_3", "prompt": "hero three", "refs": [str(ref_a)], "out": str(project / "art/out/card_3.png")}, project),
    ]
    res = nba.run_batch(project, jobs, route="auto", chatgpt_cli=cg_cli, nb_cli=nb_cli)
    assert res["ok"] is True, res
    assert res["completed"] == ["card_1", "card_2", "card_3"]

    manifest = nba.load_manifest(project)
    assert manifest["entries"]["card_1"]["route"] == "chatgpt-imagegen"
    assert manifest["entries"]["card_2"]["route"] == "nano-banana-3"
    assert manifest["entries"]["card_3"]["route"] == "nano-banana-3"
    assert manifest["entries"]["card_2"]["sha256"]

    # Re-running skips all 3 already-valid outputs
    res2 = nba.run_batch(project, jobs, route="auto", chatgpt_cli=cg_cli, nb_cli=nb_cli)
    assert res2["ok"] is True
    assert res2["skipped"] == ["card_1", "card_2", "card_3"]


def test_pause_file_downgrade_and_chatgpt_hotswap_stop_cleanly(tmp_path: Path) -> None:
    project = tmp_path / "game"
    jobs = [nba.normalize_job({"id": "icon_1", "prompt": "game icon", "refs": [], "out": str(project / "art/icon_1.png")}, project)]

    pause = tmp_path / "PAUSED"
    pause.write_text("maintenance", encoding="utf-8")
    paused_res = nba.run_batch(project, jobs, pause_file=pause)
    assert paused_res["ok"] is False and paused_res["stopped"] == "paused"

    # Nano Banana downgrade exit 9 stops and writes STOPPED.txt
    nb_down = tmp_path / "nb_down.sh"
    nb_down.write_text('#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps({"ok": False, "error": "wrong model"}))\nsys.exit(9)\n', encoding="utf-8")
    nb_down.chmod(0o755)
    down_res = nba.run_batch(project, jobs, route="nano-banana", nb_cli=nb_down)
    assert down_res["ok"] is False and down_res["stopped"] == "downgrade"
    assert (project / ".openro" / "nb-work" / "STOPPED.txt").is_file()

    # ChatGPT-only route missing CLI stages to art_hotswap_manifest.json
    hs_res = nba.run_batch(project, jobs, route="chatgpt", chatgpt_cli=tmp_path / "missing-cli")
    assert hs_res["ok"] is False and hs_res["stopped"] == "hotswap"
    assert (project / ".openro" / "art_hotswap_manifest.json").is_file()


def test_cli_enqueue_and_status_roundtrip(tmp_path: Path) -> None:
    project = tmp_path / "game"
    qdir = project / ".openro" / "nb-queue"
    in_jobs = tmp_path / "in.json"
    in_jobs.write_text(json.dumps([{"id": "j1", "prompt": "crystal blade icon", "refs": []}]), encoding="utf-8")

    r_enq = subprocess.run(
        [sys.executable, str(SCRIPT), "enqueue", "--project-root", str(project), "--lane", "icons", "--name", "wave1", "--jobs-json", str(in_jobs), "--json"],
        capture_output=True, text=True, check=True,
    )
    assert json.loads(r_enq.stdout)["count"] == 1

    r_st = subprocess.run(
        [sys.executable, str(SCRIPT), "status", "--project-root", str(project), "--queue-dir", str(qdir), "--json"],
        capture_output=True, text=True, check=True,
    )
    st = json.loads(r_st.stdout)
    assert st["queue"]["files"] == 1
    assert st["queue"]["pending"] == 1
