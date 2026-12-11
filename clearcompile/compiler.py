"""Front-end driver: lexer -> parser -> semantic analysis."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import astnodes as A
from .errors import CompileError
from .lexer import Token, tokenize
from .parser import parse
from .semantic import analyze

MAX_ERRORS = 10


@dataclass
class CompileResult:
    source: str
    tokens: list[Token]
    ast: Optional[A.Program]
    errors: list[CompileError] = field(default_factory=list)
    semantic_ran: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self, include_tokens: bool = True) -> dict:
        d = {
            "ok": self.ok,
            "errors": [e.to_dict() for e in self.errors],
            "semantic_ran": self.semantic_ran,
            "ast": self.ast.to_dict() if self.ast else None,
        }
        if include_tokens:
            d["tokens"] = [t.to_dict() for t in self.tokens if t.kind != "EOF"]
        return d


def compile_source(source: str) -> CompileResult:
    tokens, lex_errors = tokenize(source)
    ast, syn_errors = parse(tokens)
    # A bad character usually breaks the parse of its own line too; the
    # lexical error is the real cause, so hide syntax noise on that line.
    lex_lines = {e.line for e in lex_errors}
    syn_errors = [e for e in syn_errors if e.line not in lex_lines]
    errors = sorted(lex_errors + syn_errors, key=lambda e: (e.line, e.col))
    semantic_ran = False
    # Semantic checks only make sense on a tree that parsed cleanly;
    # running them on a broken tree is the classic source of cascades.
    if not errors:
        errors = analyze(ast)
        semantic_ran = True
    return CompileResult(source, tokens, ast, errors[:MAX_ERRORS], semantic_ran)
