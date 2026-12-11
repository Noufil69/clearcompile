"""Lexer: turns MiniC source text into a list of tokens.

Lexical errors are recorded and the lexer keeps going, so one bad
character never hides the rest of the program.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import CompileError

KEYWORDS = {
    "int", "float", "string", "bool", "char", "void",
    "if", "else", "while", "for", "return", "break", "continue",
    "true", "false", "print",
}

TYPE_KEYWORDS = {"int", "float", "string", "bool", "char", "void"}

TWO_CHAR = {"==", "!=", "<=", ">=", "&&", "||", "++", "--", "+=", "-="}
ONE_CHAR = set("+-*/%=<>!(){}[],;")
ESCAPES = {"n": "\n", "t": "\t", "0": "\0", "\\": "\\", "'": "'", '"': '"'}
INCLUDE_RE = re.compile(r'#\s*include\s*[<"]\s*([A-Za-z0-9_./]+)\s*[>"]\s*$')


@dataclass
class Token:
    kind: str      # IDENT, INT, FLOAT, STRING, CHAR, KEYWORD, OP, DIRECTIVE, EOF
    value: str
    line: int
    col: int

    @property
    def end_col(self) -> int:
        n = len(self.value) + (2 if self.kind in ("STRING", "CHAR") else 0)
        return self.col + max(n, 1)

    def describe(self) -> str:
        if self.kind == "EOF":
            return "end of file"
        if self.kind == "STRING":
            return f'"{self.value}"'
        if self.kind == "CHAR":
            return repr(self.value)
        if self.kind == "DIRECTIVE":
            return f"'#include <{self.value}>'"
        return f"'{self.value}'"

    def to_dict(self) -> dict:
        return {"kind": self.kind, "value": self.value, "line": self.line, "col": self.col}


def tokenize(source: str) -> tuple[list[Token], list[CompileError]]:
    tokens: list[Token] = []
    errors: list[CompileError] = []
    i, line, col = 0, 1, 1
    n = len(source)

    def advance(k: int = 1) -> None:
        nonlocal i, line, col
        for _ in range(k):
            if i < n and source[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        ch = source[i]

        if ch in " \t\r\n":
            advance()
            continue

        # comments: // to end of line, /* ... */
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                advance()
            continue
        if source.startswith("/*", i):
            start_line, start_col = line, col
            advance(2)
            while i < n and not source.startswith("*/", i):
                advance()
            if i >= n:
                errors.append(CompileError("S001", "unterminated comment", start_line, start_col,
                                           expected="'*/'", found="end of file"))
            else:
                advance(2)
            continue

        start_line, start_col = line, col

        # preprocessor line: only #include <header> is supported
        if ch == "#" and not source[source.rfind("\n", 0, i) + 1:i].strip():
            end = source.find("\n", i)
            end = n if end == -1 else end
            text = source[i:end].rstrip()
            m = INCLUDE_RE.match(text)
            if m:
                tokens.append(Token("DIRECTIVE", m.group(1), start_line, start_col))
            else:
                word = re.match(r"#\s*(\w*)", text).group(1)
                hint = ("write it as #include <header.h>" if word == "include"
                        else "MiniC only supports #include; there is no #define, #if or macros")
                errors.append(CompileError("L005", f"invalid preprocessing directive '{text[:40]}'",
                                           start_line, start_col, end_col=start_col + len(text),
                                           found=f"'{text[:40]}'",
                                           context={"directive": word, "text": text, "hint": hint}))
            advance(end - i)
            continue

        # character literal: 'a', '\n'
        if ch == "'":
            j = i + 1
            val = None
            if j < n and source[j] == "\\" and j + 1 < n:
                val = ESCAPES.get(source[j + 1], source[j + 1])
                j += 2
            elif j < n and source[j] not in "'\n":
                val = source[j]
                j += 1
            if val is not None and j < n and source[j] == "'":
                advance(j - i + 1)
                tokens.append(Token("CHAR", val, start_line, start_col))
                continue
            # not a valid one-character literal: find the closing quote on this line
            k = i + 1
            while k < n and source[k] not in "'\n":
                k += 1
            if k < n and source[k] == "'":
                text = source[i:k + 1]
                empty = k == i + 1
                errors.append(CompileError(
                    "L004", "empty character constant" if empty else "multi-character character constant",
                    start_line, start_col, end_col=start_col + len(text), found=text,
                    context={"literal": text, "empty": empty}))
                advance(k - i + 1)
                tokens.append(Token("STRING", text[1:-1], start_line, start_col))
                continue
            text = source[i:k]
            errors.append(CompileError("L002", "missing terminating ' character", start_line, start_col,
                                       end_col=start_col + len(text), expected="\"'\"", found="end of line",
                                       context={"literal": text, "quote": "'"}))
            advance(k - i)
            tokens.append(Token("CHAR", "?", start_line, start_col))
            continue

        if ch.isdigit():
            j = i
            while j < n and source[j].isdigit():
                j += 1
            kind = "INT"
            if j < n and source[j] == "." and j + 1 < n and source[j + 1].isdigit():
                j += 1
                while j < n and source[j].isdigit():
                    j += 1
                kind = "FLOAT"
            # identifier chars glued to a number: 12abc
            if j < n and (source[j].isalpha() or source[j] == "_"):
                k = j
                while k < n and (source[k].isalnum() or source[k] == "_"):
                    k += 1
                text = source[i:k]
                errors.append(CompileError("L003", f"invalid number literal '{text}'", start_line, start_col,
                                           end_col=start_col + len(text), found=f"'{text}'",
                                           context={"literal": text}))
                advance(k - i)
                # emit a placeholder number so the parser does not cascade
                tokens.append(Token("INT", "0", start_line, start_col))
                continue
            text = source[i:j]
            advance(j - i)
            tokens.append(Token(kind, text, start_line, start_col))
            continue

        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            text = source[i:j]
            advance(j - i)
            tokens.append(Token("KEYWORD" if text in KEYWORDS else "IDENT", text, start_line, start_col))
            continue

        if ch == '"':
            j = i + 1
            buf = []
            closed = False
            while j < n and source[j] != "\n":
                if source[j] == "\\" and j + 1 < n:
                    esc = source[j + 1]
                    buf.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(esc, esc))
                    j += 2
                    continue
                if source[j] == '"':
                    closed = True
                    break
                buf.append(source[j])
                j += 1
            if not closed:
                text = source[i:j]
                errors.append(CompileError("L002", "missing terminating \" character", start_line, start_col,
                                           end_col=start_col + len(text), expected='\'"\'',
                                           found="end of line", context={"literal": text}))
                advance(j - i)
                tokens.append(Token("STRING", "".join(buf), start_line, start_col))
                continue
            advance(j - i + 1)
            tokens.append(Token("STRING", "".join(buf), start_line, start_col))
            continue

        # wrong quote characters: report once, then lex the text as a string anyway
        if ch in "“”‘’":
            closers = "’‘'" if ch in "‘’" else "”“\""
            j = i + 1
            while j < n and source[j] != "\n" and source[j] not in closers:
                j += 1
            if j < n and source[j] in closers:
                text = source[i:j + 1]
                errors.append(CompileError("L001", f"stray '{ch}' in program", start_line, start_col,
                                           end_col=start_col + len(text), found=f"'{ch}'",
                                           context={"char": ch, "hint": '"', "literal": text}))
                advance(j - i + 1)
                tokens.append(Token("STRING", text[1:-1], start_line, start_col))
                continue

        two = source[i:i + 2]
        if two in TWO_CHAR:
            advance(2)
            tokens.append(Token("OP", two, start_line, start_col))
            continue
        if ch in ONE_CHAR:
            advance()
            tokens.append(Token("OP", ch, start_line, start_col))
            continue

        hint = None
        if ch in "“”":
            hint = '"'
        elif ch in "‘’":
            hint = '"'
        elif ch == "&":
            hint = "&&"
        elif ch == "|":
            hint = "||"
        elif ch == "#":
            hint = "'#' is only allowed at the start of a line, for #include"
        errors.append(CompileError("L001", f"stray '{ch}' in program", start_line, start_col,
                                   end_col=start_col + 1, found=f"'{ch}'",
                                   context={"char": ch, "hint": hint} if hint else {"char": ch}))
        advance()

    tokens.append(Token("EOF", "", line, col))
    return tokens, errors
