"""Searching Roblox's store, against a stand-in store."""

import contextlib
import io
import json
import sys
import threading
import unittest
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro import find, store  # noqa: E402


def sound(number, title, seconds, maker="ProSoundEffects"):
    return {"asset": {"id": number, "title": title, "durationSeconds": seconds}, "creator": {"name": maker}}


class Find(unittest.TestCase):
    def setUp(self):
        self.answers, self.asked, self.code = {}, [], 200
        test = self

        class Store(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                asked = {name: value[0] for name, value in parse_qs(urlsplit(self.path).query).items()}
                test.asked.append(asked)
                body = json.dumps({"creatorStoreAssets": test.answers.get((asked["query"], asked.get("userId")), [])}).encode()
                self.send_response(test.code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Store)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        old = find.SEARCH
        find.SEARCH = f"http://127.0.0.1:{server.server_port}/search"
        self.addCleanup(setattr, find, "SEARCH", old)

    def run_it(self, *words):
        parser = ArgumentParser()
        find.add_args(parser)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = find.run(parser.parse_args(words))
        return code, out.getvalue()

    def test_sounds_come_only_from_roblox_and_its_partners(self):
        self.answers[("coin", "7462895450")] = [sound(11, "Coin drop", 1), sound(12, "Coin rain", 40)]
        code, said = self.run_it("sound", "coin")
        self.assertEqual(code, 0)
        self.assertIn("11  Coin drop  1 seconds", said)
        self.assertNotIn("Coin rain", said)
        self.assertEqual({one.get("userId") for one in self.asked}, {str(maker) for maker in find.SOUND_MAKERS})

    def test_a_phrase_that_finds_nothing_is_tried_word_by_word(self):
        self.answers[("calm", "7462718749")] = [sound(21, "Calm", 100, "APMOfficial")]
        code, said = self.run_it("music", "calm", "island")
        self.assertEqual(code, 0)
        self.assertIn("21  Calm", said)

    def test_heavy_models_come_last_and_scripts_are_named(self):
        def model(number, name, triangles, scripts=0):
            return {"asset": {"id": number, "name": name, "objectMeshSummary": {"triangles": triangles}, "scriptCount": scripts}}
        self.answers[("tree", None)] = [model(1, "Huge", 900_000), model(2, "Small", 300, 3)]
        said = self.run_it("model", "tree")[1]
        self.assertLess(said.index("Small"), said.index("Huge"))
        self.assertIn("too heavy for phones", said)
        self.assertIn("has 3 scripts", said)

    def test_a_busy_store_is_explained(self):
        self.code = 429
        with self.assertRaisesRegex(store.Stop, "Wait a minute"):
            self.run_it("sound", "coin")

    def test_nothing_found(self):
        self.assertEqual(self.run_it("sound", "zzz")[0], 1)


if __name__ == "__main__":
    unittest.main()
