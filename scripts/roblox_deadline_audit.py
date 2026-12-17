#!/usr/bin/env python3
"""Static audit of Luau code against the 2027 Roblox API deadlines in SCOPE.md.

Findings (all severity "error"):
  GET_PRODUCT_INFO_PRODUCT_ID (2027-01-21)
      GetProductInfoAsync (or GetProductInfo) stops populating ProductId, so
      reading .ProductId / ["ProductId"] from its result breaks; use the input
      ID instead. ProcessReceipt receipt ProductId is unaffected and never
      flagged unless the variable was bound to a GetProductInfoAsync result.
  CLIENT_CROSS_PLAYER_BUNDLE_CHECK (2027-01-15)
      Client PlayerOwnsBundleAsync restricted to Players.LocalPlayer (or a
      local alias of it); cross-player checks belong on the server.
  CLIENT_CHARACTER_DESTROY (2027-01-12)
      Workspace.RejectCharacterDeletions: client code must never Destroy() a
      Character (directly, through a bound variable, or from CharacterAdded).

Comments and string literals are stripped before matching, so they never
false-positive. Like scripts/server_safety_audit.py it reads names and
tokens, not types: a value routed through a table, attribute or callback
stored for later is not followed. A clean result is not a proof.

    python3 scripts/roblox_deadline_audit.py audit --game-root DIR --json
    python3 scripts/roblox_deadline_audit.py audit --all-active --json
"""

from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "node_modules", "build", "archive", "verify", "Packages",
             "ServerPackages", "DevPackages", "tests", "test", "__pycache__"}
CLIENT_PATH = re.compile(
    r"(^|/)(client|ui|startergui|starterplayer\w*|replicatedfirst)/|\.client\.luau?$", re.I)
GETINFO_NAMES = {"GetProductInfoAsync", "GetProductInfo"}
TOKEN_RE = re.compile(
    r"[A-Za-z_]\w*|\d[\w.]*|\"[^\"\\\n]*\"|'[^'\\\n]*'"
    r"|\.\.\.|==|~=|<=|>=|::|//|\+=|-=|\*=|/=|%=|\.\.=|->|[^\s]")
ALIAS_RE = re.compile(
    r"(?<![\w.])([A-Za-z_]\w*)\s*=(?!=)\s*(?:game\s*\.\s*)?Players\s*\.\s*LocalPlayer\b")
LOCALPLAYER_RE = re.compile(
    r"(?:game\s*\.\s*)?Players\s*\.\s*LocalPlayer|LocalPlayer|localPlayer"
    r"|game\s*:\s*GetService\s*\([^)]*\)\s*\.\s*LocalPlayer")
CONTINUATION = {",", "(", "{", "[", ".", ":", "..", "+", "-", "*", "/", "%", "^",
                "=", "==", "~=", "<", ">", "<=", ">=", "//", "and", "or", "not",
                "then", "do", "function", "return", "#", "+=", "-=", "*=", "/=",
                "%=", "..=", "->", "::"}
KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function",
            "if", "in", "local", "nil", "not", "or", "repeat", "return", "then",
            "true", "until", "while", "continue", "export", "type"}

RULES = {
    "GET_PRODUCT_INFO_PRODUCT_ID": (
        "2027-01-21",
        "GetProductInfoAsync stops populating ProductId on 2027-01-21; use the "
        "input ID passed to GetProductInfoAsync instead of reading .ProductId "
        "from its result (ProcessReceipt receipt ProductId is unaffected)."),
    "CLIENT_CROSS_PLAYER_BUNDLE_CHECK": (
        "2027-01-15",
        "Client PlayerOwnsBundleAsync only allows Players.LocalPlayer from "
        "2027-01-15; run cross-player bundle checks on the server."),
    "CLIENT_CHARACTER_DESTROY": (
        "2027-01-12",
        "RejectCharacterDeletions is enabled on 2027-01-12; never Destroy() a "
        "Character from client code - move teardown to the server."),
}


