"""Structured error records produced by every compiler phase.

The error record is the contract between the compiler and the explainer:
the LLM never sees raw stack traces, only these fields.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional

# code -> (class, short title)
ERROR_CODES: dict[str, tuple[str, str]] = {
    # Lexical
    "L001": ("lexical", "Invalid character"),
    "L002": ("lexical", "Unterminated string"),
    "L003": ("lexical", "Malformed number"),
    "L004": ("lexical", "Bad character literal"),
    "L005": ("lexical", "Unsupported preprocessor directive"),
    # Syntax
    "S001": ("syntax", "Unexpected token"),
    "S002": ("syntax", "Missing semicolon"),
    "S003": ("syntax", "Missing closing bracket"),
    "S004": ("syntax", "Expected an expression"),
    "S005": ("syntax", "Expected a name"),
    "S006": ("syntax", "Invalid assignment target"),
    "S007": ("syntax", "Unknown type name"),
    "S008": ("syntax", "Invalid array size"),
    # Names / scope
    "N001": ("name", "Undeclared variable"),
    "N002": ("name", "Duplicate declaration"),
    "N003": ("name", "Undeclared function"),
    "N004": ("name", "Not a function"),
    "N005": ("name", "Unknown header"),
    "N006": ("name", "Missing #include"),
    # Types
    "T001": ("type", "Type mismatch"),
    "T002": ("type", "Invalid operand types"),
    "T003": ("type", "Condition is not a bool"),
    "T004": ("type", "Wrong return type"),
    "T005": ("type", "Missing return"),
    "T006": ("type", "Void variable"),
    "T007": ("type", "Invalid array use"),
    "T008": ("type", "Array index is not an int"),
    "T009": ("type", "Not an array"),
    "T010": ("type", "Array index out of bounds"),
    "T011": ("type", "Too many initializers"),
    # Functions
    "F001": ("function", "Wrong number of arguments"),
    "F002": ("function", "Wrong argument type"),
    "F003": ("function", "Void value used"),
    "F004": ("function", "Return outside function"),
    "F005": ("function", "Break outside loop"),
    "F006": ("function", "printf format mismatch"),
}


@dataclass
class CompileError:
    code: str
    message: str                      # the "standard" terse compiler message
    line: int
    col: int
    end_col: Optional[int] = None
    expected: Optional[str] = None
    found: Optional[str] = None
    context: dict[str, Any] = field(default_factory=dict)  # extra facts (types, names, suggestions)

    @property
    def error_class(self) -> str:
        return ERROR_CODES[self.code][0]

    @property
    def title(self) -> str:
        return ERROR_CODES[self.code][1]

    @property
    def phase(self) -> str:
        c = self.error_class
        return c if c in ("lexical", "syntax") else "semantic"

    def standard(self) -> str:
        """GCC-style one-liner, what a normal compiler would print."""
        return f"{self.line}:{self.col}: error: {self.message}"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["error_class"] = self.error_class
        d["phase"] = self.phase
        d["title"] = self.title
        d["standard"] = self.standard()
        return d

    def signature(self) -> tuple[str, int]:
        return (self.code, self.line)
