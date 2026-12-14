import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import workflow_improve as w  # noqa: E402

OLD = "---\ntype: workflow\n---\nOwner, today: \"keep me\"\n\n## Steps\n1. build the game and check it\n"


def test_edits_that_lose_owner_words_or_balloon_are_refused():
    assert w.safe(OLD, OLD.replace('Owner, today: "keep me"\n', "") + "x" * 40) == "removed an owner line or frontmatter"
    assert w.safe(OLD, OLD + "x" * 3000) == "added too much at once"
    assert w.safe(OLD, OLD) == "no change"
    assert w.safe(OLD, OLD + "2. capture it on a phone\n") == ""
