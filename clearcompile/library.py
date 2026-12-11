"""C standard library subset available to MiniC programs through #include.

Each function: name -> (return type, parameter types). "..." marks a variadic
function (printf), checked separately against its format string.
"""
from __future__ import annotations

import re

HEADERS: dict[str, dict[str, tuple[str, list[str] | str]]] = {
    "stdio.h": {
        "printf": ("void", "..."),
        "puts": ("void", ["string"]),
        "putchar": ("void", ["char"]),
    },
    "math.h": {
        "sqrt": ("float", ["float"]),
        "pow": ("float", ["float", "float"]),
        "fabs": ("float", ["float"]),
        "floor": ("float", ["float"]),
        "ceil": ("float", ["float"]),
        "round": ("float", ["float"]),
        "sin": ("float", ["float"]),
        "cos": ("float", ["float"]),
        "log": ("float", ["float"]),
    },
    "stdlib.h": {
        "abs": ("int", ["int"]),
        "rand": ("int", []),
        "srand": ("void", ["int"]),
        "atoi": ("int", ["string"]),
        "atof": ("float", ["string"]),
    },
    "string.h": {
        "strlen": ("int", ["string"]),
        "strcmp": ("int", ["string", "string"]),
    },
    "ctype.h": {
        "isdigit": ("bool", ["char"]),
        "isalpha": ("bool", ["char"]),
        "isupper": ("bool", ["char"]),
        "islower": ("bool", ["char"]),
        "isspace": ("bool", ["char"]),
        "toupper": ("char", ["char"]),
        "tolower": ("char", ["char"]),
    },
}

FUNC_HEADER: dict[str, str] = {fn: h for h, fns in HEADERS.items() for fn in fns}
LIBRARY: dict[str, tuple[str, list[str] | str]] = {fn: sig for fns in HEADERS.values() for fn, sig in fns.items()}

# printf conversion specifiers we support
FORMAT_RE = re.compile(r"%([-+ 0#]*)(\d*)(?:\.(\d+))?([a-zA-Z%])")
SPEC_TYPES = {
    "d": {"int", "char", "bool"},
    "i": {"int", "char", "bool"},
    "f": {"float"},
    "s": {"string"},
    "c": {"char", "int"},
}
SPEC_FOR_TYPE = {"int": "d", "bool": "d", "float": "f", "string": "s", "char": "c"}


def format_specs(fmt: str) -> list[tuple[str, int, int]]:
    """Return (conversion letter, start, end) for every specifier except %%."""
    return [(m.group(4), m.start(), m.end()) for m in FORMAT_RE.finditer(fmt) if m.group(4) != "%"]
