"""A game's code files: which side each one runs on, who it belongs to, and which file a require() means."""

from __future__ import annotations

import json
import os
import posixpath
import re
from pathlib import Path

from . import luau
from .trees import link
from .words import Unreadable

SKIP = {"node_modules", "build", "archive", "verify", "Packages", "ServerPackages", "DevPackages", "__pycache__"}
TESTS = {"tests", "test", "testing", "spec", "specs", "__tests__"}
SIDES = {"serverscriptservice": "server", "serverstorage": "server", "server": "server", "replicatedstorage": "shared",
         "shared": "shared", "startergui": "client", "starterplayer": "client", "starterpack": "client",
         "replicatedfirst": "client", "client": "client", "ui": "client"}
ENDING = re.compile(r"(?:\.(server|client|plugin|story))?\.luau?$", re.I)
BIG = 100_000  # letters. This long and without anything that acts, it is a baked model or a list of numbers.
ACTS = re.compile(r"\b(function|require|getfenv|setfenv|loadstring|GetService)\b")


class File:
    def __init__(self, path: str, code: str, home: tuple | None = None):
        self.path, self.code = path, code
        *folders, last = path.split("/")
        name, self.kind = ENDING.sub("", last), (ENDING.search(last).group(1) or "module").lower()
        self.home = home or tuple(folders if name == "init" else [*folders, name])  # ServerScriptService, Server, Game
        self.side = self._side(folders, last, name)
        self.owner = "core" if "Core" in folders else "game"
        self.problem = None
        try:
            self.tree = luau.read(f"return {self.home[-1]}" if len(code) > BIG and not ACTS.search(code) else code)
        except (Unreadable, RecursionError) as problem:
            self.tree = luau.Node("do", 1, body=[])
            self.problem = (getattr(problem, "line", 1), str(problem))
        self.nodes = link(self.tree)  # everything in it, in reading order
        self.targets = [target for step in self.nodes if step.kind == "assign" for target in step.targets]
        self.changed = {target.name for target in self.targets if target.kind == "name"}  # they get another value later

    def _side(self, folders: list, last: str, name: str) -> str:
        if TESTS & {part.lower() for part in folders} or re.search(r"\.(spec|test)\.luau?$", last, re.I):
            return "test"
        if self.kind in ("server", "client"):
            return self.kind
        return next((SIDES[part.lower()] for part in (*self.home[:4], name) if part.lower() in SIDES), "shared")


def _homes(node: dict, here: tuple, out: dict, needed: list) -> None:
    """Which folder of files goes where in the game, from default.project.json, and which of them have to be there."""
    for name, part in node.items():
        if name == "$path":
            path = posixpath.normpath(str(part.get("optional", ".") if isinstance(part, dict) else part))
            out[path] = here
            needed += [] if isinstance(part, dict) else [path]
        elif isinstance(part, dict) and not name.startswith("$"):
            _homes(part, (*here, name), out, needed)


def code_files(folder: Path):
    for top, folders, names in os.walk(folder):
        folders[:] = sorted(name for name in folders if name not in SKIP and not name.startswith("."))
        for name in sorted(names):
            if ENDING.search(name) and not name.endswith((".d.luau", ".d.lua")):
                yield Path(top) / name


class Place:
    def __init__(self, folder: Path):
        homes, needed = {}, []
        try:
            project = json.loads((folder / "default.project.json").read_text(encoding="utf-8"))
            _homes(project["tree"], (), homes, needed)
        except (OSError, ValueError, KeyError, AttributeError):
            pass  # not a Rojo project: the folder names say enough
        self.gone = [path for path in needed if not (folder / path).exists()]
        self.files, inside = [], []
        for path in code_files(folder):
            name = path.relative_to(folder).as_posix()
            top = max((base for base in homes if name.startswith(base + "/")), key=len, default=None)
            home = None
            if top is not None:
                rest = ENDING.sub("", name[len(top) + 1:]).split("/")
                home = homes[top] + tuple(rest[:-1] if rest[-1] == "init" else rest)
            self.files.append(File(name, path.read_text(encoding="utf-8", errors="replace"), home))
            inside += self.files[-1:] if home else []
        # With a project file we know exactly what goes into the game. The rest are tests and tools of the maker.
        self.live = [file for file in inside or self.files if file.side != "test"]
        self.by_home = {file.home: file for file in self.live}
        spots = [target for file in self.live for target in file.targets if target.kind == "index"]
        # What is written somewhere (x.coins = 5), and tables that fill up while playing (stock[name] = 5).
        self.fields = {spot.key.value for spot in spots if spot.key.kind == "const"}
        self.filled = {getattr(spot.of, "name", None) or getattr(getattr(spot.of, "key", None), "value", None)
                       for spot in spots if spot.key.kind != "const"}
        self.has_core = any(file.owner == "core" and file.side == "server" for file in self.live)

    def on(self, *sides) -> list:
        return [file for file in self.live if file.side in sides]

    def module(self, file: File, asked: str) -> File | None:
        """The file that require(...) loads. `asked` is a text like "../basics/Rules" or a place: script.Parent.Core."""
        if asked.startswith("@self"):
            names = [*file.home, *asked.split("/")[1:]]
        elif "/" in asked:
            names = [] if asked.startswith("@") else list(file.home[:-1])
            for part in asked.split("/"):
                if part == "..":
                    names = names[:-1]
                elif part != "." and not part.startswith("@"):
                    names.append(part)
        else:
            names = []
            for part in asked.split("."):
                if part == "script":
                    names = list(file.home)
                elif part == "Parent":
                    names = names[:-1]
                elif part != "game":
                    names.append(part)
        if tuple(names) in self.by_home:
            return self.by_home[tuple(names)]
        for count in range(min(len(names), 3), 0, -1):  # not there: the only file with the same last names will do
            same = [one for home, one in self.by_home.items() if home[-count:] == tuple(names[-count:])]
            if len(same) == 1:
                return same[0]
        return None
