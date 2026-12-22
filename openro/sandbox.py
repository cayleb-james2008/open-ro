"""The agent programs the computer can start by itself, each held in so that it may only write in my-games.

Only agents where that can be done are here. The private folder (the spending limit, the spending record, the keys) is
never handed to them.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import store


def _claude_path(path: Path) -> str:
    """An absolute folder as Claude Code writes it in a rule: two slashes in front, and a Windows drive as a folder."""
    text = path.resolve().as_posix()
    if len(text) > 1 and text[1] == ":":
        text = "/" + text[0].lower() + text[2:]
    return "/" + text + "/**"


def _claude(ask: str, private: Path) -> list[str]:
    """Nothing is asked and nothing is assumed: what is not listed here is refused.

    The person's own settings are left out, because an "always allow" from a chat would open everything again. ./ro
    itself runs as the person, so it still reaches the keys; it refuses to change them or a limit while a round works.
    """
    games = store.games_home().resolve()
    inside = store.ROOT.resolve() in games.parents
    edit = f"Edit(/{games.relative_to(store.ROOT.resolve()).as_posix()}/**)" if inside else f"Edit({_claude_path(games)})"
    settings = private / "round-settings.json"
    store.write_json(settings, {"permissions": {"blockReadsOutsideWorkingDirectories": True,
                                                "blockWritesOutsideWorkingDirectories": True}})
    shells = ["Bash", "PowerShell"] if os.name == "nt" else ["Bash"]
    return ["-p", ask, "--permission-mode", "dontAsk", "--setting-sources", "", "--strict-mcp-config",
            "--settings", str(settings), "--tools", ",".join([*shells, "Read", "Edit", "Write", "Glob", "Grep"]),
            *([] if inside else ["--add-dir", str(games)]),
            "--allowedTools", "Bash(./ro *)", "PowerShell(./ro *)", edit,
            "--disallowedTools", f"Read({_claude_path(private)})", f"Edit({_claude_path(private)})"]


def _toml(text: str) -> str:
    """Single quotes where possible: Windows hands double quotes on badly."""
    return f"'{text}'" if "'" not in text else json.dumps(text)


def _codex(ask: str, private: Path) -> list[str]:
    """Its own sandbox, with our rules only: read the computer, write my-games, never the private folder, no internet.

    Nothing can be approved, so nothing leaves the sandbox. Where the computer cannot enforce this, codex refuses to run.
    """
    games = store.games_home().resolve()
    rules = {":root": "read", str(games): "write", str(private.resolve()): "deny"}
    temporary = Path(os.environ.get("TMPDIR") or "/tmp").resolve()
    if not any(temporary in path.resolve().parents for path in (store.ROOT, private)):
        rules.update({":tmpdir": "write"})
    table = "{" + ", ".join(f"{_toml(path)}={_toml(right)}" for path, right in rules.items()) + "}"
    return ["exec", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
            "-c", "approval_policy='never'", "-c", "default_permissions='openro-round'",
            "-c", f"permissions.openro-round.filesystem={table}",
            "-c", "permissions.openro-round.network.enabled=false", ask]


AGENTS = {"claude": _claude, "codex": _codex}
# codex gets no keys and no internet, so inside its round nothing can go online and nothing can be spent.
WITHOUT_KEYS = ("codex",)
