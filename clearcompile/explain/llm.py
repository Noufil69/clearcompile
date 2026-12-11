"""Minimal Claude API client (standard library only, no SDK needed).

Reads configuration from environment variables:
  ANTHROPIC_API_KEY   - required to enable LLM explanations
  CLEARCOMPILE_MODEL  - default: claude-haiku-5-5 (cheap and fast)
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Optional

from ..errors import CompileError

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-5-5"

SYSTEM_PROMPT = """You are the error explainer inside ClearCompile, a compiler for MiniC, a small C-like teaching language.
You receive ONE compiler error record (produced by the compiler itself, so it is accurate) and the student's program with line numbers.

MiniC facts: types int, float, string, bool, char ('a', single quotes, ONE character), void (functions only).
Statements end with ';'. Blocks use { }. if/while/for need ( ) around the condition and it must be bool.
Text uses double quotes. '+' joins strings (string + char works); numbers are NOT converted automatically, use str(x).
char and int convert to float, char converts to int, never the reverse. Functions are declared at top level.
Arrays are one-dimensional: int a[5]; int b[] = {1, 2, 3}; indexes start at 0; whole arrays can't be assigned,
printed or compared; array parameters are written int a[]. Strings can be read with s[i] (gives a char) but not changed.
Always available: print(x), len(s or array), str(x). C library functions need their header, added at the top:
#include <stdio.h> printf puts putchar | <math.h> sqrt pow fabs floor ceil round sin cos log |
<stdlib.h> abs rand srand atoi atof | <string.h> strlen strcmp | <ctype.h> isdigit isalpha isupper islower isspace toupper tolower.
printf placeholders: %d int/char/bool, %f float (%.2f), %s string, %c char, %% percent. No #define or other directives.

Reply with ONLY a JSON object, no markdown fences:
{"explanation": "...", "edits": [ {"op": "replace", "line": N, "text": "full new text of line N"} ]}

Rules:
- explanation: at most 60 words, for a beginner, plain English, no jargon like 'token' or 'lvalue'. Say what is wrong, why, and what to do. Mention the line number.
- edits: the SMALLEST change that fixes THIS error only. Usually one edit. Keep the student's intent: never delete or comment out their code to make the error disappear.
  "replace" gives the complete new text of that line (keep its indentation). Use {"op": "insert_after", "line": N, "text": "..."} to add a new line after line N.
  Only edit lines near the error. If no safe small fix exists, use "edits": [].
- Your fix will be checked by recompiling the program. If it does not compile, it is thrown away."""


class LLMUnavailable(Exception):
    pass


def is_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def build_user_prompt(err: CompileError, source: str, retry_reason: Optional[str] = None,
                      previous: Optional[dict] = None) -> str:
    numbered = "\n".join(f"{i:>3} | {l}" for i, l in enumerate(source.split("\n"), 1))
    record = {
        "code": err.code, "class": err.error_class, "title": err.title,
        "compiler_message": err.standard(), "line": err.line, "column": err.col,
        "expected": err.expected, "found": err.found,
        "facts": {k: v for k, v in err.context.items() if k != "fix_window"},
    }
    msg = f"Error record:\n{json.dumps(record, indent=2)}\n\nProgram:\n{numbered}"
    if retry_reason:
        msg += (f"\n\nYour previous answer was rejected.\nPrevious edits: {json.dumps(previous)}\n"
                f"Reason: {retry_reason}\nTry again with a different, minimal fix.")
    return msg


def parse_reply(text: str) -> dict[str, Any]:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in reply")
    data = json.loads(m.group(0))
    if not isinstance(data.get("explanation"), str) or not data["explanation"].strip():
        raise ValueError("missing explanation")
    edits = data.get("edits") or []
    if not isinstance(edits, list):
        raise ValueError("edits must be a list")
    return {"explanation": data["explanation"].strip(), "edits": edits}


def ask(err: CompileError, source: str, retry_reason: Optional[str] = None,
        previous: Optional[dict] = None, timeout: float = 25.0) -> tuple[dict, dict]:
    """Call Claude. Returns (parsed reply, usage info). Raises LLMUnavailable on any failure."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise LLMUnavailable("no API key configured")
    model = os.environ.get("CLEARCOMPILE_MODEL", DEFAULT_MODEL)
    body = {
        "model": model,
        "max_tokens": 600,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": build_user_prompt(err, source, retry_reason, previous)}],
    }
    req = urllib.request.Request(
        API_URL, data=json.dumps(body).encode(), method="POST",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:200]
        raise LLMUnavailable(f"API error {e.code}: {detail}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMUnavailable(f"network error: {e}") from e
    text = "".join(b.get("text", "") for b in payload.get("content", []) if b.get("type") == "text")
    try:
        parsed = parse_reply(text)
    except (ValueError, json.JSONDecodeError) as e:
        raise LLMUnavailable(f"unreadable reply: {e}") from e
    return parsed, {"model": payload.get("model", model), **(payload.get("usage") or {})}
