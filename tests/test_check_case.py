"""What the tests of `./ro check` start with: a small game in a temporary folder, with one thing put into it."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import check  # noqa: E402

PROJECT = """{ "name": "test", "tree": { "$className": "DataModel",
	"ReplicatedStorage": { "Shared": { "$path": "src/shared" } },
	"ServerScriptService": { "Server": { "$path": "src/server" } },
	"StarterPlayer": { "StarterPlayerScripts": { "Client": { "$path": "src/client" } } } } }
"""
GAME = """local GameConfig = require(game:GetService("ReplicatedStorage").Shared.GameConfig)
local core
{before}
return {{
	newSave = function() return {{ coins = 0, potions = 0, hats = {{}}, pets = {{}}, version = 1 }} end,
	{fix}
	view = function(session) return {{ now = core.time(), coins = session.save.coins, all = GameConfig.hats }} end,
	start = function(given) core = given end,
	requests = {{ {requests} }},
	products = {{ {products} }},
	passes = {{ {passes} }},
}}
"""
CONFIG = """return {{
	name = "Hat Hill",
	currencies = {{ "coins" }},
	hats = {{ red = {{ price = 50 }}, gold = {{ price = 500 }} }},
	potion = {{ price = 10 }},
	codes = {{ WELCOME = 100 }},
	animals = {{ "cat", "dog", "fox" }},
	reward = 25,
	shop = {{ {shop} }},
	messages = {{}},
	sounds = {{ {sounds} }},
}}
"""
PARTS = {
    "before": "", "fix": "", "requests": "", "passes": "", "shop": "", "sounds": "",
    "products": "coinPack = function(session) session.save.coins += 500 end",  # so coins can be bought with Robux
    "ids": "passes = {}, products = { coinPack = 11 }",
    "client": "return { start = function(core) end }",
}
NO_SHOP = {"products": "", "ids": "passes = {}, products = {}"}


class Case(unittest.TestCase):
    def folder(self, files: dict) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for name, text in files.items():
            path = Path(temp.name) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return Path(temp.name)

    def game(self, files: dict | None = None, **parts) -> Path:
        """A whole game. `parts` are put into its files, `files` are written as they are."""
        self.assertLessEqual(set(parts), set(PARTS))
        parts = {**PARTS, **parts}
        return self.folder({
            "default.project.json": PROJECT, "src/server/Core/init.luau": "return { start = function() end }\n",
            "src/server/Game/init.luau": GAME.format(**parts), "src/shared/GameConfig.luau": CONFIG.format(**parts),
            "src/shared/ProductIds.luau": f"return {{ {parts['ids']} }}\n", "src/client/Game/init.luau": parts["client"],
            **(files or {})})

    def finds(self, words: str, folder: Path, must: bool = True) -> dict:
        """One thing and nothing else, and it says this."""
        rows = check.problems(folder)
        self.assertEqual([must], [row["must"] for row in rows], rows)
        self.assertIn(words, rows[0]["say"])
        self.assertTrue(rows[0]["fix"])
        return rows[0]

    def catches(self, words: str, files: dict | None = None, **parts) -> dict:
        return self.finds(words, self.game(files, **parts))

    def hints(self, words: str, files: dict | None = None, **parts) -> dict:
        return self.finds(words, self.game(files, **parts), must=False)

    def quiet(self, files: dict | None = None, **parts) -> None:
        self.quiet_folder(self.game(files, **parts))

    def quiet_folder(self, folder: Path) -> None:
        self.assertEqual([], check.problems(folder))