def is_client_path(rel_path: str) -> bool:
    return bool(CLIENT_PATH.search(str(rel_path).replace("\\", "/")))


def strip_luau(text: str) -> str:
    """Blank Luau comments and string literals, preserving newlines and length.

    A short string whose content is exactly ProductId is kept, so the
    ["ProductId"] access form stays recognisable after stripping.
    """
    out = list(text)
    n = len(text)

    def blank(a: int, b: int) -> None:
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    def long_bracket_end(i: int) -> int | None:
        """End index (exclusive) of the long bracket opening at i, or None."""
        if text[i] != "[":
            return None
        j = i + 1
        while j < n and text[j] == "=":
            j += 1
        if j >= n or text[j] != "[":
            return None
        closer = "]" + "=" * (j - i - 1) + "]"
        k = text.find(closer, j + 1)
        return n if k < 0 else k + len(closer)

    i = 0
    while i < n:
        if text.startswith("--", i):
            end = long_bracket_end(i + 2) if i + 2 < n and text[i + 2] == "[" else None
            if end is not None:
                blank(i, end)
                i = end
            else:
                eol = text.find("\n", i)
                if eol < 0:
                    eol = n
                blank(i, eol)
                i = eol
        elif text[i] == "[":
            end = long_bracket_end(i)
            if end is not None:
                blank(i, end)
                i = end
            else:
                i += 1
        elif text[i] in "\"'":
            quote = text[i]
            j = i + 1
            while j < n and text[j] != "\n":
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == quote:
                    break
                j += 1
            close = j + 1 if j < n and text[j] == quote else j
            if text[i + 1:j] != "ProductId":
                blank(i, close)
            i = close
        elif text[i] == "`":
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "`":
                    break
                j += 1
            close = j + 1 if j < n else n
            blank(i, close)
            i = close
        else:
            i += 1
    return "".join(out)


class Tok:
    __slots__ = ("v", "line", "start", "end")

    def __init__(self, v: str, line: int, start: int, end: int):
        self.v, self.line, self.start, self.end = v, line, start, end

    @property
    def is_name(self) -> bool:
        return self.v[:1].isalpha() or self.v[:1] == "_"


def tokenize(stripped: str) -> list[Tok]:
    newlines = [m.start() for m in re.finditer("\n", stripped)]
    toks = [Tok(m.group(), bisect.bisect_right(newlines, m.start()) + 1,
                m.start(), m.end()) for m in TOKEN_RE.finditer(stripped)]
    last_line = toks[-1].line if toks else 1
    toks += [Tok("", last_line, len(stripped), len(stripped))] * 4
    return toks


def bracket_pairs(toks: list[Tok]) -> dict[int, int]:
    pairs: dict[int, int] = {}
    stack: list[tuple[str, int]] = []
    opening = {"(": ")", "{": "}", "[": "]"}
    closers = {v: k for k, v in opening.items()}
    for i, tok in enumerate(toks):
        if tok.v in opening:
            stack.append((tok.v, i))
        elif tok.v in closers and stack and stack[-1][0] == closers[tok.v]:
            _, opened = stack.pop()
            pairs[opened] = i
            pairs[i] = opened
    return pairs


def block_ends(toks: list[Tok]) -> dict[int, int]:
    """Map each block opener token index to its matching end/until index."""
    ends: dict[int, int] = {}
    stack: list[tuple[str, int]] = []
    for i, tok in enumerate(toks):
        v = tok.v
        if v in ("function", "if", "for", "while", "repeat"):
            stack.append((v, i))
        elif v == "do":
            if not stack or stack[-1][0] not in ("while", "for"):
                stack.append((v, i))
        elif v == "end" and stack:
            ends[stack.pop()[1]] = i
        elif v == "until" and stack:
            ends[stack.pop()[1]] = i
    return ends


