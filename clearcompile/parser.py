"""Recursive-descent parser for MiniC with panic-mode error recovery.

Grammar (EBNF):

  program    = { include } { funcDecl | statement } EOF ;
  include    = "#include" "<" HEADER ">" ;
  funcDecl   = type IDENT "(" [ param { "," param } ] ")" block ;
  param      = type IDENT [ "[" "]" ] ;
  statement  = varDecl | assign ";" | ifStmt | whileStmt | forStmt
             | "return" [ expr ] ";" | "break" ";" | "continue" ";"
             | "print" "(" expr ")" ";" | block | expr ";" ;
  varDecl    = type IDENT [ "[" [ INT ] "]" ] [ "=" ( expr | "{" expr { "," expr } "}" ) ] ";" ;
  assign     = lvalue ( "=" | "+=" | "-=" ) expr | lvalue ( "++" | "--" ) ;
  lvalue     = IDENT [ "[" expr "]" ] ;
  ifStmt     = "if" "(" expr ")" statement [ "else" statement ] ;
  whileStmt  = "while" "(" expr ")" statement ;
  forStmt    = "for" "(" [ varDecl | assign ] ";" [ expr ] ";" [ assign ] ")" statement ;
  block      = "{" { statement } "}" ;
  expr       = or ;
  or         = and { "||" and } ;
  and        = equality { "&&" equality } ;
  equality   = compare { ( "==" | "!=" ) compare } ;
  compare    = term { ( "<" | "<=" | ">" | ">=" ) term } ;
  term       = factor { ( "+" | "-" ) factor } ;
  factor     = unary { ( "*" | "/" | "%" ) unary } ;
  unary      = ( "!" | "-" ) unary | primary ;
  primary    = INT | FLOAT | STRING | CHAR | "true" | "false"
             | IDENT [ "(" [ expr { "," expr } ] ")" | "[" expr "]" ] | "(" expr ")" ;
  type       = "int" | "float" | "string" | "bool" | "char" | "void" ;
"""
from __future__ import annotations

import difflib
from typing import Optional

from . import astnodes as A
from .errors import CompileError
from .lexer import Token, TYPE_KEYWORDS

ASSIGN_OPS = ("=", "+=", "-=", "++", "--")
STMT_START = {"int", "float", "string", "bool", "char", "void", "if", "while", "for",
              "return", "print", "break", "continue"}
CLOSERS = {";": "S002", ")": "S003", "}": "S003", "]": "S003"}
COMMON_TYPE_TYPOS = {"integer": "int", "String": "string", "str": "string", "boolean": "bool",
                     "double": "float", "Int": "int", "long": "int", "short": "int", "var": "int", "let": "int",
                     "Char": "char", "unsigned": "int"}


class _Sync(Exception):
    """Raised to unwind to the nearest statement boundary."""


