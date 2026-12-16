#!/usr/bin/env python3
"""Place-wide server-safety audit of a Roblox game's Luau (static, no compile).

Python port of the parts of src/luau_check.rs (parked Rust app) that matter for money and saves,
plus the call following that one-file checks cannot do. Findings:

  CLIENT_AMOUNT     a remote handler, or anything it calls in any file, adds a client-sent number
                    to saved state (or subtracts one that could be negative)
  UNSAFE_WRITE      SetAsync/UpdateAsync/IncrementAsync/RemoveAsync that no pcall protects
  EARLY_GRANT       ProcessReceipt returns PurchaseGranted before a checked save
  PASS_OWNERSHIP    permanent game pass ownership taken from UserOwnsGamePassAsync or the
                    purchase-finished event without GetPassOwnershipAsync(...).Owned, so a free
                    trial is kept for good (https://devforum.roblox.com/t/4995943)

It reads names and tokens, not types or runtime values: a value routed through a table, an
attribute or a callback stored for later is not followed. A clean result is not a security proof.

    python3 scripts/server_safety_audit.py audit --game-root /path/to/game --json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import NamedTuple

SKIP_DIRS = {"node_modules", "build", "archive", "verify", "Packages", "ServerPackages", "DevPackages",
             "tests", "test", "__pycache__"}
TOKEN = re.compile(
    r"""(?P<comment>--\[(?P<ceq>=*)\[.*?\](?P=ceq)\]|--[^\n]*)