def param_names(toks: list[Tok], pairs: dict[int, int], open_paren: int) -> list[str]:
    close = pairs.get(open_paren)
    if close is None:
        return []
    names: list[str] = []
    depth = 0
    for k in range(open_paren + 1, close):
        v = toks[k].v
        if v in ("(", "{", "["):
            depth += 1
        elif v in (")", "}", "]"):
            depth -= 1
        elif depth == 0 and toks[k].is_name and toks[k - 1].v in ("(", ","):
            names.append(v)
    return names


def character_added_params(toks: list[Tok], pairs: dict[int, int]) -> dict[int, str]:
    """Map inline CharacterAdded:Connect(function(p)...) function tokens to p."""
    result: dict[int, str] = {}
    for i, tok in enumerate(toks):
        if tok.v != "CharacterAdded":
            continue
        if toks[i + 1].v not in (":", ".") or toks[i + 2].v != "Connect":
            continue
        if toks[i + 3].v != "(" or toks[i + 4].v != "function" or toks[i + 5].v != "(":
            continue
        params = param_names(toks, pairs, i + 5)
        if params:
            result[i + 4] = params[0]
    return result


class Scope:
    """One lexical scope: name -> [bound_to_getinfo_result, bound_to_character]."""

    def __init__(self):
        self.vars: dict[str, list[bool]] = {}

    def lookup(self, name: str) -> list[bool]:
        return self.vars.get(name, [False, False])


def rhs_extent(toks: list[Tok], start: int) -> int:
    """First token index after the RHS starting at start (heuristic statements)."""
    depth = 0
    j = start
    while j < len(toks) - 4:
        v = toks[j].v
        if depth == 0 and j > start:
            if v in (";", "local", "end", "until", "else", "elseif", "return"):
                break
            prev = toks[j - 1]
            if toks[j].line > prev.line and prev.v not in CONTINUATION \
                    and v not in CONTINUATION:
                break
        if v in ("(", "{", "["):
            depth += 1
        elif v in (")", "}", "]"):
            depth -= 1
        j += 1
    return j


def top_level_segments(toks: list[Tok], start: int, end: int) -> list[tuple[int, int]]:
    segments: list[tuple[int, int]] = []
    depth = 0
    seg_start = start
    for k in range(start, end):
        v = toks[k].v
        if v in ("(", "{", "["):
            depth += 1
        elif v in (")", "}", "]"):
            depth -= 1
        elif v == "," and depth == 0:
            segments.append((seg_start, k))
            seg_start = k + 1
    segments.append((seg_start, end))
    return [s for s in segments if s[0] < s[1]]


def segment_bound_names(toks: list[Tok], names: list[str], start: int, end: int,
                        *, pcall_wrap: bool) -> tuple[list[str], list[str]]:
    """(getinfo-bound names, character-bound names) for one assignment RHS."""
    if pcall_wrap:
        bound = names[1:] if len(names) >= 2 else []
        has_char = any(toks[k].v == "." and toks[k + 1].v == "Character"
                       for k in range(start, end - 1))
        return bound if any(toks[k].v in GETINFO_NAMES and toks[k + 1].v == "("
                            for k in range(start, end)) else [], \
            bound if has_char else []
    getinfo_bound: list[str] = []
    char_bound: list[str] = []
    for idx, (a, b) in enumerate(top_level_segments(toks, start, end)):
        if idx >= len(names):
            break
        depth = 0
        has_getinfo = False
        has_clone = False
        has_char_end = False
        for k in range(a, b):
            v = toks[k].v
            if v in ("(", "{", "["):
                depth += 1
            elif v in (")", "}", "]"):
                depth -= 1
            elif v in GETINFO_NAMES and depth == 0 and toks[k + 1].v == "(":
                has_getinfo = True
            elif v == ":" and toks[k + 1].v == "Clone" and toks[k + 2].v == "(":
                has_clone = True
            elif v == "." and toks[k + 1].v == "Character" \
                    and toks[k + 2].v not in (":", "."):
                has_char_end = True
        if has_getinfo:
            getinfo_bound.append(names[idx])
        if has_char_end and not has_clone:
            char_bound.append(names[idx])
    return getinfo_bound, char_bound


