"""What the guides say about videos is true: their plans can be read, and every name in their table exists on the stage."""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro.video import plan  # noqa: E402

LAUNCH, STAGE = ROOT / "playbook" / "4-launch", ROOT / "openro" / "video" / "stage"
MOODS = ROOT / "starter" / "src" / "shared" / "Core" / "Moods.luau"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class Guides(unittest.TestCase):
    def test_every_plan_in_the_guides_can_be_read(self):
        plans = [(page.name, part) for page in sorted(LAUNCH.glob("*.md"))
                 for part in re.findall(r"```json\n(.*?)```", text(page), re.S) if '"shots"' in part]
        self.assertGreaterEqual(len(plans), 1)
        for page, part in plans:
            with self.subTest(page), tempfile.TemporaryDirectory() as temp, \
                    mock.patch.object(plan, "about", lambda file: {"seconds": 60.0, "sound": True, "wide": 1920, "high": 1080}), \
                    mock.patch.object(plan.voice, "read", lambda *_: (Path("said.wav"), 0.0, 1.5)):
                for name in re.findall(r'"(?:clip|picture|sound|file)": "([^"]+)"', part):
                    (Path(temp) / name).write_bytes(b"")
                file = Path(temp) / "plan.json"
                file.write_text(part, encoding="utf-8")
                self.assertGreaterEqual(plan.read(file)["long"], plan.SHORTEST)

    @unittest.skipUnless((LAUNCH / "stories.md").is_file(), "stories.md consolidated into videos.md")
    def test_every_name_in_the_table_is_on_the_stage(self):
        rows = dict(re.findall(r"^\| `(\w+)` \| (.*) \|$", text(LAUNCH / "stories.md"), re.M))
        def names(row):
            return re.findall(r"`([a-z][a-z-]*)`", rows[row])
        def keys(file, table):
            return set(re.findall(r"^\t(\w+) = \{", re.search(rf"^local {table} = \{{\n(.*?)^\}}", text(STAGE / file), re.S | re.M)[1], re.M))
        self.assertLessEqual(set(names("in")) - {"assets"}, set(re.findall(r"places\.(\w+)", text(STAGE / "Town.luau"))))
        self.assertLessEqual(set(names("light")), set(re.findall(r'^\t\t"(\w+)",$', text(MOODS), re.M)))
        self.assertLessEqual(set(names("weather")), keys("Air.luau", "WEATHER"))
        self.assertLessEqual(set(names("effects")) - {"on"}, set(re.findall(r"EFFECTS\.(\w+)", text(STAGE / "Air.luau"))))
        self.assertLessEqual(set(names("does")) - {"to"}, set(re.findall(r"function MOVES\.(\w+)", text(STAGE / "Moves.luau"))))
        self.assertLessEqual(set(names("face")), keys("Face.luau", "FACES"))
        things = re.search(r"`does`: (.*?)\.", rows["things"])[1]
        self.assertLessEqual(set(re.findall(r"`(\w+)`", things)), set(re.findall(r'"(\w+)"', re.search(r"local DOES = \{(.*?)\}", text(STAGE / "Things.luau"))[1])))
        view, camera = text(STAGE / "View.luau"), rows["camera"]
        for part, table in (("shot", keys("View.luau", "SHOTS")), ("height", set(re.findall(r"(\w+) = -?\d", re.search(r"HEIGHTS = \{(.*?)\}", view)[1])))):
            self.assertLessEqual(set(re.findall(r"`(\w+)`", re.search(rf"`{part}`: (.*?)\.", camera)[1])), table)
        moves = set(re.findall(r"`(\w+)`", re.search(r"`moves`: (.*?)\.", camera)[1])) - {"still"}
        self.assertLessEqual(moves, set(re.findall(r'moves == "(\w+)"', view)))


if __name__ == "__main__":
    unittest.main()
