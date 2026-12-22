"""The guides have to be true: every command in them exists, every link leads somewhere, every page can be found."""

import io
import json
import re
import shlex
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import VERSION, cli  # noqa: E402

SKIP = {"my-games", ".git", ".version-before", ".version-new", "node_modules"}
PAGES = [path for path in sorted(ROOT.rglob("*.md")) if not SKIP & set(path.relative_to(ROOT).parts)]
CODE = [path for path in sorted((ROOT / "openro").rglob("*")) if path.suffix in (".py", ".json", ".luau")]
CLICKS = json.loads((ROOT / "openro" / "clicks.json").read_text(encoding="utf-8"))
WINDOWS_OR_MAC = re.compile(r"C:\\Users\\\w|/Users/\w|/home/\w")


def text(path):
    return path.read_text(encoding="utf-8")


def said(path):
    return str(path.relative_to(ROOT))


def commands(page):
    """Everything written as a command: whole lines in a block, and pieces between backticks (True: only its name is said)."""
    body = text(page)
    blocks = re.findall(r"```(?:sh|powershell)\n(.*?)```", body, re.S)
    found = [(line.strip(), False) for block in blocks for line in block.splitlines()]
    found += [(line, True) for line in re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", body, flags=re.S))]
    return [(re.split(r"\s+#\s|\s*[|>]\s", line)[0], named) for line, named in found if line.startswith(("./ro ", ".\\ro "))
            and line != "./ro <command>"]


def problem(command, named):
    """None when the real program understands it. Words in capitals stand for something the reader fills in."""
    blank = re.search(r"<\w|\b[A-Z][A-Z_]+\b", command)
    words = [re.sub(r"^<.*>$|^[A-Z][A-Z_]*$", "1", word) for word in shlex.split(command)[1:]]
    words = [re.sub(r"^(--\w[\w-]*=)?YEAR-MONTH-DAY$", "2027-01-31", word) for word in words]
    if words[0] == "clicks" and len(words) > 1:
        return None if words[1] in CLICKS else f"there are no clicks called {words[1]}"
    if len(words) == 1:
        return None if words[0] in cli.COMMANDS or words[0].startswith("--") else "there is no such command"
    noise = io.StringIO()
    try:
        with redirect_stderr(noise), redirect_stdout(noise):
            cli.make_parser(words[0]).parse_args(words)
    except SystemExit as end:
        why = noise.getvalue().strip().splitlines()[-1] if end.code else ""
        if (named and "arguments are required" in why) or (blank and "invalid choice" in why):
            return None
        return why or None
    return None


class Guides(unittest.TestCase):
    def test_every_command_exists(self):
        wrong = [f"{said(page)}: {command}\n    {why}" for page in PAGES for command, named in commands(page)
                 for why in [problem(command, named)] if why]
        self.assertFalse(wrong, "\n" + "\n".join(wrong))

    def test_every_command_explains_itself(self):
        for name in cli.COMMANDS:
            with self.subTest(command=name):
                with redirect_stdout(io.StringIO()) as said, self.assertRaises(SystemExit) as end:
                    cli.make_parser(name).parse_args([name, "--help"])
                self.assertEqual(end.exception.code, 0)
                self.assertIn(f"usage: ./ro {name}", said.getvalue())

    def test_every_command_a_tool_suggests_exists(self):
        wrong = []
        for path in CODE:
            for name, rest in re.findall(r"\./ro ([a-z-]+)((?: [a-z-]+)?)", text(path)):
                if name not in cli.COMMANDS and name != "without":
                    wrong.append(f"{said(path)}: ./ro {name}")
                elif name == "clicks" and rest.strip() and rest.strip() not in CLICKS:
                    wrong.append(f"{said(path)}: ./ro clicks{rest}")
        self.assertFalse(wrong, "\n" + "\n".join(wrong))

    def test_every_link_leads_somewhere(self):
        wrong = []
        for page in PAGES:
            for link in re.findall(r"\]\(([^)\s]+)\)", text(page)):
                if re.match(r"[a-z]+:", link):
                    continue
                name, _, place = link.partition("#")
                target = (page.parent / name).resolve() if name else page
                if not target.exists():
                    wrong.append(f"{said(page)}: {link}")
                elif place and target.suffix == ".md":
                    heads = [re.sub(r"[^\w\- ]", "", head).strip().lower().replace(" ", "-")
                             for head in re.findall(r"^#+ (.+)$", text(target), re.M)]
                    if place not in heads:
                        wrong.append(f"{said(page)}: {link}")
        self.assertFalse(wrong, "\n" + "\n".join(wrong))

    def test_every_guide_says_when_to_open_it_and_can_be_found(self):
        linked = {(page.parent / link.partition("#")[0]).resolve() for page in PAGES
                  for link in re.findall(r"\]\(([^)\s]+)\)", text(page)) if not re.match(r"[a-z]+:|#", link)}
        for page in PAGES:
            if page.is_relative_to(ROOT / "playbook") and page.name not in ("PLAYBOOK.md", "README.md"):
                with self.subTest(page=said(page)):
                    self.assertRegex(text(page), r"\A# .+\n\n\*\*Open this when\*\* .+\n\*\*Done when\*\* ")
                    self.assertIn(page.resolve(), linked, "no other page leads here")

    def test_the_rules_stay_short_enough_to_be_read(self):
        self.assertLess(len(text(ROOT / "AGENTS.md").splitlines()), 200)
        self.assertEqual(text(ROOT / "CLAUDE.md").strip(), "@AGENTS.md")

    def test_the_newest_change_is_written_down(self):
        self.assertEqual(re.search(r"^## (?:v|\[)?([\d.]+)", text(ROOT / "CHANGELOG.md"), re.M)[1], VERSION)

    def test_nothing_from_somebodys_own_computer_is_left(self):
        for path in PAGES + CODE:
            with self.subTest(path=said(path)):
                self.assertIsNone(WINDOWS_OR_MAC.search(text(path)))
                self.assertFalse("python3 openro" in text(path), "write ./ro instead")


if __name__ == "__main__":
    unittest.main()