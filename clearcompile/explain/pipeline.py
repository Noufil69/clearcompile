"""Steps 4-5 of ClearCompile: explain each error, then verify the fix by recompiling.

Per error:
  1. Ask the LLM (if configured) for an explanation + minimal fix.
  2. Verify: grounding check on the explanation, then the recompile check on the fix.
  3. On rejection, retry ONCE, telling the LLM why it was rejected.
  4. Still rejected (or no LLM)? Use the built-in explanation; its fix is verified the same way.
The student only ever sees a fix that passed verification.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from typing import Any, Callable, Optional

from ..compiler import CompileResult, compile_source
from ..errors import CompileError
from . import llm, templates
from .fixes import apply_edits, verify_fix

MAX_EXPLAINED = 5
LLMFn = Callable[..., tuple[dict, dict]]

_cache: "OrderedDict[str, dict]" = OrderedDict()
_CACHE_SIZE = 512


def _cache_key(source: str, err: CompileError) -> str:
    return hashlib.sha256(f"{err.code}|{err.line}|{err.col}|{source}".encode()).hexdigest()


def _allowed_lines(err: CompileError) -> set[int]:
    allowed = {err.line - 1, err.line, err.line + 1}
    for k in ("previous_line", "open_line", "declared_line", "function_line", "eof_line"):
        v = err.context.get(k)
        if isinstance(v, int):
            allowed.update({v - 1, v, v + 1})
    w = err.context.get("fix_window")
    if w:
        allowed.update(range(int(w[0]), int(w[1]) + 1))
    return allowed


def check_grounding(explanation: str, err: CompileError) -> Optional[str]:
    """Reject explanations that point the student at the wrong line."""
    if len(explanation.split()) > 90:
        return "explanation is too long"
    allowed = _allowed_lines(err)
    for m in re.finditer(r"\blines?\s+(\d+)", explanation, re.I):
        if int(m.group(1)) not in allowed:
            return f"explanation mentions line {m.group(1)} but the error is on line {err.line}"
    return None


def make_diff(source: str, edits: list[dict]) -> list[dict]:
    lines = source.split("\n")
    out = []
    for e in sorted(edits, key=lambda x: int(x["line"])):
        ln = int(e["line"])
        if e.get("op", "replace") == "insert_after":
            out.append({"line": ln, "op": "insert_after", "before": None, "after": e["text"]})
        else:
            out.append({"line": ln, "op": "replace", "before": lines[ln - 1], "after": e["text"]})
    return out


def _try_fix(source: str, before: CompileResult, err: CompileError, edits) -> tuple[Optional[dict], Optional[str]]:
    if not edits:
        return None, None
    v = verify_fix(source, before, err, edits)
    if not v.ok:
        return None, v.reason
    return {"edits": edits, "diff": make_diff(source, edits), "fixed_source": v.fixed_source,
            "verification": v.to_dict()}, None


def explain_error(source: str, before: CompileResult, err: CompileError, use_llm: bool = True,
                  llm_fn: Optional[LLMFn] = None) -> dict[str, Any]:
    key = _cache_key(source, err)
    if use_llm and key in _cache:
        _cache.move_to_end(key)
        return {**_cache[key], "cached": True}

    attempts: list[dict] = []
    result: Optional[dict] = None
    llm_error: Optional[str] = None
    usage: list[dict] = []

    if use_llm:
        fn = llm_fn or llm.ask
        reason, prev = None, None
        for attempt in range(2):
            try:
                reply, info = fn(err, source, retry_reason=reason, previous=prev)
                usage.append(info)
            except llm.LLMUnavailable as e:
                llm_error = str(e)
                break
            explanation, edits = reply["explanation"], reply["edits"]
            reason = check_grounding(explanation, err)
            fix = None
            if reason is None and edits:
                fix, reason = _try_fix(source, before, err, edits)
            if reason is None:
                attempts.append({"source": "llm", "accepted": True})
                result = {"explanation": explanation, "explained_by": "llm", "fix": fix}
                break
            attempts.append({"source": "llm", "accepted": False, "reason": reason, "edits": edits})
            prev = edits

    if result is None:
        explanation, edits = templates.explain(err, source)
        fix, reason = _try_fix(source, before, err, edits)
        attempts.append({"source": "builtin", "accepted": True,
                         **({"fix_rejected": reason} if reason else {})})
        result = {"explanation": explanation, "explained_by": "builtin", "fix": fix}

    out = {**result, "attempts": attempts, "llm_error": llm_error, "usage": usage, "cached": False}
    if result["explained_by"] == "llm":
        _cache[key] = out
        if len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return out


def explain_program(source: str, use_llm: bool = True, llm_fn: Optional[LLMFn] = None,
                    max_explained: int = MAX_EXPLAINED) -> dict[str, Any]:
    before = compile_source(source)
    items = []
    for i, err in enumerate(before.errors):
        item: dict[str, Any] = {"error": err.to_dict()}
        if i < max_explained:
            item.update(explain_error(source, before, err, use_llm=use_llm, llm_fn=llm_fn))
        items.append(item)
    return {"compile": before, "items": items}


def fix_all(source: str, max_rounds: int = 10) -> tuple[str, int]:
    """Apply verified built-in fixes repeatedly. Used by the 'fix everything' button and evaluation."""
    applied = 0
    for _ in range(max_rounds):
        res = compile_source(source)
        progressed = False
        for err in res.errors:
            _, edits = templates.explain(err, source)
            fix, _ = _try_fix(source, res, err, edits)
            if fix:
                source = fix["fixed_source"]
                applied += 1
                progressed = True
                break
        if not progressed:
            break
    return source, applied


__all__ = ["explain_program", "explain_error", "check_grounding", "fix_all", "apply_edits", "make_diff"]
