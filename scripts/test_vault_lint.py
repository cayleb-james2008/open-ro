"""Tests for scripts/vault_lint.py, in the style of the other scripts/test_*.py.

Run with pytest (python3 -m pytest -q scripts/test_vault_lint.py, as CI does)
or directly: python3 scripts/test_vault_lint.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vault_lint as vl


def make_vault(root: Path) -> Path:
    (root / "playbook").mkdir(parents=True)
    (root / "decisions").mkdir(parents=True)
    (root / "Home.md").write_text(
        "# Home\n\n[note](playbook/note.md) and [missing](missing.md)\n",
        encoding="utf-8",
    )
    (root / "playbook" / "note.md").write_text(
        "---\ntype: workflow\nstatus: active\nupdated: 2026-12-12\n---\n\n# Note\n",
        encoding="utf-8",
    )
    (root / "decisions" / "ART-001-test.md").write_text(
        "---\ntype: decision\nstatus: accepted\nupdated: 2026-12-11\n---\n\n# ART-001\n\n- Date: 2026-12-11\n",
        encoding="utf-8",
    )
    (root / "Methods.base").write_text(
        'filters:\n  and:\n    - file.ext == "md"\nviews:\n'
        '  - type: table\n    name: "All"\n',
        encoding="utf-8",
    )
    return root


def test_broken_relative_link_fails_then_passes_when_fixed():
    with tempfile.TemporaryDirectory() as td:
        root = make_vault(Path(td))
        problems = vl.lint(root)
        assert any("missing.md" in p for p in problems), problems
        (root / "Home.md").write_text(
            "# Home\n\n[note](playbook/note.md)\n", encoding="utf-8"
        )
        assert vl.lint(root) == []


def test_missing_frontmatter_fails():
    with tempfile.TemporaryDirectory() as td:
        root = make_vault(Path(td))
        (root / "playbook" / "note.md").write_text("# Note\n\nNo frontmatter.\n", encoding="utf-8")
        (root / "decisions" / "ART-001-test.md").write_text(
            "---\ntype: decision\nstatus: accepted\n---\n\n# ART-001\n",
            encoding="utf-8",
        )
        problems = vl.lint(root)
        assert any("playbook/note.md" in p and "frontmatter" in p for p in problems), problems
        assert any("ART-001-test.md" in p and "updated" in p for p in problems), problems


def test_unparseable_base_fails():
    with tempfile.TemporaryDirectory() as td:
        root = make_vault(Path(td))
        (root / "Bad.base").write_text("filters\n\tand: nope\n", encoding="utf-8")
        problems = vl.lint(root)
        assert any("Bad.base" in p for p in problems), problems
        (root / "Bad.base").write_text("filters:\n  and:\n    - file.ext == \"md\"\n", encoding="utf-8")
        assert not any("Bad.base" in p for p in vl.lint(root))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        demo = make_vault(Path(td))
        planted = vl.lint(demo)
        print(f"planted broken link -> {planted}")
        assert any("missing.md" in p for p in planted)
        (demo / "Home.md").write_text("# Home\n\n[note](playbook/note.md)\n", encoding="utf-8")
        fixed = vl.lint(demo)
        print(f"after fix -> {fixed or 'no problems'}")
        assert fixed == []
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
    print(f"test_vault_lint: {len(tests)} passed")