def audit_source(rel_path: str, text: str) -> list[dict]:
    rel = str(rel_path).replace("\\", "/")
    client = is_client_path(rel)
    stripped = strip_luau(text)
    toks = tokenize(stripped)
    pairs = bracket_pairs(toks)
    ends = block_ends(toks)
    closer_to_opener = {close: opened for opened, close in ends.items()}
    charadded = character_added_params(toks, pairs)
    aliases = set(ALIAS_RE.findall(stripped))
    orig_lines = text.splitlines()
    findings: list[dict] = []
    flagged: set[tuple[str, int]] = set()

    def flag(rule: str, tok_idx: int) -> None:
        key = (rule, tok_idx)
        if key in flagged:
            return
        flagged.add(key)
        deadline, hint = RULES[rule]
        line = toks[tok_idx].line
        snippet = orig_lines[line - 1].strip()[:200] if 0 < line <= len(orig_lines) else ""
        findings.append({"rule": rule, "deadline": deadline, "severity": "error",
                         "file": rel, "line": line, "snippet": snippet, "hint": hint,
                         "_tok": tok_idx})

    def is_product_id_str(idx: int) -> bool:
        v = toks[idx].v
        return len(v) >= 2 and v[0] in "\"'" and v[1:-1] == "ProductId"

    scopes: list[Scope] = [Scope()]

    def lookup(name: str) -> list[bool]:
        for scope in reversed(scopes):
            if name in scope.vars:
                return scope.vars[name]
        return [False, False]

    def set_var(name: str, getinfo: bool, character: bool) -> None:
        scopes[-1].vars[name] = [getinfo, character]

    consumed_lhs: set[int] = set()
    bracket_stack: list[str] = []

    def apply_assignment(names: list[str], name_idxs: list[int], eq_idx: int) -> None:
        consumed_lhs.update(name_idxs)
        rhs_start = eq_idx + 1
        rhs_end = rhs_extent(toks, rhs_start)
        pcall_wrap = toks[rhs_start].v == "pcall" and toks[rhs_start + 1].v == "("
        getinfo_names, char_names = segment_bound_names(
            toks, names, rhs_start, rhs_end, pcall_wrap=pcall_wrap)
        for name in names:
            set_var(name, name in getinfo_names, name in char_names)

    def parse_name_list(start: int) -> tuple[list[str], list[int], int]:
        """Parse name (, name)* at start; return (names, token idxs, next idx)."""
        names: list[str] = []
        idxs: list[int] = []
        j = start
        while toks[j].is_name and toks[j].v not in KEYWORDS:
            names.append(toks[j].v)
            idxs.append(j)
            if toks[j + 1].v == "," and toks[j + 2].is_name:
                j += 2
                continue
            j += 1
            break
        return names, idxs, j

    i = 0
    while i < len(toks) - 4:
        tok = toks[i]
        v = tok.v

        if i in closer_to_opener and len(scopes) > 1:
            scopes.pop()
        if i in ends:
            scopes.append(Scope())
            if v == "function":
                j = i + 1
                angle = 0
                while j < len(toks) - 4:
                    if toks[j].v == "<":
                        angle += 1
                    elif toks[j].v == ">":
                        angle -= 1
                    elif toks[j].v == "(" and angle == 0:
                        break
                    j += 1
                for param in param_names(toks, pairs, j):
                    set_var(param, False, False)
                if i in charadded:
                    scopes[-1].vars[charadded[i]] = [False, True]
            elif v == "for":
                j = i + 1
                while j < len(toks) - 4 and toks[j].v not in ("in", "=", "do", "end"):
                    if toks[j].is_name and toks[j].v not in KEYWORDS:
                        set_var(toks[j].v, False, False)
                    j += 1

        # Rule 1: direct GetProductInfoAsync(...).ProductId
        if v in GETINFO_NAMES and toks[i + 1].v == "(":
            close = pairs.get(i + 1)
            if close is not None:
                if toks[close + 1].v == "." and toks[close + 2].v == "ProductId":
                    flag("GET_PRODUCT_INFO_PRODUCT_ID", close + 2)
                elif toks[close + 1].v == "[" and is_product_id_str(close + 2) \
                        and toks[close + 3].v == "]":
                    flag("GET_PRODUCT_INFO_PRODUCT_ID", close + 2)

        # Rule 1: bound variable .ProductId / ["ProductId"]
        if tok.is_name and v not in KEYWORDS and lookup(v)[0] \
                and toks[i - 1].v not in (".", "::"):
            if toks[i + 1].v == "." and toks[i + 2].v == "ProductId":
                flag("GET_PRODUCT_INFO_PRODUCT_ID", i)
            elif toks[i + 1].v == "[" and is_product_id_str(i + 2) \
                    and toks[i + 3].v == "]":
                flag("GET_PRODUCT_INFO_PRODUCT_ID", i)

        if client:
            # Rule 2: client cross-player bundle check
            if v == "PlayerOwnsBundleAsync" and toks[i + 1].v == "(":
                close = pairs.get(i + 1)
                if close is not None:
                    arg_end = close
                    depth = 0
                    for k in range(i + 2, close):
                        if toks[k].v in ("(", "{", "["):
                            depth += 1
                        elif toks[k].v in (")", "}", "]"):
                            depth -= 1
                        elif toks[k].v == "," and depth == 0:
                            arg_end = k
                            break
                    arg_text = stripped[toks[i + 1].end:toks[arg_end].start].strip()
                    if not (LOCALPLAYER_RE.fullmatch(arg_text) or arg_text in aliases):
                        flag("CLIENT_CROSS_PLAYER_BUNDLE_CHECK", i)
            # Rule 3a: <expr>.Character:Destroy()
            if v == "." and toks[i + 1].v == "Character" and toks[i + 2].v == ":" \
                    and toks[i + 3].v == "Destroy" and toks[i + 4].v == "(":
                flag("CLIENT_CHARACTER_DESTROY", i + 3)
            # Rule 3b: Character:FindFirstChild(...):Destroy()
            if v == "Character" and toks[i + 1].v in (":", ".") \
                    and toks[i + 2].v == "FindFirstChild" and toks[i + 3].v == "(":
                close = pairs.get(i + 3)
                if close is not None and toks[close + 1].v == ":" \
                        and toks[close + 2].v == "Destroy" and toks[close + 3].v == "(":
                    flag("CLIENT_CHARACTER_DESTROY", close + 2)
            # Rule 3c: bound-variable c:Destroy()
            if tok.is_name and v not in KEYWORDS and lookup(v)[1] \
                    and toks[i + 1].v == ":" and toks[i + 2].v == "Destroy" \
                    and toks[i + 3].v == "(" and toks[i - 1].v not in (".", "::"):
                flag("CLIENT_CHARACTER_DESTROY", i)

        # Assignments update bindings (skipped inside table constructors).
        in_table = bool(bracket_stack) and bracket_stack[-1] == "{"
        if v == "local" and toks[i + 1].v == "function":
            if toks[i + 2].is_name:
                set_var(toks[i + 2].v, False, False)
                consumed_lhs.add(i + 2)
        elif v == "local" and toks[i + 1].is_name and not in_table:
            names, idxs, nxt = parse_name_list(i + 1)
            if toks[nxt].v == "=":
                apply_assignment(names, idxs, nxt)
            else:
                for name in names:
                    set_var(name, False, False)
                consumed_lhs.update(idxs)
        elif tok.is_name and v not in KEYWORDS and i not in consumed_lhs \
                and toks[i - 1].v not in (".", "::", "local") and not in_table:
            names, idxs, nxt = parse_name_list(i)
            if names and toks[nxt].v == "=":
                apply_assignment(names, idxs, nxt)

        if v in ("(", "{", "["):
            bracket_stack.append(v)
        elif v in (")", "}", "]") and bracket_stack:
            bracket_stack.pop()
        i += 1

    findings.sort(key=lambda f: (f["line"], f["_tok"]))
    for finding in findings:
        del finding["_tok"]
    return findings