class Parser:
    def __init__(self, tokens: list[Token]):
        self.toks = tokens
        self.pos = 0
        self.errors: list[CompileError] = []
        self._last_error_pos = -1
        self._open_braces: list[Token] = []

    # ---------- token helpers ----------
    @property
    def cur(self) -> Token:
        return self.toks[self.pos]

    @property
    def prev(self) -> Token:
        return self.toks[self.pos - 1] if self.pos > 0 else self.toks[0]

    def peek(self, k: int = 1) -> Token:
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def at(self, value: str, kind: Optional[str] = None) -> bool:
        t = self.cur
        if kind and t.kind != kind:
            return False
        return t.value == value and t.kind in ("OP", "KEYWORD")

    def advance(self) -> Token:
        t = self.cur
        if t.kind != "EOF":
            self.pos += 1
        return t

    def match(self, *values: str) -> Optional[Token]:
        if self.cur.kind in ("OP", "KEYWORD") and self.cur.value in values:
            return self.advance()
        return None

    # ---------- error helpers ----------
    def error(self, err: CompileError) -> None:
        # only one error per token position: avoids cascades
        if self.pos == self._last_error_pos:
            return
        self._last_error_pos = self.pos
        self.errors.append(err)

    def fail(self, err: CompileError):
        self.error(err)
        raise _Sync()

    def expect(self, value: str, after: str = "", hint: Optional[str] = None) -> Token:
        if self.at(value):
            return self.advance()
        found = self.cur
        code = CLOSERS.get(value, "S001")
        where = f" after {after}" if after else ""
        ctx: dict = {}
        if hint:
            ctx["hint"] = hint
        # A missing ';' or ')' belongs to the line it should end, not the next line.
        if value in (";", ")") and self.pos > 0 and (found.line > self.prev.line or found.kind == "EOF"):
            line, col = self.prev.line, self.prev.end_col
            ctx["next_line_starts_with"] = found.describe()
        else:
            line, col = found.line, found.col
        if value == ";" and found.line == self.prev.line and found.kind != "EOF":
            # same line: something unexpected sits where ';' should be
            code = "S002" if found.kind in ("IDENT", "KEYWORD") or found.value in "({" else "S001"
        ctx["previous_token"] = self.prev.describe()
        self.fail(CompileError(code, f"expected '{value}'{where} before {found.describe()}",
                               line, col, end_col=col + 1, expected=f"'{value}'",
                               found=found.describe(), context=ctx))

    def synchronize(self, start_pos: int = -1) -> None:
        """Skip tokens until a likely statement boundary."""
        # The error was reported at the end of the previous line and the
        # current token already starts a fresh statement: resume right here.
        if (self.pos != start_pos and self.pos > 0 and self.cur.line > self.prev.line
                and (self.cur.kind == "IDENT" or (self.cur.kind == "KEYWORD" and self.cur.value in STMT_START))):
            return
        start_line = self.cur.line
        while self.cur.kind != "EOF":
            if self.at(";"):
                self.advance()
                return
            if self.at("}") or self.at("{"):
                return
            if self.cur.kind == "KEYWORD" and self.cur.value in STMT_START and self.cur.line != start_line:
                return
            if self.cur.line != start_line and self.prev.line != self.cur.line:
                # new line begins: good enough boundary for line-oriented student code
                return
            self.advance()

    # ---------- program ----------
    def parse(self) -> A.Program:
        prog = A.Program(1, 1, [])
        while self.cur.kind != "EOF":
            if self.at("}"):
                t = self.advance()
                self.error(CompileError("S001", "unexpected '}' with no matching '{'", t.line, t.col,
                                        end_col=t.col + 1, found="'}'", expected="a statement",
                                        context={"hint": "extra closing brace"}))
                continue
            if self.cur.kind == "DIRECTIVE":
                t = self.advance()
                prog.body.append(A.Include(t.line, t.col, t.value))
                continue
            node = self.top_level()
            if node is not None:
                prog.body.append(node)
        return prog

    def top_level(self) -> Optional[A.Node]:
        if (self.cur.kind == "KEYWORD" and self.cur.value in TYPE_KEYWORDS
                and self.peek().kind == "IDENT" and self.peek(2).value == "("):
            try:
                return self.func_decl()
            except _Sync:
                self.synchronize()
                return None
        return self.statement()

    def func_decl(self) -> A.FuncDecl:
        ret = self.advance()
        name = self.advance()
        self.expect("(")
        params: list[A.Param] = []
        if not self.at(")"):
            while True:
                if not (self.cur.kind == "KEYWORD" and self.cur.value in TYPE_KEYWORDS):
                    self.fail(CompileError("S001", f"expected parameter type before {self.cur.describe()}",
                                           self.cur.line, self.cur.col, expected="a type",
                                           found=self.cur.describe()))
                pt = self.advance()
                pn = self.cur
                if pn.kind != "IDENT":
                    self.fail(CompileError("S005", f"expected parameter name before {pn.describe()}",
                                           pn.line, pn.col, expected="a name", found=pn.describe()))
                self.advance()
                is_arr = False
                if self.match("["):
                    self.expect("]", after=f"array parameter '{pn.value}['")
                    is_arr = True
                params.append(A.Param(pt.value, pn.value, pn.line, pn.col, is_arr))
                if not self.match(","):
                    break
        self.expect(")", after="parameter list")
        if not self.at("{"):
            self.fail(CompileError("S001", f"expected '{{' to start body of '{name.value}'",
                                   self.cur.line, self.cur.col, expected="'{'", found=self.cur.describe()))
        body = self.block()
        return A.FuncDecl(ret.line, ret.col, ret.value, name.value, params, body, end_line=self.prev.line)

    # ---------- statements ----------
    def statement(self) -> Optional[A.Node]:
        start = self.pos
        try:
            return self._statement()
        except _Sync:
            self.synchronize(start)
            if self.pos == start:
                self.advance()   # always make progress
            return None

    def _statement(self) -> Optional[A.Node]:
        t = self.cur

        if t.kind == "KEYWORD" and t.value in TYPE_KEYWORDS:
            if self.peek().kind == "IDENT" and self.peek(2).value == "(":
                self.fail(CompileError("S001", f"function '{self.peek().value}' must be declared at top level",
                                       t.line, t.col, found=f"'{self.peek().value}'",
                                       context={"hint": "functions cannot be nested inside blocks"}))
            node = self.var_decl()
            self.expect(";", after="declaration")
            return node

        # unknown type name: `integer x = 5;`
        if t.kind == "IDENT" and self.peek().kind == "IDENT" and self.peek().line == t.line:
            guess = COMMON_TYPE_TYPOS.get(t.value) or next(iter(difflib.get_close_matches(
                t.value, sorted(TYPE_KEYWORDS), n=1, cutoff=0.5)), None)
            self.advance()
            self.fail(CompileError("S007", f"unknown type name '{t.value}'", t.line, t.col,
                                   end_col=t.col + len(t.value), found=f"'{t.value}'", expected="a type",
                                   context={"suggestion": guess, "valid_types": sorted(TYPE_KEYWORDS - {"void"})}))

        if t.kind == "DIRECTIVE":
            self.advance()
            self.fail(CompileError("S001", "#include must be at the top of the file", t.line, t.col,
                                   found=t.describe(), context={"hint": "move #include lines above your code"}))

        if self.at("if"):
            return self.if_stmt()
        if self.at("while"):
            self.advance()
            self.expect("(", after="'while'")
            cond = self.condition()
            self.expect(")", after="condition")
            return A.While(t.line, t.col, cond, self.body_stmt())
        if self.at("for"):
            return self.for_stmt()
        if self.at("return"):
            self.advance()
            value = None if self.at(";") or (self.cur.line != t.line) else self.expression()
            self.expect(";", after="return")
            return A.Return(t.line, t.col, value)
        if self.at("break") or self.at("continue"):
            self.advance()
            self.expect(";", after=f"'{t.value}'")
            return A.Break(t.line, t.col) if t.value == "break" else A.Continue(t.line, t.col)
        if self.at("print"):
            self.advance()
            self.expect("(", after="'print'")
            value = self.expression()
            self.expect(")", after="print argument")
            self.expect(";", after="print statement")
            return A.Print(t.line, t.col, value)
        if self.at("{"):
            return self.block()
        if self.at("else"):
            self.advance()
            self.fail(CompileError("S001", "'else' without a previous 'if'", t.line, t.col,
                                   found="'else'", expected="a statement"))

        node = self.simple_statement()
        self.expect(";", after="assignment" if isinstance(node, A.Assign) else "expression")
        return node

    def simple_statement(self) -> A.Node:
        """An assignment (x = ..., a[i] += ..., x++) or an expression, without the ';'."""
        t = self.cur
        if t.kind == "IDENT" and self.peek().kind == "OP" and self.peek().value in ASSIGN_OPS:
            return self.assignment()
        expr = self.expression()
        if isinstance(expr, A.Index) and self.cur.kind == "OP" and self.cur.value in ASSIGN_OPS:
            op = self.advance()
            if op.value in ("++", "--"):
                one = A.Literal(op.line, op.col, 1, "int")
                return A.Assign(t.line, t.col, expr.name, "+=" if op.value == "++" else "-=", one, index=expr.index)
            return A.Assign(t.line, t.col, expr.name, op.value, self.expression(), index=expr.index)
        if self.at("=") or self.at("+=") or self.at("-="):
            self.fail(CompileError("S006", "lvalue required as left operand of assignment",
                                   self.cur.line, self.cur.col, found=self.cur.describe(),
                                   context={"hint": "only a variable or an array element can be on the left of '='"}))
        return A.ExprStmt(t.line, t.col, expr)

    def var_decl(self) -> A.VarDecl:
        ty = self.advance()
        name = self.cur
        if name.kind != "IDENT":
            reason = {}
            if name.kind == "KEYWORD":
                reason = {"hint": f"'{name.value}' is a reserved word and cannot be a variable name"}
            elif name.kind in ("INT", "FLOAT"):
                reason = {"hint": "variable names cannot start with a digit"}
            self.fail(CompileError("S005", f"expected identifier after '{ty.value}' before {name.describe()}",
                                   name.line, name.col, expected="a variable name", found=name.describe(),
                                   context=reason))
        self.advance()
        is_array, size = False, None
        if self.at("["):
            lb = self.advance()
            is_array = True
            if self.cur.kind == "INT":
                size = int(self.advance().value)
                if size <= 0:
                    self.fail(CompileError("S008", f"size of array '{name.value}' must be greater than 0",
                                           lb.line, lb.col, found=str(size), context={"name": name.value}))
            elif not self.at("]"):
                bad = self.cur
                self.fail(CompileError("S008", f"size of array '{name.value}' must be a whole number",
                                       bad.line, bad.col, found=bad.describe(),
                                       context={"name": name.value, "hint": "write the size as a number, e.g. int a[5];"}))
            self.expect("]", after=f"array size of '{name.value}'")
        init = None
        if self.match("="):
            if self.at("{"):
                lb = self.advance()
                elems: list[A.Node] = []
                if not self.at("}"):
                    elems.append(self.expression())
                    while self.match(","):
                        if self.at("}"):
                            break   # trailing comma is fine
                        elems.append(self.expression())
                self.expect("}", after="array initializer")
                init = A.ArrayInit(lb.line, lb.col, elems)
            else:
                init = self.expression()
        elif self.cur.kind in ("INT", "FLOAT", "STRING", "CHAR") or self.at("true") or self.at("false"):
            self.fail(CompileError("S001", f"expected '=' before {self.cur.describe()}",
                                   self.cur.line, self.cur.col, expected="'='", found=self.cur.describe()))
        if is_array and size is None and not isinstance(init, A.ArrayInit):
            self.fail(CompileError("S008", f"array size missing in '{name.value}'", name.line, name.col,
                                   context={"name": name.value,
                                            "hint": "give a size like int a[5]; or a list like int a[] = {1, 2, 3};"}))
        return A.VarDecl(ty.line, ty.col, ty.value, name.value, init, name_col=name.col,
                         is_array=is_array, size=size)

    def assignment(self) -> A.Assign:
        name = self.advance()
        op = self.advance()
        if op.value in ("++", "--"):
            one = A.Literal(op.line, op.col, 1, "int")
            return A.Assign(name.line, name.col, name.value, "+=" if op.value == "++" else "-=", one)
        return A.Assign(name.line, name.col, name.value, op.value, self.expression())

    def if_stmt(self) -> A.If:
        t = self.advance()
        self.expect("(", after="'if'")
        cond = self.condition()
        self.expect(")", after="condition")
        then = self.body_stmt()
        other = None
        if self.match("else"):
            other = self.body_stmt()
        return A.If(t.line, t.col, cond, then, other)

    def condition(self) -> A.Node:
        cond = self.expression()
        if self.at("="):
            self.fail(CompileError("S001", "expected ')' before '='", self.cur.line, self.cur.col,
                                   expected="')'", found="'='",
                                   context={"hint": "use '==' to compare; '=' assigns"}))
        return cond

    def body_stmt(self) -> A.Node:
        if self.cur.kind == "EOF":
            self.fail(CompileError("S004", "expected a statement before end of file", self.prev.line,
                                   self.prev.end_col, expected="a statement", found="end of file"))
        node = self.statement()
        return node if node is not None else A.Block(self.cur.line, self.cur.col, [])

    def for_stmt(self) -> A.For:
        t = self.advance()
        self.expect("(", after="'for'")
        init = None
        if not self.at(";"):
            if self.cur.kind == "KEYWORD" and self.cur.value in TYPE_KEYWORDS:
                init = self.var_decl()
            else:
                init = self.simple_statement()
        self.expect(";", after="for-loop initializer")
        cond = None if self.at(";") else self.condition()
        self.expect(";", after="for-loop condition")
        step = None
        if not self.at(")"):
            step = self.simple_statement()
        self.expect(")", after="for-loop header")
        return A.For(t.line, t.col, init, cond, step, self.body_stmt())

    def block(self) -> A.Block:
        open_tok = self.expect("{")
        self._open_braces.append(open_tok)
        body: list[A.Node] = []
        while not self.at("}"):
            if self.cur.kind == "EOF":
                self._open_braces.pop()
                self.error(CompileError("S003", f"expected '}}' at end of input (block opened on line {open_tok.line})",
                                        open_tok.line, open_tok.col, end_col=open_tok.col + 1,
                                        expected="'}'", found="end of file",
                                        context={"open_line": open_tok.line, "eof_line": self.cur.line,
                                                 "fix_window": [open_tok.line, self.cur.line + 1]}))
                return A.Block(open_tok.line, open_tok.col, body)
            node = self.statement()
            if node is not None:
                body.append(node)
        self.advance()
        self._open_braces.pop()
        return A.Block(open_tok.line, open_tok.col, body)

    # ---------- expressions ----------
    def expression(self) -> A.Node:
        return self.binary_level(0)

    LEVELS = [("||",), ("&&",), ("==", "!="), ("<", "<=", ">", ">="), ("+", "-"), ("*", "/", "%")]

    def binary_level(self, i: int) -> A.Node:
        if i == len(self.LEVELS):
            return self.unary()
        left = self.binary_level(i + 1)
        while self.cur.kind == "OP" and self.cur.value in self.LEVELS[i]:
            op = self.advance()
            right = self.binary_level(i + 1)
            left = A.Binary(op.line, op.col, op.value, left, right)
        return left

    def unary(self) -> A.Node:
        if self.cur.kind == "OP" and self.cur.value in ("!", "-"):
            op = self.advance()
            return A.Unary(op.line, op.col, op.value, self.unary())
        return self.primary()

    def primary(self) -> A.Node:
        t = self.cur
        if t.kind == "INT":
            self.advance()
            return A.Literal(t.line, t.col, int(t.value), "int")
        if t.kind == "FLOAT":
            self.advance()
            return A.Literal(t.line, t.col, float(t.value), "float")
        if t.kind == "STRING":
            self.advance()
            return A.Literal(t.line, t.col, t.value, "string")
        if t.kind == "CHAR":
            self.advance()
            return A.Literal(t.line, t.col, t.value, "char")
        if t.kind == "KEYWORD" and t.value in ("true", "false"):
            self.advance()
            return A.Literal(t.line, t.col, t.value == "true", "bool")
        if t.kind == "IDENT":
            self.advance()
            if self.match("("):
                args: list[A.Node] = []
                if not self.at(")"):
                    args.append(self.expression())
                    while self.match(","):
                        args.append(self.expression())
                self.expect(")", after=f"arguments to '{t.value}'")
                return A.Call(t.line, t.col, t.value, args)
            if self.match("["):
                idx = self.expression()
                self.expect("]", after=f"index of '{t.value}'")
                if self.at("["):
                    self.fail(CompileError("S001", "MiniC arrays have one dimension", self.cur.line, self.cur.col,
                                           found="'['", context={"hint": "2-D arrays like a[i][j] are not supported"}))
                return A.Index(t.line, t.col, t.value, idx)
            return A.Var(t.line, t.col, t.value)
        if self.match("("):
            e = self.expression()
            self.expect(")", after="expression")
            return e
        # error: no expression here
        if t.kind == "EOF" or (self.pos > 0 and t.line > self.prev.line):
            line, col = self.prev.line, self.prev.end_col
        else:
            line, col = t.line, t.col
        ctx = {"previous_token": self.prev.describe()}
        if t.kind == "KEYWORD" and t.value in TYPE_KEYWORDS:
            ctx["hint"] = f"'{t.value}' is a type, not a value"
        self.fail(CompileError("S004", f"expected expression before {t.describe()}", line, col,
                               end_col=col + 1, expected="an expression", found=t.describe(), context=ctx))


def parse(tokens: list[Token]) -> tuple[A.Program, list[CompileError]]:
    p = Parser(tokens)
    prog = p.parse()
    return prog, p.errors
