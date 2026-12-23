"""Sums and comparisons, and what is certain after them. A part of Flow.

After `if count > 99 then return end` the count is at most 99. After `if coins < price then return end` there are enough
coins. Every comparison gives a value that remembers what is certain when it is true and when it is not.
"""

from __future__ import annotations

import operator

from .values import (ENOUGH, HELD, HIGH, KNOWN, LOW, NONE, NOTHING, SURE, Value, both, limit, number, positive, shared)

SUMS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "//": operator.floordiv,
        "%": operator.mod, "^": operator.pow, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


class Sums:
    def sum(self, op: str, a: Value, b: Value) -> Value:
        if op in ("==", "~="):
            return self.equal(a, b) if op == "==" else self.flipped(self.equal(a, b))
        if number(a) and number(b):
            try:
                value = SUMS[op](a.const, b.const)
                return Value(const=value, minus=not isinstance(value, bool) and value < 0)
            except (ArithmeticError, KeyError, TypeError):
                return Value()
        self.sure(a)
        self.sure(b)
        if op in ("<", "<=", ">", ">="):
            small, big = (a, b) if op[0] == "<" else (b, a)
            return self.compared(a, b, self.at_most(small, big), self.at_most(big, small))
        made = self.mixed([a, b])
        if op == "..":
            return made
        if op == "%" and a.asked and limit(b):
            return self.cut(a.but(base=NONE, path=""), frozenset({LOW, HIGH}))
        turn_a, turn_b = (-1 if b.minus else 1, -1 if a.minus else 1) if op == "*" else (1, -1 if op == "-" else 1)
        asked = {path: sign * turn_a for path, sign in a.asked.items()}
        for path, sign in b.asked.items():
            sign = 0 if op in ("/", "//") else sign * turn_b
            asked[path] = sign if asked.get(path, sign) == sign else 0
        base = a.base | b.base if op == "+" else a.base if op == "-" else NONE
        old, other = (a, b) if a.base else (b, a)
        step = (-1 if other.minus != (op == "-") else 1) if base else 0
        return made.but(asked=asked, base=base, step=step if old.step in (0, step) else 0,
                        minus=a.minus != b.minus if op in "*/" else a.minus and b.minus)

    def compared(self, a: Value, b: Value, yes: dict, no: dict) -> Value:
        guess = {name: SURE for name in a.hidden | b.hidden}  # code we cannot follow had a look at these
        return Value(yes=both(yes, guess), no=both(no, guess), moving=a.moving or b.moving, uses=a.uses | b.uses,
                     luck=a.luck or b.luck)

    @staticmethod
    def flipped(value: Value) -> Value:
        return value.but(yes=value.no, no=value.yes, true=None if value.true is None else not value.true,
                         const=NOTHING if value.const is NOTHING else not value.const)

    @staticmethod
    def at_most(small: Value, big: Value) -> dict:
        """What is certain when `small` is not more than `big`."""
        facts = {path: frozenset({ENOUGH}) for path in big.uses}
        top = frozenset({HIGH, HELD}) if big.moving else frozenset({HIGH})
        if limit(big):
            facts.update({path: top for path, sign in small.asked.items() if sign > 0})
        if positive(small):  # 0 <= coins - price says that price is not more than coins
            facts.update({path: frozenset({LOW}) if sign > 0 else top for path, sign in big.asked.items() if sign})
        return facts

    def equal(self, a: Value, b: Value) -> Value:
        for one, other in ((a, b), (b, a)):
            if other.const is None or isinstance(other.const, bool):
                if one.const is not NOTHING:
                    return Value(const=one.const == other.const and type(one.const) is type(other.const))
                yes, no = self.sides(one)
                return Value(yes=yes, no=no, uses=one.uses) if other.const else Value(yes=no, no=yes, uses=one.uses)
            if one.about and isinstance(other.const, str):  # typeof(count) == "number"
                return Value(yes={path: frozenset({other.const}) for path in one.about})
        if a.const is not NOTHING and b.const is not NOTHING:
            return Value(const=a.const == b.const)
        for one, other in ((a, b), (b, a)):
            if one.cases and other.const is not NOTHING:  # mode == "super": what was certain where it became "super"
                same = [facts for const, facts in one.cases if const == other.const]
                rest = [facts for const, facts in one.cases if const != other.const]
                return Value(yes=shared(same) if same else {}, no=shared(rest) if rest else {}, moving=one.moving,
                             uses=one.uses, luck=one.luck, true=None if same and rest else bool(same))
        seen = {path: frozenset({ENOUGH}) for path in a.uses | b.uses}
        same = dict(seen)
        for one, other in ((a, b), (b, a)):
            if not other.asked:
                marks = SURE if positive(other) else frozenset({HIGH, KNOWN})
                same.update({path: marks for path in one.asked})
        return self.compared(a, b, same, seen)
