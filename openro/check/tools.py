"""Runs the other tools over a game, and says what they find in the same words as the rest.

StyLua tidies the code, Selene looks for names that do not exist, Lune reads what Python cannot, Rojo builds the game,
and the game's own tests run.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .. import build, store, toolbox
from .trees import problem

HERE = Path(__file__).parent
# The first knows everything about Roblox, but Selene fetches that from the internet. The second is ours, for without.
CONFIGS = ("selene.toml", "selene-small.toml")
SAYS = {
    "undefined_variable": ('"{name}" does not exist here, so the code stops with an error at this line.',
                           "write it the same way as where it was made, or make it first with local."),
    "unused_variable": ('"{name}" is made here and never used. Often that is a typing mistake somewhere below.',
                        "use it, or take it out."),
    "unscoped_variables": ('"{name}" was never made with local, so this makes something new for the whole file.',
                           "write local in front of it, or fix the name."),
    "incorrect_standard_library_use": ("Roblox does not have this, or not like this: {message}.",
                                       "look up how it is written: https://create.roblox.com/docs/reference/engine"),
    "duplicate_keys": ("{message}. Only the last one counts.", "take one out, or give it another name."),
}
COLORS = re.compile(r"\x1b\[[0-9;]*m")


def ask(name: str, args: list, folder: Path, wait: int = 300) -> subprocess.CompletedProcess:
    command = [toolbox.need(name), *map(str, args)]
    try:
        return subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=wait, check=False)
    except subprocess.TimeoutExpired:
        raise store.Stop(f"it was still busy after {wait // 60} minutes, so it was stopped.") from None


def missing(name: str, so: str, why, must: bool) -> dict:
    return problem("the tools", 0, 5, f"{name} did not run, so {so}: {why}", "./ro start gets the tools ready.", must)


# ---------------------------------------------------------------- StyLua

def tidy(folder: Path) -> tuple:
    """How many files StyLua changed, and a note when it could not run. It never fails: it only moves spaces around."""
    parts = [name for name in ("src", "tests") if (folder / name).is_dir()]
    before = {path: path.read_bytes() for name in parts for path in (folder / name).rglob("*.luau") if path.is_file()}
    try:
        ask("stylua", parts, folder)
    except (store.Stop, OSError) as why:
        return 0, [missing("StyLua", "the code was not tidied", why, must=False)]
    return sum(path.is_file() and path.read_bytes() != old for path, old in before.items()), []


# ---------------------------------------------------------------- Selene

def names(folder: Path, parts: list) -> list:
    """Names that do not exist or are never used, and Roblox things that are written wrong."""
    try:
        rows = selene(folder, parts)
    except (store.Stop, OSError, ValueError) as why:
        return [missing("Selene", "nobody looked for names that do not exist", why, must=False)]
    out, lines = [], {}
    for row in rows:
        if row.get("type") != "Diagnostic" or row["code"] == "parse_error":
            continue  # Lune reads newer Luau than Selene does, so Lune says which files are broken
        code, must, spot = row["code"], row["severity"] == "Error", row["primary_label"]
        file, at = Path(spot["filename"]).as_posix(), spot["span"]["start_line"]
        if not must and code not in ("unused_variable", "unscoped_variables"):
            continue
        if file not in lines:
            lines[file] = (folder / file).read_text(encoding="utf-8", errors="replace").splitlines()
        message = re.sub(r"\s+", " ", row["message"]).strip().rstrip(".")
        name = (re.findall(r"\w+", message) or ["it"])[0]
        line = lines[file][at] if at < len(lines[file]) else ""
        if code == "unused_variable" and not re.match(rf"\s*local (function )?{re.escape(name)}\b(?!\s*,)", line):
            continue  # a part of something that has to be there, like the first answer of pcall
        message = message[:1].upper() + message[1:160]
        say, fix = SAYS.get(code, ("{message}.", "look at this line again."))
        out.append(problem(file, at + 1, 3 if must else 8, say.format(name=name, message=message), fix, must))
    return out


def selene(folder: Path, parts: list) -> list:
    """What Selene says, one dict for each line. It needs the internet once in a while, and works without."""
    done = None
    for config in CONFIGS:
        done = ask("selene", ["--config", HERE / config, "--display-style=Json2", *parts], folder)
        rows = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
        if any(row.get("type") == "Summary" for row in rows):
            return rows
    raise store.Stop((done.stderr or done.stdout).strip()[-300:] or "it gave no answer.")


# ---------------------------------------------------------------- Lune: is it real code, and what is inside the models

def read(folder: Path, code: list, models: list) -> tuple:
    """(problems, the files Roblox cannot read, whether Lune answered)."""
    found, why = None, "it gave no answer."
    with tempfile.TemporaryDirectory() as temp:
        asked = Path(temp) / "list.json"
        store.write_json(asked, {"code": [str(path) for path in code], "models": [str(path) for path in models]})
        try:
            done = ask("lune", ["run", HERE / "look.luau", asked], folder)
            why = done.stderr.strip()[-300:] or why
            found = json.loads(done.stdout.strip().splitlines()[-1]) if done.stdout.strip() else None
        except (store.Stop, OSError, ValueError) as problem_:
            why = problem_
    if found is None:
        return [missing("Lune", "the code was not tried and no model was opened", why, must=True)], set(), False
    out, broken = [], set()

    def short(path: str) -> str:
        return Path(path).relative_to(folder).as_posix()
    for row in found["wrong"] or []:
        said = re.sub(r"\s+", " ", row["say"].partition("stack traceback")[0])
        line, _, what = said.partition("syntax error: ")[2].partition(": ")
        broken.add(short(row["file"]))
        out.append(unreadable(short(row["file"]), int(line) if line.isdigit() else 1, (what or said).strip()))
    for row in found["scripts"] or []:
        out.append(problem(short(row["file"]), 0, 0, f'There is a script inside this model: {row["name"]}. Nobody sees '
                           "it, and scripts hidden in free models are how games get broken into.", "delete the script "
                           "in Studio and keep the model again: ./ro studio keep. If it has to do something, write "
                           "that in src yourself."))
    for path in found["unread"] or []:
        out.append(problem(short(path), 0, 6, "This model could not be opened, so nobody knows what is inside.",
                           "keep it again from Studio: ./ro studio keep", must=False))
    return out, broken, True


def unreadable(path: str, line: int, why: str) -> dict:
    return problem(path, line, 0, f"Roblox cannot read this code, so nothing in this file runs: {why.rstrip('.')}.",
                   "look at this line and the one above it. Often an end, a bracket or a comma is missing.")


# ---------------------------------------------------------------- Rojo, and the game's own tests

def builds(slug: str) -> list:
    try:
        build.build(slug)
    except store.Stop as why:
        text = COLORS.sub("", str(why))
        said = re.sub(r"\s+", " ", text.partition("build again:")[2] or text).strip()
        return [problem("default.project.json", 0, 0, f"The game cannot be built: {said[-400:]}", "fix that first.")]
    except (OSError, subprocess.SubprocessError) as why:
        return [missing("Rojo", "the game was not built", why, must=True)]
    return []


def tests(folder: Path, only: str = "") -> list:
    """Runs tests/run.luau, which prints FAIL and the reasons for every test file that fails."""
    if not (folder / "tests" / "run.luau").is_file():
        return [problem("tests/run.luau", 0, 9, "This game has no tests, so nobody checked that it does what it "
                        "should.", "copy tests/run.luau from starter, and write one test for every rule.", must=False)]
    try:
        done = ask("lune", ["run", "tests/run.luau", *([only] if only else [])], folder, wait=600)
    except (store.Stop, OSError) as why:
        return [missing("Lune", "the game's own tests did not run", why, must=True)]
    said = COLORS.sub("", done.stdout + "\n" + done.stderr).replace(f"{folder}{os.sep}", "")
    lines = said.splitlines()
    files = {path.name.partition(".")[0]: path.relative_to(folder).as_posix() for path in folder.rglob("*.spec.luau")}
    out = []
    for number, line in enumerate(lines):
        failed = re.match(r"FAIL\s+(.+?): (\d+) of (\d+)", line)
        if failed:
            name, count, all_ = failed.groups()
            first = lines[number + 1].strip() if lines[number + 1:] and lines[number + 1][:2] == "  " else "no reason"
            out.append(problem(files.get(name, f"tests/{name}.spec.luau"), 0, 1, f"{count} of {all_} checks fail. The "
                               f"first: {first[:200]}", "change the game until it passes. Change the test only when "
                               "the rule itself has changed."))
    if done.returncode and not out:
        said = " ".join(line.strip() for line in lines if line.strip())
        out.append(problem("tests/run.luau", 0, 1, f"The tests stopped: {said[-300:] or 'no reason given'}",
                           "fix that first, then check again."))
    return out
