import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import live_diff  # noqa: E402

PLACE = """<roblox version="4">
<Item class="ReplicatedStorage"><Properties><string name="Name">ReplicatedStorage</string></Properties>
 <Item class="Folder"><Properties><string name="Name">Shared</string></Properties>
  <Item class="ModuleScript"><Properties><string name="Name">Gems</string>
   <ProtectedString name="Source"><![CDATA[return 1\r\n]]></ProtectedString></Properties></Item>
 </Item>
</Item>
<Item class="ServerStorage"><Properties><string name="Name">ServerStorage</string></Properties></Item>
</roblox>"""


class LiveDiffTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.place = Path(folder.name) / "build.rbxlx"
        self.place.write_text(PLACE)

    def test_reads_scripts_by_path_ignoring_line_endings(self):
        path = "ReplicatedStorage/Shared/Gems"
        self.assertEqual(live_diff.build_scripts(self.place), Counter({(path, live_diff.source_hash("return 1\n")): 1}))

    def test_names_what_differs_and_what_is_on_one_side_only(self):
        build = Counter([("a", 1), ("b", 2), ("new", 3)])
        live = Counter([("a", 1), ("b", 9), ("theirs", 4)])
        self.assertEqual(live_diff.compare(build, live),
                         {"differ": ["b"], "only in build": ["new"], "only live": ["theirs"]})

    def test_leaves_out_the_engines_own_player_scripts(self):
        own = "StarterPlayer/StarterPlayerScripts/PlayerModule/CameraModule"
        self.assertEqual(live_diff.compare(Counter(), Counter([(own, 1)]))["only live"], [])
        self.assertEqual(live_diff.compare(Counter([(own, 2)]), Counter([(own, 1)]))["differ"], [own])

    def test_reads_the_answer_the_engine_returns(self):
        reply = json.dumps({"version": 7, "scripts": [["a", 1]]})

        def fake_run(universe, place, script, version, timeout):
            self.assertNotIn("SavePlaceAsync", script)
            print("COMPLETE", json.dumps([reply]))
            return 0

        with mock.patch.object(live_diff.roblox_cloud, "run", fake_run):
            self.assertEqual(live_diff.live_scripts(1, 2, None), (7, Counter([("a", 1)])))


if __name__ == "__main__":
    unittest.main()