def format_errors(findings: list[dict]) -> list[str]:
    return [f"{f['rule']} {f['file']}:{f['line']}: {f['hint']}" for f in findings]


def audit_game_root(game_root: Path) -> dict:
    game_root = Path(game_root)
    findings: list[dict] = []
    total_files = 0
    is_dir = game_root.is_dir()
    if is_dir:
        for dirpath, dirs, files in os.walk(game_root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if Path(name).suffix.lower() not in (".luau", ".lua"):
                    continue
                path = Path(dirpath) / name
                rel = path.relative_to(game_root).as_posix()
                text = path.read_text(encoding="utf-8", errors="replace")
                total_files += 1
                findings.extend(audit_source(rel, text))
    errors = format_errors(findings)
    if not is_dir:
        errors.append(f"GAME_ROOT_MISSING {game_root}: directory not found")
    game = {"root": str(game_root), "missing": not is_dir,
            "total_files": total_files, "error_count": len(errors),
            "findings": findings}
    return {"ok": is_dir and not findings, "error_count": len(errors), "warning_count": 0,
            "total_files": total_files, "games": [game],
            "errors": errors, "findings": findings}


def audit_roots(roots: list[Path]) -> dict:
    games = [audit_game_root(Path(root)) for root in roots]
    findings = [f for game in games for f in game["findings"]]
    errors = [e for game in games for e in game["errors"]]
    return {"ok": not errors, "error_count": len(errors), "warning_count": 0,
            "total_files": sum(g["total_files"] for g in games),
            "games": [g["games"][0] for g in games],
            "errors": errors, "findings": findings}


def active_game_roots(games_json: Path) -> list[Path]:
    """Existing-or-not dirs flagged active:true in games.json, ~ expanded."""
    data = json.loads(Path(games_json).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        entries = list(data.values())
    elif isinstance(data, list):
        entries = data
    else:
        raise ValueError(f"{games_json} must hold an object or list of games")
    roots: list[Path] = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("active") is not True:
            continue
        directory = str(entry.get("dir", "")).strip()
        if directory:
            roots.append(Path(directory).expanduser())
    return roots


def main(argv: list | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "audit":
        args = args[1:]
    parser = argparse.ArgumentParser(
        description="2027 Roblox API deadline audit for Luau game code.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-root", action="append", default=[], metavar="DIR",
                        help="game checkout to audit (repeatable)")
    parser.add_argument("--all-active", action="store_true",
                        help="audit every active game in games.json that exists on disk")
    parser.add_argument("--games-json", default=None, metavar="PATH",
                        help="games registry (default: playbook/games.json)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("dirs", nargs="*", metavar="DIR",
                        help="game checkouts to audit")
    parsed = parser.parse_args(args)

    explicit = list(parsed.game_root) + list(parsed.dirs)
    missing = [p for p in explicit if not Path(p).is_dir()]
    if missing:
        print("roblox_deadline_audit: missing game root(s): " + ", ".join(missing),
              file=sys.stderr)
        return 2
    roots = [Path(p) for p in explicit]
    if parsed.all_active:
        games_json = Path(parsed.games_json).expanduser() if parsed.games_json \
            else REPO_ROOT / "playbook" / "games.json"
        try:
            roots += [p for p in active_game_roots(games_json) if p.is_dir()]
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print(f"roblox_deadline_audit: cannot read {games_json}: {error}",
                  file=sys.stderr)
            return 2
    if not roots:
        parser.print_usage(sys.stderr)
        return 2

    result = audit_roots(roots)
    if parsed.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{'PASS' if result['ok'] else 'FAIL'} roblox_deadline_audit: "
              f"{result['total_files']} files, {result['error_count']} findings")
        for error in result["errors"]:
            print(f"  - {error}")
    return 1 if result["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())