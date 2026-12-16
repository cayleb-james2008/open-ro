"""The improver edits a public repo from private notes: nothing private may land, and it uses the radar notes."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import workflow_improve as w

SECRET = "the client asked us to keep the quarterly revenue split between partners strictly confidential"
WORKFLOW = "playbook/workflows/01-x.md"


@pytest.mark.parametrize("text", [
    "Ask someone@example.com for the build.",
    "Use the key sk-proj-abcdefghij1234567890abcdef to upload.",
    "Token ghp_abcdefghijklmnopqrstuvwxyz0123456789 works.",
    "Value Zq8Lm2Xc7Vb4Nn1Kp9Rt6Ys3Wd5Fg0Hj2 goes in the header.",
    "Join https://discord.gg/abc123 for help.",
    "Post in channel 123456789012345678 after release.",
    "Read /home/someone/Work/vault/lessons.md first.",
    "Remember: The client asked us to keep the quarterly revenue split between partners.",
])
def test_private_text_is_refused(text, tmp_path):
    (tmp_path / "note.md").write_text(f"# Lessons\n- {SECRET}\n")
    assert w.private(text, tmp_path)


def test_ordinary_workflow_text_passes(tmp_path):
    (tmp_path / "note.md").write_text(f"- {SECRET}\n")
    text = "- Check `GetProductInfo` in [the release list](35-release.md); run python3 scripts/factory.py gate <game>."
    assert w.private(text, tmp_path) == ""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root, vault = tmp_path / "repo", tmp_path / "vault"
    (root / "playbook" / "workflows").mkdir(parents=True)
    (root / "playbook" / "radar").mkdir()
    (vault / "harness").mkdir(parents=True)
    (vault / "lessons.md").write_text(f"- {SECRET}\n")
    (root / WORKFLOW).write_text("# X\n\n## Steps\n- Build the thing before you test the thing in Studio.\n" * 1)
    (root / "playbook" / "radar" / "art.md").write_text("- 2026-12-15 Layered clothing now accepts bigger meshes.\n")
    (root / "playbook" / "factory.json").write_text(json.dumps(
        {"stages": [{"id": "art", "workflows": [WORKFLOW, "playbook/radar/art.md"]}]}))
    for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@t"], ["add", "-A"],
                 ["commit", "-qm", "seed"]):
        subprocess.run(["git", "-C", str(root), *args], check=True)
    monkeypatch.setattr(w, "ROOT", root)
    monkeypatch.setattr(w, "VAULT", vault)
    monkeypatch.setattr(w, "LOG", vault / "harness" / "openro-improve.md")
    monkeypatch.setenv("OPENRO_IMPROVE_TREE", str(tmp_path / "tree"))

    def propose(add, summary="one step"):
        prompts = []

        def ask(model, image, prompt):
            prompts.append(prompt)
            if model == w.REVIEWER:
                return {"approve": True, "why": "fine"}
            return {"change": True, "after": "## Steps", "add": add, "summary": summary}

        monkeypatch.setattr(w, "ask_model", ask)
        w.run(SimpleNamespace(file=WORKFLOW, dry_run=False, repo=root))
        return prompts, subprocess.run(["git", "-C", str(root), "log", "--oneline"], capture_output=True,
                                       text=True).stdout.count("\n")

    return root, propose


@pytest.mark.parametrize("add,summary", [
    (f"- Note that {SECRET}.", "one step"),
    ("- Check the meshes.", f"note that {SECRET}"),
    ("- Mail boss@example.com first.", "one step"),
])
def test_private_edit_never_lands(repo, add, summary):
    root, propose = repo
    before = (root / WORKFLOW).read_text()
    _, commits = propose(add, summary)
    assert commits == 1 and (root / WORKFLOW).read_text() == before


def test_clean_edit_uses_the_radar_note_of_its_stage_and_commits(repo):
    root, propose = repo
    prompts, commits = propose("- Try the bigger layered clothing meshes.")
    assert "Layered clothing now accepts bigger meshes" in prompts[0]
    assert commits == 2 and "bigger layered clothing" in (root / WORKFLOW).read_text()
