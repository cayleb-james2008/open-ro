import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import workflow_improve as w  # noqa: E402

OLD = "---\ntype: workflow\n---\nOwner, today: \"keep me\"\n\n## Steps\n1. build the game and check it\n"


def test_edits_that_lose_owner_words_or_balloon_are_refused():
    assert w.safe(OLD, OLD.replace('Owner, today: "keep me"\n', "") + "x" * 40) == "removed an owner line or frontmatter"
    assert w.safe(OLD, OLD + "x" * 3000) == "added too much at once"
    assert w.safe(OLD, OLD) == "no change"
    assert w.safe(OLD, OLD + "2. capture it on a phone\n") == ""


def test_apply_insert_exact_stripped_and_section_append():
    doc = (
        "---\ntype: workflow\n---\n# Title\n\n## Steps\n  1. First step   \n\n"
        "## Traps\n- Watch out for nil text.\n"
    )
    # 1. Exact line match
    new1, desc1, err1 = w.apply_insert(doc, {"after": "## Traps", "add": "- Check phone scale."})
    assert err1 == "" and desc1 == "## Traps"
    assert "## Traps\n- Check phone scale.\n- Watch out for nil text." in new1

    # 2. Stripped-whitespace unique line match
    new2, desc2, err2 = w.apply_insert(doc, {"after": "1. First step", "add": "  2. Second step"})
    assert err2 == "" and "First step" in desc2
    assert "  1. First step   \n  2. Second step\n" in new2

    # 3. Section header append (at end of ## Steps, before ## Traps)
    new3, desc3, err3 = w.apply_insert(doc, {"section": "Steps", "add": "2. Verify in Studio."})
    assert err3 == "" and desc3 == "section:## Steps"
    assert "  1. First step   \n2. Verify in Studio.\n\n## Traps" in new3

    # 4. Missing anchor and missing section
    new4, _, err4 = w.apply_insert(doc, {"after": "nonexistent line", "section": "NoSuchSection", "add": "- X"})
    assert new4 is None and "not found" in err4


def test_pick_signal_driven_and_thin_fallback(tmp_path, monkeypatch):
    tree = tmp_path / "repo"
    wf_dir = tree / "playbook" / "workflows"
    wf_dir.mkdir(parents=True)
    # Thin unrelated workflow
    (wf_dir / "01-thin.md").write_text("# Thin\nShort.\n")
    # Thicker workflow relevant to server safety
    (wf_dir / "36-server-authority-and-saves.md").write_text(
        "# Server Authority and Saves\n\n## Rules\n" + ("Validate server remotes and DataStore writes.\n" * 12)
    )
    (tree / "playbook" / "factory.json").write_text(
        json.dumps({
            "stages": [
                {"id": "build", "gates": ["server_safety"], "workflows": ["playbook/workflows/36-server-authority-and-saves.md"]},
                {"id": "plan", "gates": [], "workflows": ["playbook/workflows/01-thin.md"]},
            ]
        })
    )
    monkeypatch.setattr(w, "ROOT", tree)

    # With active server_safety signal -> picks 36-server-authority-and-saves.md
    sig = [{"id": "sig-1", "title": "server_safety UNSAFE_WRITE in game", "brief": "DataStore SetAsync without pcall", "area": "build", "severity": 4, "status": "open"}]
    chosen = w.pick("", tree, signals=sig, mentions=[])
    assert chosen.name == "36-server-authority-and-saves.md"

    # With gate/panel mention only -> picks mentioned workflow
    chosen_mention = w.pick("", tree, signals=[], mentions=["Player panel saw server_safety failures"])
    assert chosen_mention.name == "36-server-authority-and-saves.md"

    # With no signals and no mentions -> falls back to thinnest least-used workflow
    chosen_fallback = w.pick("", tree, signals=[], mentions=[])
    assert chosen_fallback.name == "01-thin.md"


def test_persistent_scout_memory_env_and_8kb_cap(tmp_path, monkeypatch):
    mem_file = tmp_path / "custom-mem.md"
    monkeypatch.setenv("OPENRO_IMPROVE_MEMORY", str(mem_file))
    assert w.memory_path() == mem_file

    for i in range(60):
        w.append_memory(f"{i:02d}-wf.md", "rejected", f"Lesson {i}: avoid unsupported claim about /home/tester/secret_{i} " + ("detail " * 20))

    raw = mem_file.read_text(encoding="utf-8")
    assert len(raw.encode("utf-8")) <= w.MEMORY_CAP_BYTES
    assert "/home/tester" not in raw
    assert "~" in raw
    assert "Lesson 59" in raw
    assert "Lesson 0:" not in raw

    # Falls back to OPENRO_RADAR_HOME/improve-memory.md when OPENRO_IMPROVE_MEMORY is unset
    monkeypatch.delenv("OPENRO_IMPROVE_MEMORY")
    monkeypatch.setenv("OPENRO_RADAR_HOME", str(tmp_path / "radar_state"))
    assert w.memory_path() == tmp_path / "radar_state" / "improve-memory.md"


