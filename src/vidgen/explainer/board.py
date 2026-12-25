"""The calculator check for what an explainer writes on the board (5.8).

    checked("1/3 = 0.333...")   -> "1/3 = 0.333..."      (true: kept)
    checked("2² + 3² = 12")     -> ""                    (false: dropped)
    checked("hola = hello")     -> "hola = hello"        (words: nothing to work out)

A line made only of numbers and signs is worked out exactly (fractions, so 0.999... really is 1) and
dropped unless every "=" holds; one the calculator can't read is dropped too, so math on the board
is never only trusted. A line with letters in it (a word and its meaning, a date, x + 1) is kept.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from fractions import Fraction

MAX = 48   # characters: what can still be read on one line of the board (the writer is asked for 40 and often writes a few more)

_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_VULGAR = {"½": "(1/2)", "⅓": "(1/3)", "⅔": "(2/3)", "¼": "(1/4)", "¾": "(3/4)", "⅕": "(1/5)", "⅖": "(2/5)",
           "⅗": "(3/5)", "⅘": "(4/5)", "⅙": "(1/6)", "⅚": "(5/6)", "⅛": "(1/8)", "⅜": "(3/8)", "⅝": "(5/8)", "⅞": "(7/8)"}
_SIGNS = {"×": "*", "·": "*", "⋅": "*", "÷": "/", "−": "-", "–": "-", "^": "**", "…": "..."}
_RELATIONS = re.compile(r"\s*(=|≈|≠|<|>|≤|≥)\s*")
_MATH = re.compile(r"^[\d\s.,+\-*/()%]*$")
_NUMBER = re.compile(r"\d+(?:\.\d+)?(?:\.\.\.)?")
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _number(text: str, cut: list) -> Fraction:
    """A number as an exact fraction; "0.333..." and "0.1666..." repeat their last digits. One whose
    digits don't repeat ("3.14159...") is cut short: its place in ``cut`` makes "=" mean "nearly"."""
    if not text.endswith("..."):
        return Fraction(text)
    whole, _, digits = text[:-3].partition(".")
    if not digits:
        return Fraction(whole)
    for p in range(1, 7):   # the shortest block the digits end with twice ("142857142857": 6)
        if len(digits) >= 2 * p and digits[-p:] == digits[-2 * p:-p]:
            block, head = digits[-p:], digits[:-p]
            while head.endswith(block):
                head = head[:-p]
            return (Fraction(int(whole or 0)) + Fraction(int(head or 0), 10 ** len(head))
                    + Fraction(int(block), (10 ** p - 1) * 10 ** len(head)))
    cut.append(Fraction(1, 10 ** len(digits)))
    return Fraction(text[:-3])


def _side(text: str, cut: list) -> Fraction:
    """One side of a line worked out exactly. ValueError when it isn't plain arithmetic."""
    for k, v in {**_VULGAR, **_SIGNS}.items():
        text = text.replace(k, v)
    text = re.sub(r"(\d),(\d{3})\b", r"\1\2", text)   # 1,000
    text = re.sub(r"([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "**" + m.group(1).translate(_SUP), text)
    text = re.sub(r"(\d)%", r"(\1/100)", text)
    text = re.sub(r"√(\d+)", lambda m: f"({_root(int(m.group(1)))})", text)
    if not _MATH.match(text.replace("**", "*")) or not text.strip():
        raise ValueError("not arithmetic")
    names: dict[str, Fraction] = {}

    def name(m):
        names[f"n{len(names)}"] = _number(m.group(0), cut)
        return f"n{len(names) - 1}"
    tree = ast.parse(_NUMBER.sub(name, text), mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -ev(node.operand) if isinstance(node.op, ast.USub) else ev(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            e = ev(node.right)
            if e.denominator != 1 or abs(e) > 64:
                raise ValueError("power too big")
            return ev(node.left) ** int(e)
        raise ValueError("not arithmetic")
    try:
        return ev(tree)
    except ZeroDivisionError as exc:
        raise ValueError("divides by zero") from exc


def _root(n: int) -> int:
    """√n for a perfect square; any other root can't be worked out exactly."""
    k = math.isqrt(n)
    if k * k != n:
        raise ValueError("not a whole root")
    return k


def _holds(a: Fraction, rel: str, b: Fraction, cut: list) -> bool:
    near = abs(a - b) <= max(abs(a), abs(b)) * Fraction(1, 200) or abs(a - b) < Fraction(1, 10 ** 6)
    return {"=": a == b or bool(cut) and abs(a - b) <= 10 * max(cut) * max(1, abs(a)), "≈": near, "≠": a != b, "<": a < b, ">": a > b, "≤": a <= b, "≥": a >= b}[rel]


_M = r"[\d .…+\-−–×÷·⋅*/^()%√½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞⁰¹²³⁴⁵⁶⁷⁸⁹]"
_RUN = re.compile(rf"{_M}*\d{_M}*(?:[=≈≠<>≤≥]{_M}+)+")   # a sum inside words: "Archimedes → 0.999... = 1 (exact)"
_DANGLING = re.compile(r"[+\-−×÷*/^=≈≠<>≤≥→⇒]\s*$")    # cut off mid-thought: "... < 1/10^n →"


def _true(math: str) -> bool | None:
    """Does a line of only numbers and signs hold? None: a single number, nothing to check.
    Raises ValueError when it can't be worked out."""
    parts, cut = _RELATIONS.split(math), []
    try:
        values = [_side(p, cut) for p in parts[::2]]
    except (SyntaxError, OverflowError) as exc:
        raise ValueError("not arithmetic") from exc
    if len(values) < 2:
        return None
    return all(_holds(values[k], parts[2 * k + 1], values[k + 1], cut) for k in range(len(values) - 1))


def why_not(line: str) -> str:
    """Why ``checked`` leaves a line off the board, for the person reading the steps."""
    line = " ".join(str(line or "").split())
    return "too long for the board" if len(line) > MAX else "it is cut off" if _DANGLING.search(line) else "the calculator says it is wrong"


def checked(line: str) -> str:
    """The line for the board, or "" when it is wrong, can't be worked out, is cut off, or doesn't fit.
    In a line with words, each sum standing apart from them is worked out ("half = 1/2 = 0.5": 1/2 = 0.5);
    one joined to a letter is algebra ("2x = 4", "10^n") and is left alone."""
    line = " ".join(str(line or "").split())
    if not line or len(line) > MAX or _DANGLING.search(line):
        return ""
    if not any(ch.isalpha() for ch in line):
        try:
            return "" if _true(line) is False else line
        except ValueError:
            return ""
    for m in _RUN.finditer(line):
        start, end = m.start() + len(m.group()) - len(m.group().lstrip()), m.end() - len(m.group()) + len(m.group().rstrip())
        if start and line[start - 1].isalpha() or end < len(line) and line[end].isalpha():
            continue
        math = m.group().strip()
        if math.count("(") != math.count(")"):
            math = math.strip("() ")
        math = math.strip("=≈≠<>≤≥ ")   # words on that side ("0.999... = infinite 9s"): nothing to work out there
        if math[:1] in "+-−–×÷·⋅*/^" or math[-1:] in "+-−–×÷·⋅*/^":   # joined to a word by a sign: "x + 1 = 2"
            continue
        try:
            if _true(math) is False:
                return ""
        except ValueError:
            return ""
    return line
