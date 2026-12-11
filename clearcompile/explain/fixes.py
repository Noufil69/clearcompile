"""Edit representation, application and verification of suggested fixes.

A fix is a short list of line edits:
    {"op": "replace", "line": 3, "text": "int age = 20;"}
    {"op": "insert_after", "line": 7, "text": "}"}        # line 0 = top of file

A fix is only shown to the student if ALL checks pass:
  1. shape    - 1..3 edits, inside the window around the error
  2. honest   - does not delete the offending code to make the error vanish
  3. resolves - recompiling, the targeted error is gone
  4. safe     - no new error appears on an edited line, and no new error of
                a phase that already ran appears anywhere else
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from ..compiler import compile_source, CompileResult
from ..errors import CompileError
from ..lexer import tokenize

MAX_EDITS = 3
WINDOW = 2


@dataclass
class Verdict:
    ok: bool
    reason: str
    fixed_source: Optional[str] = None
    remaining: list[dict] = field(default_factory=list)   # errors still in the fixed program
    revealed: int = 0                                      # pre-existing semantic errors now visible

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "reason": self.reason, "remaining_errors": len(self.remaining),
                "revealed": self.revealed}


def fix_window(err: CompileError, n_lines: int) -> tuple[int, int]:
    w = err.context.get("fix_window")
    if w:
        return max(0, int(w[0]) - 1), min(n_lines + 1, int(w[1]) + 1)
    return max(0, err.line - WINDOW), min(n_lines, err.line + WINDOW)


def apply_edits(source: str, edits: list[dict]) -> tuple[str, dict[int, int], set[int]]:
    """Return (new_source, old_line -> new_line map, set of new line numbers that were edited)."""
    lines = source.split("\n")
    n = len(lines)
    replace: dict[int, str] = {}
    inserts: dict[int, list[str]] = {}
    for e in edits:
        ln = int(e["line"])
        text = str(e.get("text", ""))
        if e.get("op", "replace") == "insert_after":
            inserts.setdefault(ln, []).append(text)
        else:
            replace[ln] = text
    out: list[str] = []
    mapping: dict[int, int] = {}
    touched: set[int] = set()
    for t in inserts.get(0, []):
        parts = t.split("\n")
        start = len(out) + 1
        out.extend(parts)
        touched.update(range(start, start + len(parts)))
    for i in range(1, n + 1):
        if i in replace:
            parts = replace[i].split("\n")
            start = len(out) + 1
            out.extend(parts)
            touched.update(range(start, start + len(parts)))
            mapping[i] = start
        else:
            out.append(lines[i - 1])
            mapping[i] = len(out)
        for t in inserts.get(i, []):
            parts = t.split("\n")
            start = len(out) + 1
            out.extend(parts)
            touched.update(range(start, start + len(parts)))
    return "\n".join(out), mapping, touched


def _code_tokens(text: str) -> list[str]:
    toks, _ = tokenize(text)
    return [t.value for t in toks if t.kind != "EOF"]


def verify_fix(source: str, before: CompileResult, target: CompileError, edits: Any) -> Verdict:
    lines = source.split("\n")
    n = len(lines)

    # 1. shape
    if not isinstance(edits, list) or not (1 <= len(edits) <= MAX_EDITS):
        return Verdict(False, f"a fix must contain 1-{MAX_EDITS} edits")
    lo, hi = fix_window(target, n)
    seen_replace: set[int] = set()
    for e in edits:
        if not isinstance(e, dict) or "line" not in e or "text" not in e:
            return Verdict(False, "malformed edit")
        try:
            ln = int(e["line"])
        except (TypeError, ValueError):
            return Verdict(False, "edit line is not a number")
        op = e.get("op", "replace")
        if op not in ("replace", "insert_after"):
            return Verdict(False, f"unknown edit op '{op}'")
        if op == "replace" and not (1 <= ln <= n):
            return Verdict(False, f"line {ln} does not exist")
        if op == "insert_after" and not (0 <= ln <= n):
            return Verdict(False, f"line {ln} does not exist")
        if not (lo <= ln <= hi):
            return Verdict(False, f"edit on line {ln} is outside the allowed window {lo}-{hi}")
        if op == "replace":
            if ln in seen_replace:
                return Verdict(False, "two edits replace the same line")
            seen_replace.add(ln)
            # 2. honest: no deleting / commenting-out the offending code
            new_toks = _code_tokens(str(e["text"]))
            old_toks = _code_tokens(lines[ln - 1])
            if old_toks and len(new_toks) < max(1, len(old_toks) // 2):
                return Verdict(False, f"edit removes most of line {ln} instead of fixing it")
        if not str(e["text"]).strip():
            return Verdict(False, "edit text is empty")

    fixed, mapping, touched = apply_edits(source, edits)
    if fixed == source:
        return Verdict(False, "fix does not change the code")
    after = compile_source(fixed)
    remaining = [x.to_dict() for x in after.errors]

    # 3. resolves the targeted error
    tgt_line = mapping.get(target.line, target.line)
    for a in after.errors:
        if a.code == target.code and a.line == tgt_line:
            return Verdict(False, f"recompiled: still {a.standard()}", fixed, remaining)

    # 4. safe: compare remaining errors against the ones we already had
    others = [(b.code, mapping.get(b.line, b.line)) for b in before.errors if b is not target]
    revealed = 0
    for a in after.errors:
        if a.line in touched:
            return Verdict(False, f"recompiled: the fix itself causes {a.standard()}", fixed, remaining)
        known = any(code == a.code and abs(line - a.line) <= 1 for code, line in others)
        if known:
            continue
        if a.phase == "semantic" and not before.semantic_ran:
            revealed += 1           # was hidden behind a syntax error, not caused by the fix
            continue
        return Verdict(False, f"recompiled: new error {a.standard()}", fixed, remaining)

    if not after.errors:
        reason = "recompiled with 0 errors"
    else:
        reason = f"target error fixed; {len(after.errors)} other error(s) remain"
    return Verdict(True, reason, fixed, remaining, revealed)