def test_lineage_archive_and_duplicate_rejection(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENRO_RADAR_HOME", str(tmp_path / "radar_state"))
    monkeypatch.delenv("OPENRO_IMPROVE_MEMORY", raising=False)

    w.record_archive("playbook/workflows/30-movement-feel.md", "shipped", "Clarify NPC Animator setup", "")
    w.record_archive(
        "playbook/workflows/30-movement-feel.md",
        "rejected",
        "Ban all custom flight scripts across games",
        "adds unrequested restriction",
    )
    archive = w.load_archive()
    assert len(archive) == 2

    # Same/near-duplicate summary on same file is caught
    reason = w.is_recently_rejected(
        "playbook/workflows/30-movement-feel.md",
        "Ban all custom flight scripts in games",
        archive,
    )
    assert "unrequested restriction" in reason

    # Shipped summary or different file is not blocked
    assert w.is_recently_rejected("playbook/workflows/30-movement-feel.md", "Clarify NPC Animator setup", archive) == ""
    assert w.is_recently_rejected("playbook/workflows/01-other.md", "Ban all custom flight scripts across games", archive) == ""


def test_cross_family_fallback_memory_injection_and_lint_gate(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    vault = tmp_path / "vault"
    radar_home = tmp_path / "radar_home"
    (root / "playbook" / "workflows").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    (vault / "harness").mkdir(parents=True)
    (vault / "lessons.md").write_text("- Verify UI scale on phone captures.\n")
    wf = root / "playbook" / "workflows" / "01-ui.md"
    wf.write_text("---\ntype: workflow\nstatus: active\nupdated: 2026-12-17\n---\n# UI\n\n## Steps\n- Check desktop layout.\n")
    (root / "scripts" / "validate_pack.py").write_text("import sys; sys.exit(0)\n")
    for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@t"], ["add", "-A"], ["commit", "-qm", "seed"]):
        subprocess.run(["git", "-C", str(root), *args], check=True)

    monkeypatch.setenv("OPENRO_RADAR_HOME", str(radar_home))
    monkeypatch.delenv("OPENRO_IMPROVE_MEMORY", raising=False)
    monkeypatch.setattr(w, "ROOT", root)
    monkeypatch.setattr(w, "VAULT", vault)
    monkeypatch.setattr(w, "LOG", vault / "harness" / "openro-improve.md")

    # Seed memory to ensure prompt injection works
    w.append_memory("01-ui.md", "rejected", "Do not contradict existing desktop check.")

    calls = []

    def fake_ask(model, image, prompt):
        calls.append((model, prompt))
        # Primary worker fails -> fallback worker answers
        if model == w.WORKER:
            return None
        if model == w.WORKER_FALLBACK:
            return {
                "change": True,
                "section": "## Steps",
                "add": "- Check phone layout at 844x390.",
                "summary": "Add phone viewport verification step to UI workflow",
                "source": "lessons",
            }
        # Primary reviewer fails -> fallback reviewer approves
        if model == w.REVIEWER:
            return None
        if model == w.REVIEWER_FALLBACK:
            return {"approve": True, "why": "Supported and clear."}
        raise AssertionError(f"unexpected model {model}")

    monkeypatch.setattr(w, "ask_model", fake_ask)
    w.run(SimpleNamespace(file="playbook/workflows/01-ui.md", dry_run=False, repo=root))

    models_called = [m for m, _ in calls]
    assert models_called == [w.WORKER, w.WORKER_FALLBACK, w.REVIEWER, w.REVIEWER_FALLBACK]
    # Cross-family: reviewers must not share proposer family
    assert all(w.model_family(r) != w.model_family(w.WORKER_FALLBACK) for r in w.reviewer_candidates(w.WORKER_FALLBACK))
    # Memory was injected into worker prompt
    assert "Do not contradict existing desktop check." in calls[1][1]
    # Edit landed via section append
    assert "- Check phone layout at 844x390." in wf.read_text()
    # Archive recorded shipped outcome
    archive = w.load_archive()
    assert archive[-1]["status"] == "shipped"

    # Now make validate_pack.py fail and ensure commit is refused & file reverted
    (root / "scripts" / "validate_pack.py").write_text("import sys; sys.stderr.write('broken pack'); sys.exit(1)\n")
    before = wf.read_text()

    def fake_ask_lint_fail(model, image, prompt):
        if model == w.WORKER:
            return {"change": True, "section": "Steps", "add": "- Extra check.", "summary": "Add extra UI check"}
        if model == w.REVIEWER:
            return {"approve": True, "why": "ok"}
        return None

    monkeypatch.setattr(w, "ask_model", fake_ask_lint_fail)
    w.run(SimpleNamespace(file="playbook/workflows/01-ui.md", dry_run=False, repo=root))
    assert wf.read_text() == before
    assert w.load_archive()[-1]["status"] == "refused"
    assert "lint failed" in w.load_archive()[-1]["reject_reason"]
