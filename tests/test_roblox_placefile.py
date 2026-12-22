"""Looking inside real place files: what cannot be published from here is found, whoever saved the file."""

import base64
import os
import unittest
from unittest import mock

from test_roblox_case import PLACE, REAL_BUILD, REAL_KINDS, Versions

from openro import build, store, toolbox
from openro.roblox import placefile

HERE = {name: toolbox.find(name) for name in ("lune", "rojo")}  # before the private folder is another one
ONLY_STUDIO = ("PartOperation", "UnionOperation", "NegateOperation", "IntersectOperation", "SurfaceAppearance",
               "EditableImage", "EditableMesh", "BaseWrap", "WrapLayer", "WrapTarget", "WrapDeformer")
UNION = """PHJvYmxveCGJ/w0KGgoAAAMAAAADAAAAAAAAAAAAAABJTlNUGAAAABYAAAAAAAAA8AcBAAAABQAAAE1vZGVsAAEAAAAAAAACSU5TVCEAAAAfAAAAAAAA
APAQAAAAAA4AAABVbmlvbk9wZXJhdGlvbgABAAAAAAAAAElOU1QdAAAAGwAAAAAAAADwDAIAAAAJAAAAV29ya3NwYWNlAQEAAAAAAAAEAVBST1AYAAAAFgAA
AAAAAADwBwEAAAAEAAAATmFtZQEFAAAASG91c2VQUk9QFwAAABUAAAAAAAAA8AYAAAAABAAAAE5hbWUBBAAAAFJvb2ZQUk9QHAAAABoAAAAAAAAA8AsCAAAA
BAAAAE5hbWUBCQAAAFdvcmtzcGFjZVBSTlQSAAAAHQAAAAAAAAA4AAMAAQAiAgIOAGAAAAACAgVFTkQAAAAAAAkAAAAAAAAAPC9yb2Jsb3g+"""
UNION_SAVED_BY_STUDIO = """PHJvYmxveCGJ/w0KGgoAAAMAAAADAAAAAAAAAAAAAABJTlNUHwAAABYAAAAAAAAAKLUv/QBosQAAAQAAAAUAAABNb2RlbAABAAAAAAAAAklO
U1QoAAAAHwAAAAAAAAAotS/9AGj5AAAAAAAADgAAAFVuaW9uT3BlcmF0aW9uAAEAAAAAAAAASU5TVCQAAAAbAAAAAAAAACi1L/0AaNkAAAIAAAAJAAAAV29y
a3NwYWNlAQEAAAAAAAAEAVBST1AfAAAAFgAAAAAAAAAotS/9AGixAAABAAAABAAAAE5hbWUBBQAAAEhvdXNlUFJPUB4AAAAVAAAAAAAAACi1L/0AaKkAAAAA
AAAEAAAATmFtZQEEAAAAUm9vZlBST1AjAAAAGgAAAAAAAAAotS/9AGjRAAACAAAABAAAAE5hbWUBCQAAAFdvcmtzcGFjZVBSTlQZAAAAHQAAAAAAAAAotS/9
AGiFAAASAQKEMCEAqf8VAwEAHBgCRU5EAAAAAAAJAAAAAAAAADwvcm9ibG94Pg=="""


class RealTools(Versions):
    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(placefile, "kinds", REAL_KINDS), mock.patch.object(build, "build", REAL_BUILD),
                      mock.patch.object(toolbox, "need", HERE.__getitem__)):
            patch.start()
            self.addCleanup(patch.stop)


@unittest.skipUnless(HERE["lune"] or os.environ.get("CI"), "run ./ro start first")
class RealFiles(RealTools):
    def test_things_only_studio_can_update_are_refused_with_the_way_out(self):
        for text in (UNION, UNION_SAVED_BY_STUDIO):
            said = self.do(f"publish --file {self.file('house.rbxl', base64.b64decode(text))}", 1)
            self.assertIn("Workspace.House.Roof", said)
            self.assertIn("Publish As", said)
        self.assertEqual(set(placefile.ONLY_STUDIO), set(ONLY_STUDIO))
        for kind in ONLY_STUDIO:
            thing = f'<roblox version="4"><Item class="Workspace" referent="0"><Item class="{kind}" referent="1"/></Item></roblox>'
            with self.subTest(kind=kind):
                self.assertIn("Two ways on", self.do(f"publish --file {self.file('a.rbxlx', thing)}", 1))
        self.assertEqual(self.there(), [])

    def test_the_word_in_a_script_does_not_count(self):
        script = ('<roblox version="4"><Item class="Workspace" referent="0"><Item class="Script" referent="1"><Properties>'
                  '<string name="Source"><![CDATA[print("<Item class=\'UnionOperation\'>")]]></string></Properties></Item>'
                  "</Item></roblox>")
        self.do(f"publish --file {self.file('fine.rbxlx', script)}")
        self.assertEqual(len(self.there()), 1)

    def test_a_single_model_or_a_broken_file_is_not_a_game(self):
        model = '<roblox version="4"><Item class="Model" referent="0"/></roblox>'
        self.assertIn("not a whole game", self.do(f"publish --file {self.file('tree.rbxmx', model)}", 1))
        self.assertIn("cannot be read", self.do(f"publish --file {self.file('cut.rbxl', PLACE + b'cut off')}", 1))


@unittest.skipUnless(all(HERE.values()) or os.environ.get("CI"), "run ./ro start first")
class RealBuild(RealTools):
    """What counts is what is in the files. The clock of a computer can be coarse, wrong, or moved by a copy."""

    def setUp(self):
        super().setUp()
        self.folder = store.game_dir("lemon-island") / "project"
        store.write_json(self.folder / "default.project.json", {"name": "Lemon Island", "tree": {
            "$className": "DataModel", "Workspace": {"$className": "Workspace"},
            "ReplicatedStorage": {"$className": "ReplicatedStorage", "Shared": {"$path": "src/shared"}}}})
        self.script = self.folder / "src/shared/Game.luau"
        self.script.write_text("return 1", encoding="utf-8")
        self.do("build")

    def same_time(self, *paths) -> None:
        for path in (*paths, self.folder / "src/shared", build.place_file("lemon-island")):
            os.utime(path, (1_700_000_000, 1_700_000_000))

    def test_the_same_files_can_be_published_whatever_the_clock_says(self):
        os.utime(self.script, (2_000_000_000, 2_000_000_000))
        self.do("publish")
        self.assertEqual(len(self.there()), 1)
        self.assertFalse((self.folder / "build/new.rbxl").exists())

    def test_a_change_is_seen_even_when_every_time_is_the_same(self):
        self.script.write_text("return 2", encoding="utf-8")
        self.same_time(self.script)
        self.assertIn("./ro play lemon-island", self.do("publish", 1))
        self.script.write_text("return 1", encoding="utf-8")
        self.do("publish")
        self.script.unlink()
        self.same_time()
        self.assertIn("./ro play lemon-island", self.do("publish", 1), "a file that was removed is a change too")
        self.assertEqual(len(self.there()), 1)

    def test_something_saved_in_studio_is_not_published_by_accident(self):
        with build.place_file("lemon-island").open("ab") as place:
            place.write(b" ")
        self.same_time(self.script)
        self.assertIn("something was saved in Studio", self.do("publish", 1))
        self.assertEqual(self.there(), [])


if __name__ == "__main__":
    unittest.main()