|(?P<long>\[(?P<seq>=*)\[.*?\](?P=seq)\])
|(?P<str>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)
|(?P<num>0[xXbB][0-9a-fA-F_]+|\d[\d_]*(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
|(?P<name>[A-Za-z_]\w*)
|(?P<punct>\.\.\.|\.\.=|//=|::|->|==|~=|<=|>=|\+=|-=|\*=|/=|%=|\^=|\.\.|//|[^\s])""",
    re.S | re.X,
)
KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local",
            "nil", "not", "or", "repeat", "return", "then", "true", "until", "while", "continue"}
EXPR_BEFORE = {"=", "(", ",", "{", "[", "+", "-", "*", "/", "%", "^", "<", ">", "<=", ">=", "==", "~=",
               "+=", "-=", "*=", "/=", "..=", "..", "//", "and", "or", "not", "return"}
BINARY = {"+", "-", "*", "/", "//", "%", "^", "..", "==", "~=", "<", ">", "<=", ">=", "and", "or"}
ORDER = {"<", ">", "<=", ">="}
COMPARE = ORDER | {"==", "~="}
PASSTHROUGH = {"tonumber", "pairs", "ipairs", "next", "select", "unpack"}
WRITES = {"SetAsync", "UpdateAsync", "IncrementAsync", "RemoveAsync"}
AMOUNT_WORDS = {"coin", "coins", "gold", "gem", "gems", "cash", "money", "yen", "token", "tokens", "points",
                "balance", "xp", "exp", "score", "wins", "rebirths", "credits", "diamond", "diamonds",
                "tickets", "shard", "shards", "essence", "ore", "ores", "currency", "amount"}
GRANT_CALL = re.compile(r"^(add|give|grant|award|reward)\w*(coin|gold|gem|cash|money|yen|token|xp|point|"
                        r"shard|currency|reward)", re.I)
SAVE_NAME = re.compile(r"save|commit|persist|flush", re.I)
OWNED_FIELD = re.compile(r"owned|gamepass|robuxpass|passes|haspass|vip", re.I)
SET_PASS_CALL = re.compile(r"^(set|grant|give|unlock|add|mark)\w*pass", re.I)
CLIENT_PATH = re.compile(r"(^|/)(client|ui|startergui|starterplayer\w*|replicatedfirst)/|\.client\.lua", re.I)
MAX_DEPTH = 6


class Tok(NamedTuple):
    kind: str
    v: str
    line: int


class Func(NamedTuple):
    file: "Source"
    name: str
    params: tuple
    start: int
    body: tuple


class Source:
    """One tokenized Luau file with its bracket pairs, block ends and functions."""

    def __init__(self, rel: str, text: str):
        self.rel = rel
        self.stem = Path(rel).name.split(".")[0]
        self.client = bool(CLIENT_PATH.search(rel))
        toks, line, pos = [], 1, 0
        for m in TOKEN.finditer(text):
            line += text.count("\n", pos, m.start())
            pos = m.start()
            if m.lastgroup != "comment":
                toks.append(Tok(m.lastgroup, m.group(), line))
        self.n = len(toks)
        self.toks = toks + [Tok("eof", "", line)] * 4
        self.ends = self._block_ends()
        self.pair, self.encl, self.in_table = {}, [], []
        brackets, unified, closing = [], [], set(self.ends.values())
        for i in range(self.n):
            v = self.toks[i].v
            if v in (")", "}", "]") and brackets:
                opened = brackets.pop()
                self.pair[i], self.pair[opened] = opened, i
                if unified:
                    unified.pop()
            elif i in closing and unified:
                unified.pop()
            self.encl.append(brackets[-1] if brackets else -1)
            self.in_table.append(bool(unified) and unified[-1] == "{")
            if v in ("(", "{", "["):
                brackets.append(i)
                unified.append(v)
            elif i in self.ends:
                unified.append(v)
        self.funcs = [self._func(i) for i in sorted(self.ends) if self.toks[i].v == "function"]
        self.funcs = [f for f in self.funcs if f]
        self.func_at = {f.start: f for f in self.funcs}

    def _block_ends(self) -> dict:
        ends, stack, expr_branch = {}, [], set()
        for i in range(self.n):
            v = self.toks[i].v
            if v == "if":
                prev = self.toks[i - 1].v if i else ""
                stack.append(("ifx" if prev in EXPR_BEFORE or (i - 1) in expr_branch else "if", i))
            elif v in ("then", "elseif", "else") and stack and stack[-1][0] == "ifx":
                expr_branch.add(i)
                if v == "else":
                    stack.pop()
            elif v in ("function", "do", "repeat"):
                stack.append((v, i))
            elif v in ("end", "until") and stack:
                ends[stack.pop()[1]] = i
        self.expr_branch = expr_branch
        return ends

    def _func(self, i: int):
        j, names = i + 1, []
        while j < self.n and self.toks[j].v != "(":
            if self.toks[j].v == "<":  # generics, as in retry<T>(...): not part of the name
                depth = 0
                while j < self.n:
                    depth += {"<": 1, ">": -1}.get(self.toks[j].v, 0)
                    if not depth:
                        break
                    j += 1
            elif self.toks[j].kind == "name":
                names.append(self.toks[j].v)
            j += 1
        if j not in self.pair:
            return None
        name = names[-1] if names else ""
        if not name and i >= 2 and self.toks[i - 1].v == "=" and self.toks[i - 2].kind == "name":
            name = self.toks[i - 2].v
        close = self.pair[j]
        params, depth, first = [], 0, True
        for k in range(j + 1, close):
            v = self.toks[k].v
            if first and (self.toks[k].kind == "name" or v == "..."):
                params.append(v)
            first = False
            if v in ("(", "{", "[", "<"):
                depth += 1
            elif v in (")", "}", "]", ">"):
                depth -= 1
            elif v == "," and depth == 0:
                first = True
        return Func(self, name, tuple(params), i, (close + 1, self.ends[i]))

    def redefines(self, k: int) -> bool:
        """The name at k is being given a value: assigned, declared, or reused as a parameter."""
        t, back, ahead = self.toks, k - 1, k + 1
        while t[back].v == "," and t[back - 1].kind == "name":
            back -= 2
        while t[ahead].v == "," and t[ahead + 1].kind == "name":
            ahead += 2
        if t[back].v in ("local", "for") or (t[ahead].v in ("=", "+=", "-=", "*=", "..=") and not self.in_table[ahead]):
            return True
        opened = self.encl[k]
        return opened > 0 and t[opened].v == "(" and "function" in (
            t[opened - 1].v, t[self.chain_start(opened - 1) - 1].v)

    def subtracted(self, lo: int, hi: int) -> set:
        """Positions in [lo, hi) inside a term being taken away: a - b, a - (b + c), a - b * c."""
        out, stack, minus = set(), [], False
        for i in range(lo, hi):
            v = self.toks[i].v
            if v in ("(", "{", "["):
                stack.append(minus)  # a group keeps the sign of the term it sits in
            elif v in (")", "}", "]"):
                minus = stack.pop() if stack else False
            elif v in (",", "+", "-", "then", "else", "elseif", "and", "or"):
                outer = stack[-1] if stack else False
                minus = not outer if v == "-" else outer
            if minus:
                out.add(i)
        return out

    def branch(self, i: int) -> set:
        """The function bodies and if-arms position i sits in. Loops are not counted: retries save inside them."""
        out, t = set(), self.toks
        for opener, end in self.ends.items():
            if not opener < i < end or t[opener].v not in ("if", "function"):
                continue
            arm, k, in_body = 0, opener + 1, t[opener].v == "function"
            while k < i:
                if k in self.ends:  # a nested block has its own arms
                    k = self.ends[k]
                elif k not in self.expr_branch and t[k].v == "then":
                    in_body = True
                elif k not in self.expr_branch and t[k].v in ("else", "elseif"):
                    arm += 1
                k += 1
            if in_body:  # a call in the condition itself runs either way
                out.add((opener, arm))
        return out

    def dead_branches(self, lo: int, hi: int, flags: dict) -> set:
        """Positions that `if flag then` / `if not flag then` cannot reach when the caller passed a literal."""
        t, dead = self.toks, set()
        for i in range(lo, hi):
            if t[i].v != "if" or i not in self.ends:
                continue
            negated = t[i + 1].v == "not"
            name = i + 2 if negated else i + 1
            if t[name].v not in flags or t[name + 1].v != "then":
                continue
            other, k, end = None, name + 2, self.ends[i]
            while k < end and other is None:
                if k in self.ends:  # a nested block has its own else
                    k = self.ends[k]
                elif t[k].v in ("else", "elseif") and k not in self.expr_branch:
                    other = k
                k += 1
            if flags[t[name].v] != negated:  # the condition holds: only the first branch runs
                if other is not None:
                    dead.update(range(other, end))
            else:
                dead.update(range(name + 2, end if other is None else other))
        return dead

    def closer(self, i: int) -> int:
        return self.pair.get(i, self.n - 1)

    def type_end(self, i: int) -> int:
        t = self.toks
        while True:
            if t[i].v in ("(", "{"):
                i = self.closer(i) + 1
            else:
                i += 1
                while t[i].v == ".":
                    i += 2
                if t[i].v == "(":
                    i = self.closer(i) + 1
                elif t[i].v == "<":
                    depth = 0
                    while i < self.n:
                        depth += {"<": 1, ">": -1}.get(t[i].v, 0)
                        i += 1
                        if depth == 0:
                            break
            while t[i].v == "?":
                i += 1
            if t[i].v not in ("|", "&", "->"):
                return i
            i += 1

    def expr_end(self, i: int) -> int:
        """Index of the first token after the expression that starts at i."""
        t = self.toks
        while True:
            while t[i].v in ("not", "-", "#"):
                i += 1
            if i >= self.n:
                return self.n
            if t[i].v == "if":
                i = self.expr_end(i + 1)
                while t[i].v == "then":
                    i = self.expr_end(i + 1)
                    if t[i].v == "elseif":
                        i = self.expr_end(i + 1)
                    elif t[i].v == "else":
                        return self.expr_end(i + 1)
                return i
            if t[i].v == "function":
                i = self.ends.get(i, self.n - 1) + 1
            elif t[i].v in ("(", "{", "["):
                i = self.closer(i) + 1
            else:
                i += 1
            while i < self.n:
                v = t[i].v
                if v in (".", ":"):
                    i += 2
                elif v in ("(", "{", "["):
                    i = self.closer(i) + 1
                elif t[i].kind == "str" and t[i - 1].kind == "name":
                    i += 1
                elif v == "::":
                    i = self.type_end(i + 1)
                else:
                    break
            if t[i].v not in BINARY:
                return i
            i += 1

    def args(self, open_at: int) -> list:
        close, out, i = self.closer(open_at), [], open_at + 1
        while i < close:
            end = max(self.expr_end(i), i + 1)
            out.append((i, min(end, close)))
            i = end + 1 if self.toks[end].v == "," else end
        return out

    def chain_start(self, j: int) -> int:
        """First token of the a.b[c]:d chain whose last name is at j."""
        k = j
        while k >= 2 and self.toks[k - 1].v in (".", ":"):
            p = k - 2
            while self.toks[p].v in ("]", ")") and p in self.pair:
                p = self.pair[p] - 1
            if self.toks[p].kind != "name":
                return max(p, 0)
            k = p
        return k

    def enclosing(self, i: int) -> list:
        return sorted((f for f in self.funcs if f.start < i < f.body[1]), key=lambda f: -f.start)

    def calls(self, lo: int, hi: int):
        for i in range(lo, hi):
            t = self.toks[i]
            if t.kind == "name" and t.v not in KEYWORDS and self.toks[i + 1].v == "(" and self.toks[i - 1].v != "function":
                yield i


class Trace:
    """What one remote handler does with the values the client chose."""

    def __init__(self, where: str):
        self.where = where
        self.nonneg, self.capped, self.debited, self.server_capped = set(), set(), set(), set()
        self.credits, self.debits, self.seen = [], [], set()


def covered(path: str, known: set) -> bool:
    while path:
        if path in known:
            return True
        cut = max(path.rfind("."), path.rfind("[]"))
        if cut <= 0:
            return False
        path = path[:cut]
    return False


def is_amount(name: str) -> bool:
    words = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", name)
    return any(word.lower() in AMOUNT_WORDS for word in words)


class Place:
    def __init__(self, sources: list):
        self.sources = sources
        self.by_name = {}
        for source in sources:
            for func in source.funcs:
                if func.name:
                    self.by_name.setdefault(func.name, []).append(func)
        self.guards = {"pcall", "xpcall"}
        for func in [f for s in sources for f in s.funcs]:
            t = func.file.toks
            if any(t[i].v in ("pcall", "xpcall") and t[i + 2].v in func.params for i in func.file.calls(*func.body)):
                if func.name:
                    self.guards.add(func.name)
        self.findings = {}
        self.depth = 0  # how far we are into what helpers hand back
        self.handlers = 0
        self.writes = 0

    def report(self, code: str, source: Source, i: int, message: str) -> None:
        line = source.toks[i].line
        self.findings.setdefault((code, source.rel, line), {"code": code, "path": source.rel, "line": line,
                                                            "message": message})

    def resolve(self, source: Source, name: str, root: str) -> list:
        found = self.by_name.get(name, [])
        if not found:  # a module that is one function: return function(...), used under the module's name
            found = [m.func_at[k + 1] for m in self.sources if m.stem == name
                     for k in range(m.n - 1) if m.toks[k].v == "return" and k + 1 in m.func_at and m.encl[k] < 0]
        by_module = [f for f in found if f.file.stem == root]
        same_file = [f for f in found if f.file is source]
        return by_module or same_file or found[:4]

    # -- client amounts ---------------------------------------------------------

    def values(self, s: Source, lo: int, hi: int, taint: dict, trace: Trace, skip: set = frozenset()) -> set:
        """Client-chosen paths that can become the value of the expression in [lo, hi)."""
        t, out, j = s.toks, set(), lo
        while j < hi:
            v = t[j].v
            if j in skip:
                j += 1
                continue
            if v == "function":
                j = s.ends.get(j, hi) + 1
                continue
            if v in ("if", "elseif"):
                j = s.expr_end(j + 1) + 1
                continue
            if v == "[" and j > lo and (t[j - 1].kind == "name" or t[j - 1].v in ("]", ")")):
                j = s.closer(j) + 1  # a server table looked up with a client key gives a server value
                continue
            if v == "(" and j > lo and t[j - 1].kind == "name" and t[j - 1].v not in KEYWORDS:
                callee, root = t[j - 1].v, t[s.chain_start(j - 1)].v
                if root != "math" and callee not in PASSTHROUGH:
                    out |= self.returned(s, j - 1, callee, root, taint, trace)
                    j = s.closer(j) + 1
                    continue
                if root == "math" and callee in ("max", "clamp", "abs", "min"):
                    self.bound_by_math(s, j, callee, taint, trace)
            if v in taint and t[j - 1].v not in (".", ":"):
                if t[j + 1].v == "=" and s.in_table[j]:
                    j += 1
                    continue
                paths, k = self.path_at(s, j, taint)
                if t[k].v not in COMPARE and not (j > lo and t[j - 1].v in COMPARE):
                    out |= paths
                j = k
                continue
            j += 1
        return out

    def plain(self, s: Source, lo: int, hi: int) -> bool:
        """Arithmetic on values, not a table or the result of other work."""
        return not any(s.toks[k].v in ("{", "..") for k in range(lo, hi))

    def returned(self, s: Source, i: int, callee: str, root: str, taint: dict, trace: Trace) -> set:
        """Client numbers one of our own functions hands back: return n, or a local made from it."""
        targets = self.resolve(s, callee, root)
        if not targets or self.depth >= 3:
            return set()
        self.depth += 1
        out, passed = set(), [self.values(s, a, b, taint, trace) for a, b in s.args(i + 1)]
        for func in targets if any(passed) else []:
            f, t = func.file, func.file.toks
            inner = {name: passed[n] for n, name in enumerate(func.params) if n < len(passed) and passed[n]}
            k, end = func.body
            while k < end:
                if t[k].v == "function":  # a closure returns for itself
                    k = f.ends.get(k, end)
                elif t[k].v in ORDER:  # a range check inside the helper counts
                    self.guard(f, k, inner, trace)
                elif t[k].v in ("=", "+=", "-=", "*=") and not f.in_table[k] and t[k - 1].kind == "name":
                    name = k - 3 if t[k - 2].v == ":" else k - 1  # local m: number = ...
                    stop = f.expr_end(k + 1)
                    if (t[name - 1].v != "." and self.plain(f, k + 1, stop)
                            and (paths := self.values(f, k + 1, stop, inner, trace))):
                        inner[t[name].v] = paths | set(inner.get(t[name].v, ()))
                elif t[k].v == "return":
                    at = k + 1
                    while True:  # every value handed back
                        stop = f.expr_end(at)
                        if self.plain(f, at, stop):
                            out |= self.values(f, at, stop, inner, trace)
                        if t[stop].v != ",":
                            break
                        at = stop + 1
                k += 1
        self.depth -= 1
        return out

    def path_at(self, s: Source, j: int, taint: dict):
        t, paths, k = s.toks, set(taint.get(s.toks[j].v, ())), j + 1
        while t[k].v == "." and t[k + 1].kind == "name":
            paths = {p + "." + t[k + 1].v for p in paths}
            k += 2
        while t[k].v == "[":
            paths = {p + "[]" for p in paths}
            k = s.closer(k) + 1
        return paths, k

    def bound_by_math(self, s: Source, open_at: int, callee: str, taint: dict, trace: Trace) -> None:
        args = s.args(open_at)
        for index, (lo, hi) in enumerate(args):
            if s.toks[lo].v not in taint:
                continue
            paths, _ = self.path_at(s, lo, taint)
            others = [s.toks[a].v for n, (a, _b) in enumerate(args) if n != index]
            if callee == "abs" or (callee == "max" and any(o.isdigit() for o in others)):
                trace.nonneg |= paths
            if callee == "clamp" and index == 0 and len(args) == 3:
                trace.capped |= paths
                if s.toks[args[1][0]].v != "-":
                    trace.nonneg |= paths
            if callee == "min":
                trace.capped |= paths

    def guard(self, s: Source, i: int, taint: dict, trace: Trace) -> None:
        """A comparison against a client value bounds it (read by position, not by control flow)."""
        t, op = s.toks, s.toks[i].v
        left = s.chain_start(i - 1) if t[i - 1].kind == "name" else i - 1
        for side, other in ((left, t[i + 1].v), (i + 1, t[left].v)):
            if t[side].v not in taint:
                continue
            paths, _ = self.path_at(s, side, taint)
            if other in ("0", "1"):
                trace.nonneg |= paths
            elif op in ORDER:
                trace.capped |= paths
                if not other[:1].isdigit():  # compared with a value the server holds, not a literal
                    trace.server_capped |= paths

    def walk(self, func: Func, taint: dict, trace: Trace, depth: int, flags: dict = None) -> None:
        s, t = func.file, func.file.toks
        flags = flags or {}
        key = (s.rel, func.start, tuple(sorted((n, tuple(sorted(p))) for n, p in taint.items())), tuple(sorted(flags.items())))
        if depth > MAX_DEPTH or key in trace.seen or not taint:
            return
        trace.seen.add(key)
        taint = dict(taint)
        local_names, own_tables, consumed = set(func.params), set(), set()
        lo, end = func.body

        def assign(name, paths):
            if paths:
                taint[name] = paths
            else:
                taint.pop(name, None)

        # A flag is trusted until the body gives its name a new value.
        stable = {n: v for n, v in flags.items()
                  if not any(s.redefines(k) for k in range(lo, end) if t[k].v == n)}
        dead = s.dead_branches(lo, end, stable)
        for i in range(lo, end):
            if i in dead:
                continue
            v = t[i].v
            if v == "local" and t[i + 1].v != "function":
                names, j = [], i + 1
                while t[j].kind == "name":
                    names.append(t[j].v)
                    j += 1
                    if t[j].v == ":":
                        j = s.type_end(j + 1)
                    if t[j].v != ",":
                        break
                    j += 1
                spans = []
                if t[j].v == "=":
                    consumed.add(j)
                    j += 1
                    while True:
                        stop = s.expr_end(j)
                        spans.append((j, stop))
                        if t[stop].v != ",":
                            break
                        j = stop + 1
                for n, name in enumerate(names):
                    local_names.add(name)
                    if spans:
                        a, b = spans[min(n, len(spans) - 1)]
                        assign(name, self.values(s, a, b, taint, trace))
                        if t[a].v == "{":
                            own_tables.add(name)
                    else:
                        assign(name, set())
            elif v == "for":
                names, j = [], i + 1
                while t[j].v not in ("in", "=", "do", ""):
                    if t[j].kind == "name" and t[j - 1].v in ("for", ","):
                        names.append(t[j].v)
                    j += 1
                local_names.update(names)
                if t[j].v == "in":
                    paths = self.values(s, j + 1, s.expr_end(j + 1), taint, trace)
                    for name in names:
                        assign(name, {p + "[]" for p in paths})
                else:
                    consumed.add(j)
            elif v in ORDER:
                self.guard(s, i, taint, trace)
            elif v in ("=", "+=", "-=", "*=") and i not in consumed and not s.in_table[i]:
                self.assignment(s, i, taint, trace, local_names, own_tables)
            if t[i].kind == "name" and v not in KEYWORDS and t[i + 1].v == "(" and t[i - 1].v != "function":
                self.follow(s, i, taint, trace, depth)

    def assignment(self, s, i, taint, trace, local_names, own_tables) -> None:
        t, op, k, last, field = s.toks, s.toks[i].v, i - 1, None, False
        while k > 0:
            if t[k].v in ("]", ")") and k in s.pair:
                k, field = s.pair[k] - 1, True
                continue
            if t[k].kind != "name":
                break
            last = last or t[k].v
            if t[k - 1].v == ".":
                k, field = k - 2, True
                continue
            break
        stop = s.expr_end(i + 1)
        paths = self.values(s, i + 1, stop, taint, trace)
        if not field:
            name = t[i - 1].v
            if paths and name not in local_names and is_amount(name):
                trace.credits.append((s, i, name, paths, op))
            if op == "=" and paths:
                taint[name] = paths
            elif op == "=":
                taint.pop(name, None)
            elif paths:
                taint[name] = set(taint.get(name, ())) | paths
            return
        if not paths or t[k].v in own_tables:
            return
        lhs = [x.v for x in t[k:i]]
        text = "".join(lhs)
        if op == "-=":
            trace.debits.append((s, i, text, paths))
            trace.debited |= paths
        elif op in ("+=", "*="):
            trace.credits.append((s, i, text, paths, op))
        elif is_amount(last or ""):
            added = self.values(s, i + 1, stop, taint, trace, s.subtracted(i + 1, stop))
            if not added and text in "".join(x.v for x in t[i + 1:stop]):
                trace.debits.append((s, i, text, paths))
                trace.debited |= paths
            else:
                trace.credits.append((s, i, text, added or paths, op))
                if added and paths - added:
                    trace.debits.append((s, i, text, paths - added))
                    if text in "".join(x.v for x in t[i + 1:stop]):
                        trace.debited |= paths - added

    def follow(self, s, i, taint, trace, depth) -> None:
        t = s.toks
        callee, root, args = t[i].v, t[s.chain_start(i)].v, s.args(i + 1)
        if callee in ("pcall", "xpcall", "spawn", "defer", "delay") and args:
            at = 1 if callee == "delay" else 0
            if len(args) <= at:
                return
            a, b = args[at]
            if t[a].kind != "name" or t[a].v == "function":
                return
            args = args[at + (2 if callee == "xpcall" else 1):]
            callee, root = t[b - 1].v, t[a].v
        elif root in ("math", "string", "table", "task"):
            return
        passed = [self.values(s, a, b, taint, trace) for a, b in args]
        if not any(passed):
            return
        if callee == "IncrementAsync" and len(passed) > 1 and passed[1]:
            trace.credits.append((s, i, "IncrementAsync", passed[1], "+="))
            return
        targets = self.callbacks(s, i, callee) or self.resolve(s, callee, root)
        for func in targets:
            mapped = {name: passed[n] for n, name in enumerate(func.params) if n < len(passed) and passed[n]}
            flags = {name: t[args[n][0]].v == "true" for n, name in enumerate(func.params)
                     if n < len(args) and args[n][1] == args[n][0] + 1 and t[args[n][0]].v in ("true", "false", "nil")}
            self.walk(func, mapped, trace, depth + 1, flags)
        if not targets and GRANT_CALL.match(callee):
            trace.credits.append((s, i, callee + "()", set().union(*passed), "call"))

    def callbacks(self, s: Source, i: int, name: str) -> list:
        """When name is a parameter of an enclosing function, the functions its callers pass in."""
        for outer in s.enclosing(i):
            if name not in outer.params or not outer.name:
                continue
            at, found = outer.params.index(name), []
            for source in self.sources:
                for j in source.calls(0, source.n):
                    if source.toks[j].v != outer.name:
                        continue
                    args = source.args(j + 1)
                    if at < len(args):
                        a = args[at][0]
                        if a in source.func_at:
                            found.append(source.func_at[a])
                        elif source.toks[a].kind == "name":
                            found += self.resolve(source, source.toks[args[at][1] - 1].v, source.toks[a].v)
            return found
        return []

    def audit_remotes(self) -> None:
        for s in self.sources:
            t = s.toks
            for i in range(s.n):
                funcs = []
                if t[i].v == "OnServerEvent" and t[i + 1].v == ":" and t[i + 2].v in ("Connect", "Once", "ConnectParallel"):
                    close = s.closer(i + 3)
                    literal = next((s.func_at[j] for j in range(i + 4, close) if j in s.func_at), None)
                    funcs = [literal] if literal else self.resolve(s, t[close - 1].v, t[i + 4].v)
                elif t[i].v == "OnServerInvoke" and t[i + 1].v == "=":
                    funcs = [s.func_at[i + 2]] if i + 2 in s.func_at else self.resolve(s, t[i + 2].v, t[i + 2].v)
                for func in funcs:
                    self.handlers += 1
                    trace = Trace(f"{s.rel}:{t[i].line}")
                    self.walk(func, {p: {p} for p in func.params[1:]}, trace, 0)
                    self.judge(trace)

    def judge(self, trace: Trace) -> None:
        for s, i, target, paths, op in trace.credits:
            bounded = all(covered(p, trace.nonneg) and covered(p, trace.capped) for p in paths)
            if bounded and paths & trace.debited:
                continue  # a bounded exchange: the same number is also taken from the player
            if op == "=" and bounded and all(covered(p, trace.server_capped) for p in paths):
                continue  # recording a value already checked against what the server holds
            self.report("CLIENT_AMOUNT", s, i,
                        f"{target} is set from the client's {', '.join(sorted(paths))} (remote at {trace.where}); "
                        "compute the amount on the server")
        for s, i, target, paths in trace.debits:
            if not all(covered(p, trace.nonneg) for p in paths):
                self.report("CLIENT_AMOUNT", s, i,
                            f"{target} subtracts the client's {', '.join(sorted(paths))} with no check that it is "
                            f"positive (remote at {trace.where}); a negative number adds")

    # -- DataStore writes ------------------------------------------------------

    def protected(self, s: Source, i: int, seen: frozenset) -> bool:
        for func in s.enclosing(i):
            opened = s.encl[func.start]
            if opened > 0 and s.toks[opened - 1].v in self.guards:
                return True
            if func.name and func.name not in seen:
                refs = list(self.references(func.name))
                if refs and all(self.ref_protected(o, k, seen | {func.name}) for o, k in refs):
                    return True
        return False

    def ref_protected(self, s: Source, k: int, seen: frozenset) -> bool:
        opened = s.encl[k]
        if opened > 0 and s.toks[opened - 1].v in self.guards:
            return True
        return self.protected(s, k, seen)

    def references(self, name: str):
        for s in self.sources:
            if s.client:
                continue
            t = s.toks
            for k in range(s.n):
                if t[k].v != name or t[k + 1].v == "=" or t[s.chain_start(k) - 1].v == "function":
                    continue
                opened = s.encl[k]
                # handed to someone else to call, as in Connect(save)
                bare = (opened > 0 and t[opened].v == "(" and t[s.chain_start(k) - 1].v in ("(", ",")
                        and t[k + 1].v in (",", ")") and t[opened - 1].v != "function"
                        and t[s.chain_start(opened - 1) - 1].v != "function")
                if t[k + 1].v == "(" or bare or (opened > 0 and t[opened - 1].v in self.guards):
                    yield s, k

    def audit_writes(self) -> None:
        for s in self.sources:
            for i in s.calls(0, s.n):
                if s.toks[i].v in WRITES and s.toks[i - 1].v == ":":
                    self.writes += 1
                    if not self.protected(s, i, frozenset()):
                        self.report("UNSAFE_WRITE", s, i,
                                    f"{s.toks[i].v} is not inside pcall; a DataStore error loses the write and "
                                    "stops this thread")

    # -- receipts --------------------------------------------------------------

    def reaches_write(self, name: str, seen: set) -> bool:
        if name in seen:
            return False
        seen.add(name)
        for func in self.by_name.get(name, []):
            s = func.file
            # pcall(store.UpdateAsync, store, ...) hands the method over instead of calling it
            if any(s.toks[k].v in WRITES and s.toks[k - 1].v == "." for k in range(*func.body)):
                return True
            for i in s.calls(*func.body):
                if s.toks[i].v in WRITES or self.reaches_write(s.toks[i].v, seen):
                    return True
        return False

    def checked_save(self, s: Source, i: int, grant: int) -> bool:
        """A save before the grant, on its path, whose result decides something."""
        t, callee = s.toks, s.toks[i].v
        saves = callee in WRITES or bool(SAVE_NAME.search(callee))
        if callee in self.guards:  # pcall, or a helper of ours that pcalls what it is given
            saves = any(s.toks[k].v in WRITES or SAVE_NAME.search(s.toks[k].v)
                        for k in range(i + 2, s.closer(i + 1)) if s.toks[k].kind == "name")
        elif not saves:
            saves = self.reaches_write(callee, set())
        if not saves or i >= grant:
            return False
        if not s.branch(i) <= s.branch(grant):
            return False
        k = s.chain_start(i) - 1
        uses = [s.chain_start(i)] if t[k].v in ("if", "not", "and", "or", "return", "elseif") else []
        if t[k].v == "=":
            names, k = set(), k - 1
            while t[k].kind == "name":
                if t[k - 1].v == ":":  # a type annotation: the name is before it
                    k -= 2
                names.add(t[k].v)
                if t[k - 1].v != ",":
                    break
                k -= 2
            uses = [j for j in range(i + 1, s.expr_end(grant)) if t[j].v in names]
        return any(self.decides(s, j, grant) for j in uses)

    def decides(self, s: Source, j: int, grant: int) -> bool:
        """The save's answer, read at j, can keep the grant from happening."""
        t = s.toks
        if t[j - 1].v == "until" or (t[j - 1].v == "(" and t[j - 2].v == "assert"):
            return True
        back = grant
        while back > 0 and t[back].v != "return":
            back -= 1
        if back < j <= grant:  # return ok and granted or notProcessed
            return True
        k = j - 1
        while k > 0 and t[k].v not in ("if", "elseif", "then", "end", "do", "return", "="):
            k -= 1
        while k > 0 and t[k].v == "elseif":
            k = max((o for o, end in s.ends.items() if t[o].v == "if" and o < k < end), default=0)
        if t[k].v != "if" or k not in s.ends:
            return False
        end = s.ends[k]
        if k < grant < end:  # if ok then return granted end
            return True
        for r in range(k, end):  # some arm leaves without granting
            if t[r].v == "error" and t[r + 1].v == "(":
                return True
            if t[r].v == "return" and not any(t[x].v in self.aliases for x in range(r + 1, s.expr_end(r + 1))):
                return True
        return False

    def receipt(self, func: Func, seen: set) -> None:
        s, t = func.file, func.file.toks
        if (s.rel, func.start) in seen:
            return
        seen.add((s.rel, func.start))
        aliases = self.aliases = {"PurchaseGranted"}
        for i in range(s.n):
            if t[i].v == "PurchaseGranted":
                start = s.chain_start(i)
                if t[start - 1].v == "=" and t[start - 2].kind == "name":
                    aliases.add(t[start - 2].v)
        lo, hi = func.body
        granted, delegated = [], []
        for i in range(lo, hi):
            if t[i].v != "return":
                continue
            stop = s.expr_end(i + 1)
            hits = [k for k in range(i + 1, stop) if t[k].v in aliases]
            granted += hits[:1]
            if not hits:
                delegated += [k for k in s.calls(i + 1, stop)]
        calls = list(s.calls(lo, hi))
        for g in granted:
            if not any(self.checked_save(s, i, g) for i in calls):
                self.report("EARLY_GRANT", s, g,
                            "ProcessReceipt returns PurchaseGranted before a checked save; Roblox never retries, "
                            "so a lost save is a paid item the player never gets (a duplicate-receipt shortcut "
                            "is safe only if the record it trusts is already saved)")
        if not granted:
            for k in delegated:
                for target in self.resolve(s, t[k].v, t[s.chain_start(k)].v):
                    self.receipt(target, seen)

    def audit_receipts(self) -> None:
        for s in self.sources:
            t = s.toks
            for i in range(s.n):
                if t[i].v != "ProcessReceipt" or t[i - 1].v != "." or t[i + 1].v != "=":
                    continue
                funcs = [s.func_at[i + 2]] if i + 2 in s.func_at else self.resolve(
                    s, t[s.expr_end(i + 2) - 1].v, t[i + 2].v)
                for func in funcs:
                    self.receipt(func, set())

    # -- game passes -----------------------------------------------------------

    def keeps_ownership(self, func: Func, seen: set):
        """(saves pass ownership, calls GetPassOwnershipAsync, reads .Owned), following calls."""
        s, t = func.file, func.file.toks
        if (s.rel, func.start) in seen or len(seen) > 40:
            return False, False, False
        seen.add((s.rel, func.start))
        lo, hi = func.body
        words = {t[i].v for i in range(lo, hi)}
        api, owned, keeps = "GetPassOwnershipAsync" in words, "Owned" in words, False
        for i in range(lo, hi):
            if t[i].v == "=" and not s.in_table[i] and t[i + 1].v not in ("false", "nil", "{"):
                k = i - 1
                field = False
                while k > 0 and (t[k].v == "]" or t[k].kind == "name"):
                    if t[k].v == "]":
                        k, field = s.pair.get(k, k) - 1, True
                    elif t[k - 1].v == ".":
                        k, field = k - 2, True
                    else:
                        break
                if field and OWNED_FIELD.search("".join(x.v for x in t[k:i])):
                    keeps = True
        for i in s.calls(lo, hi):
            name = t[i].v
            if SET_PASS_CALL.match(name):
                keeps = True
            if name not in ("pcall", "xpcall"):
                for target in self.resolve(s, name, t[s.chain_start(i)].v)[:2]:
                    more = self.keeps_ownership(target, seen)
                    keeps, api, owned = keeps or more[0], api or more[1], owned or more[2]
        return keeps, api, owned

    def audit_passes(self) -> None:
        for s in self.sources:
            if s.client:
                continue
            t = s.toks
            for i in range(s.n):
                funcs = []
                if t[i].v == "UserOwnsGamePassAsync" and t[i + 1].v == "(":
                    outer = [f for f in s.enclosing(i)
                             if not (s.encl[f.start] > 0 and t[s.encl[f.start] - 1].v in self.guards)]
                    funcs = outer[:1]
                    if funcs and not self.keeps_ownership(funcs[0], set())[0] and funcs[0].name:
                        funcs = [f for o, k in self.references(funcs[0].name) for f in o.enclosing(k)[:1]]
                elif t[i].v == "PromptGamePassPurchaseFinished" and t[i + 1].v == ":" and t[i + 2].v == "Connect":
                    close = s.closer(i + 3)
                    literal = next((s.func_at[j] for j in range(i + 4, close) if j in s.func_at), None)
                    funcs = [literal] if literal else self.resolve(s, t[close - 1].v, t[i + 4].v)
                for func in funcs:
                    keeps, api, owned = self.keeps_ownership(func, set())
                    if keeps and not (api and owned):
                        self.report("PASS_OWNERSHIP", s, i,
                                    "pass ownership is saved from " + t[i].v + " without "
                                    "GetPassOwnershipAsync(...).Owned, so a free pass trial is kept for good "
                                    "(https://devforum.roblox.com/t/4995943)")


def luau_files(root: Path) -> list:
    """The game's own place code: src/ (or game/src/) when present, without tests and packages."""
    bases = [b for b in (root / "src", root / "game" / "src") if b.is_dir()] or [root]
    out = []
    for base in bases:
        for path in sorted(base.rglob("*")):
            parts = path.relative_to(root).parts
            if (path.suffix.lower() in (".luau", ".lua") and path.is_file()
                    and not any(p in SKIP_DIRS or p.startswith(".") for p in parts[:-1])
                    and not re.search(r"\.(spec|test|d)\.lua", path.name)):
                out.append(path)
    return out


def audit(root: Path) -> dict:
    sources, problems = [], []
    for path in luau_files(root) if root.is_dir() else []:
        source = Source(path.relative_to(root).as_posix(), path.read_text(encoding="utf-8", errors="replace"))
        if source.n:
            sources.append(source)
    place = Place(sources)
    if not sources:
        problems.append(f"NOTHING_SCANNED: no Luau code under {root}")
    else:
        place.audit_remotes()
        place.audit_writes()
        place.audit_receipts()
        place.audit_passes()
    findings = [place.findings[key] for key in sorted(place.findings)]
    errors = problems + [f"{f['code']} {f['path']}:{f['line']}: {f['message']}" for f in findings]
    return {"ok": not errors, "game_root": str(root), "files_scanned": len(sources),
            "remote_handlers": place.handlers, "datastore_writes": place.writes,
            "error_count": len(errors), "errors": errors, "findings": findings}


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("audit")
    run.add_argument("--game-root", required=True)
    run.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = audit(Path(args.game_root))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{'PASS' if result['ok'] else 'FAIL'} server_safety_audit: {result['files_scanned']} files, "
              f"{result['remote_handlers']} remote handlers, {result['error_count']} findings")
        for error in result["errors"]:
            print(f"  - {error}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
