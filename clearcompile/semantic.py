"""Semantic analysis: scopes, name resolution and type checking.

Uses an internal 'error' type so that one mistake does not produce a
chain of follow-on errors (e.g. an undeclared variable is reported once,
then treated as 'error' everywhere it is used).

Types are strings: int, float, string, bool, char, void, and arrays as
"int[]", "char[]", ... Every expression node gets its type stored in
node._type, which the interpreter uses for C-style char arithmetic.
"""
from __future__ import annotations

import difflib
from typing import Optional

from . import astnodes as A
from .errors import CompileError
from .library import FUNC_HEADER, HEADERS, LIBRARY, SPEC_TYPES, format_specs

ERR = "error"
NUMERIC = {"int", "float"}
NUMLIKE = {"int", "float", "char"}      # char takes part in arithmetic like in C

BUILTINS: dict[str, tuple[str, list[str]]] = {
    # MiniC's own helpers, always available. "any" accepts every non-void type.
    "len": ("int", ["string|array"]),
    "str": ("string", ["any"]),
}


def is_array(t: str) -> bool:
    return t.endswith("[]")


def elem(t: str) -> str:
    return t[:-2]


def assignable(target: str, src: str) -> bool:
    if ERR in (target, src):
        return True
    if target == src:
        return True
    if target == "float" and src in ("int", "char"):
        return True
    if target == "int" and src == "char":
        return True
    return False


def _literal_int(n: A.Node) -> Optional[int]:
    if isinstance(n, A.Literal) and n.type == "int":
        return n.value
    if isinstance(n, A.Unary) and n.op == "-" and isinstance(n.operand, A.Literal) and n.operand.type == "int":
        return -n.operand.value
    return None


class Analyzer:
    def __init__(self) -> None:
        self.errors: list[CompileError] = []
        self.scopes: list[dict[str, tuple[str, int, Optional[int]]]] = [{}]   # name -> (type, line, size)
        self.funcs: dict[str, A.FuncDecl] = {}
        self.includes: set[str] = set()
        self.current_func: Optional[A.FuncDecl] = None
        self.loop_depth = 0
        self._reported_undeclared: set[str] = set()
        self._reported_missing_header: set[str] = set()

    # ---------- helpers ----------
    def err(self, code: str, msg: str, node, **kw) -> None:
        self.errors.append(CompileError(code, msg, node.line, node.col, **kw))

    def lookup(self, name: str):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def visible_names(self) -> list[str]:
        names: set[str] = set()
        for s in self.scopes:
            names.update(s)
        return sorted(names)

    def declare(self, name: str, ty: str, node, col: Optional[int] = None, size: Optional[int] = None) -> None:
        scope = self.scopes[-1]
        if name in scope:
            prev_type, prev_line, _ = scope[name]
            self.errors.append(CompileError(
                "N002", f"redeclaration of '{name}'", node.line, col or node.col, found=f"'{name}'",
                context={"name": name, "previous_line": prev_line, "previous_type": prev_type, "new_type": ty}))
            return
        scope[name] = (ty, node.line, size)

    # ---------- entry ----------
    def run(self, prog: A.Program) -> list[CompileError]:
        for node in prog.body:
            if isinstance(node, A.Include):
                if node.header in HEADERS:
                    self.includes.add(node.header)
                else:
                    sugg = difflib.get_close_matches(node.header, list(HEADERS), n=1, cutoff=0.5)
                    self.err("N005", f"{node.header}: No such file or directory", node, found=f"<{node.header}>",
                             context={"header": node.header, "suggestion": sugg[0] if sugg else None,
                                      "available": sorted(HEADERS)})
            elif isinstance(node, A.FuncDecl):
                if node.name in self.funcs or node.name in BUILTINS:
                    prev = self.funcs.get(node.name)
                    self.err("N002", f"redefinition of function '{node.name}'", node, found=f"'{node.name}'",
                             context={"name": node.name, "previous_line": prev.line if prev else "built-in"})
                else:
                    self.funcs[node.name] = node
        for node in prog.body:
            if not isinstance(node, A.Include):
                self.stmt(node)
        self.errors.sort(key=lambda e: (e.line, e.col))
        return self.errors

    # ---------- statements ----------
    def stmt(self, n: A.Node) -> None:
        getattr(self, "s_" + type(n).__name__)(n)

    def s_FuncDecl(self, n: A.FuncDecl) -> None:
        if self.current_func is not None:
            return
        self.current_func = n
        self.scopes.append({})
        for p in n.params:
            if p.type == "void":
                self.errors.append(CompileError("T006", f"parameter '{p.name}' declared void", p.line, p.col,
                                                context={"name": p.name}))
            self.declare(p.name, p.type + ("[]" if p.is_array else ""), A.Var(p.line, p.col, p.name))
        for s in n.body.body:
            self.stmt(s)
        self.scopes.pop()
        if n.ret != "void" and not self.always_returns(n.body):
            self.errors.append(CompileError(
                "T005", f"control reaches end of non-void function '{n.name}'", n.end_line or n.line, 1,
                context={"function": n.name, "return_type": n.ret, "function_line": n.line,
                         "fix_window": [n.line, (n.end_line or n.line) + 1]}))
        self.current_func = None

    def always_returns(self, n: Optional[A.Node]) -> bool:
        if n is None:
            return False
        if isinstance(n, A.Return):
            return True
        if isinstance(n, A.Block):
            return any(self.always_returns(s) for s in n.body)
        if isinstance(n, A.If):
            return self.always_returns(n.then) and self.always_returns(n.otherwise)
        return False

    def s_VarDecl(self, n: A.VarDecl) -> None:
        if n.type == "void":
            self.errors.append(CompileError("T006", f"variable '{n.name}' declared void", n.line, n.col,
                                            context={"name": n.name}))
            self.declare(n.name, ERR, n, n.name_col)
            return
        if n.is_array:
            self.array_decl(n)
            return
        if n.init is not None:
            vt = self.expr(n.init)
            if is_array(vt):
                self.err("T007", f"cannot initialize '{n.type}' variable '{n.name}' with an array", n,
                         context={"variable": n.name, "declared_type": n.type, "value_type": vt,
                                  "hint": "pick one element, e.g. a[0]"})
            elif not assignable(n.type, vt):
                self.err("T001", f"incompatible types when initializing type '{n.type}' using type '{vt}'", n,
                         expected=n.type, found=vt,
                         context={"variable": n.name, "declared_type": n.type, "value_type": vt,
                                  "narrowing": n.type == "int" and vt == "float"})
        self.declare(n.name, n.type, n, n.name_col)

    def array_decl(self, n: A.VarDecl) -> None:
        size = n.size
        if isinstance(n.init, A.ArrayInit):
            items = n.init.elements
            if size is not None and len(items) > size:
                self.err("T011", f"excess elements in array initializer of '{n.name}'", n.init,
                         expected=str(size), found=str(len(items)),
                         context={"name": n.name, "size": size, "given": len(items)})
            for i, e in enumerate(items):
                t = self.expr(e)
                if not assignable(n.type, t):
                    self.err("T001", f"incompatible types when initializing element {i} of '{n.name}' "
                                     f"('{n.type}' from '{t}')", e, expected=n.type, found=t,
                             context={"variable": n.name, "declared_type": n.type, "value_type": t,
                                      "element": i, "narrowing": n.type == "int" and t == "float"})
            if size is None:
                size = len(items)
        elif n.init is not None:
            t = self.expr(n.init)
            self.err("T007", f"array '{n.name}' must be initialized with a {{ ... }} list", n,
                     found=t, context={"name": n.name, "value_type": t,
                                       "hint": f"write {n.type} {n.name}[] = {{ ... }};"})
        self.declare(n.name, n.type + "[]", n, n.name_col, size)

    def check_index(self, name: str, index: A.Node, node: A.Node, info) -> None:
        it = self.expr(index)
        if it not in ("int", "char", ERR):
            self.err("T008", f"array subscript is not an integer (have '{it}')", index,
                     expected="int", found=it, context={"name": name, "index_type": it})
            return
        k = _literal_int(index)
        size = info[2] if info else None
        if k is not None and size is not None and not (0 <= k < size):
            self.err("T010", f"array index {k} is past the end of '{name}' (valid: 0 to {size - 1})", index,
                     found=str(k), context={"name": name, "index": k, "size": size, "declared_line": info[1]})

    def s_Assign(self, n: A.Assign) -> None:
        info = self.lookup(n.name)
        vt = self.expr(n.value)
        if info is None:
            if n.name in self.funcs:
                self.err("N004", f"cannot assign to function '{n.name}'", n, context={"name": n.name})
            else:
                self.undeclared(n.name, n)
            if n.index is not None:
                self.expr(n.index)
            return
        target = info[0]
        if n.index is not None:
            if target == "string":
                self.err("T007", f"cannot change one character of string '{n.name}'", n,
                         context={"name": n.name, "hint": "MiniC strings are read-only; build a new string instead"})
                return
            if not is_array(target):
                if target != ERR:
                    self.err("T009", f"subscripted value '{n.name}' is not an array", n,
                             context={"name": n.name, "actual_type": target, "declared_line": info[1]})
                return
            self.check_index(n.name, n.index, n, info)
            target = elem(target)
        elif is_array(target):
            self.err("T007", f"assignment to expression with array type ('{n.name}')", n,
                     context={"name": n.name, "hint": "assign one element at a time, e.g. in a loop"})
            return
        if n.op in ("+=", "-="):
            if target == "string" and n.op == "+=" and vt in ("string", "char"):
                return
            if not ({target, vt} <= NUMLIKE | {ERR}):
                self.err("T002", f"invalid operands to '{n.op}' ('{target}' and '{vt}')", n,
                         context={"op": n.op, "left_type": target, "right_type": vt, "variable": n.name})
            return
        if not assignable(target, vt):
            self.err("T001", f"incompatible types when assigning to type '{target}' from type '{vt}'", n,
                     expected=target, found=vt,
                     context={"variable": n.name, "declared_type": target, "value_type": vt,
                              "declared_line": info[1], "narrowing": target == "int" and vt == "float"})

    def s_Print(self, n: A.Print) -> None:
        t = self.expr(n.value)
        if t == "void":
            self.err("F003", "void value not ignored as it ought to be", n.value, context={"where": "print"})
        elif is_array(t):
            self.err("T007", "cannot print a whole array", n.value,
                     context={"value_type": t, "hint": "print one element like a[0], or loop over the array"})

    def s_ExprStmt(self, n: A.ExprStmt) -> None:
        self.expr(n.expr)

    def s_Block(self, n: A.Block) -> None:
        self.scopes.append({})
        for s in n.body:
            self.stmt(s)
        self.scopes.pop()

    def check_cond(self, cond: A.Node, where: str) -> None:
        t = self.expr(cond)
        if t not in ("bool", ERR):
            ctx = {"where": where, "actual_type": t}
            if isinstance(cond, A.Var):
                ctx["variable"] = cond.name
            self.err("T003", f"used '{t}' where a 'bool' condition is required", cond, expected="bool",
                     found=t, context=ctx)

    def s_If(self, n: A.If) -> None:
        self.check_cond(n.cond, "if")
        self.stmt(n.then)
        if n.otherwise is not None:
            self.stmt(n.otherwise)

    def s_While(self, n: A.While) -> None:
        self.check_cond(n.cond, "while")
        self.loop_depth += 1
        self.stmt(n.body)
        self.loop_depth -= 1

    def s_For(self, n: A.For) -> None:
        self.scopes.append({})
        if n.init is not None:
            self.stmt(n.init)
        if n.cond is not None:
            self.check_cond(n.cond, "for")
        if n.step is not None:
            self.stmt(n.step)
        self.loop_depth += 1
        self.stmt(n.body)
        self.loop_depth -= 1
        self.scopes.pop()

    def s_Return(self, n: A.Return) -> None:
        f = self.current_func
        if f is None:
            self.err("F004", "'return' outside of a function", n)
            if n.value is not None:
                self.expr(n.value)
            return
        if n.value is None:
            if f.ret != "void":
                self.err("T004", f"'return' with no value in function '{f.name}' returning '{f.ret}'", n,
                         expected=f.ret, found="nothing",
                         context={"function": f.name, "return_type": f.ret, "value_type": "nothing"})
            return
        vt = self.expr(n.value)
        if f.ret == "void":
            self.err("T004", f"'return' with a value in void function '{f.name}'", n, expected="void",
                     found=vt, context={"function": f.name, "return_type": "void", "value_type": vt})
        elif not assignable(f.ret, vt):
            self.err("T004", f"incompatible types when returning type '{vt}' but '{f.ret}' was expected", n,
                     expected=f.ret, found=vt,
                     context={"function": f.name, "return_type": f.ret, "value_type": vt})

    def s_Break(self, n: A.Break) -> None:
        if self.loop_depth == 0:
            self.err("F005", "break statement not within loop", n, context={"keyword": "break"})

    def s_Continue(self, n: A.Continue) -> None:
        if self.loop_depth == 0:
            self.err("F005", "continue statement not within loop", n, context={"keyword": "continue"})

    # ---------- expressions ----------
    def undeclared(self, name: str, node: A.Node) -> None:
        if name in self._reported_undeclared:
            return
        self._reported_undeclared.add(name)
        sugg = difflib.get_close_matches(name, self.visible_names(), n=1, cutoff=0.6)
        self.err("N001", f"'{name}' undeclared (first use in this scope)", node, found=f"'{name}'",
                 end_col=node.col + len(name),
                 context={"name": name, "suggestion": sugg[0] if sugg else None,
                          "in_scope": self.visible_names()[:12]})

    def expr(self, n: A.Node) -> str:
        t = self._expr(n)
        n._type = t
        return t

    def _expr(self, n: A.Node) -> str:
        if isinstance(n, A.Literal):
            return n.type
        if isinstance(n, A.Var):
            info = self.lookup(n.name)
            if info is None:
                if n.name in self.funcs or n.name in BUILTINS or n.name in LIBRARY:
                    self.err("N004", f"function '{n.name}' used without calling it", n,
                             context={"name": n.name, "hint": f"write {n.name}(...)"})
                else:
                    self.undeclared(n.name, n)
                return ERR
            return info[0]
        if isinstance(n, A.Index):
            info = self.lookup(n.name)
            if info is None:
                self.undeclared(n.name, n)
                self.expr(n.index)
                return ERR
            t = info[0]
            if t == "string":
                self.check_index(n.name, n.index, n, None)
                return "char"
            if not is_array(t):
                if t != ERR:
                    self.err("T009", f"subscripted value '{n.name}' is not an array", n,
                             context={"name": n.name, "actual_type": t, "declared_line": info[1]})
                self.expr(n.index)
                return ERR
            self.check_index(n.name, n.index, n, info)
            return elem(t)
        if isinstance(n, A.ArrayInit):
            self.err("T007", "a { ... } list can only be used to initialize an array", n)
            return ERR
        if isinstance(n, A.Unary):
            t = self.expr(n.operand)
            if t == ERR:
                return ERR
            if n.op == "!" and t != "bool":
                self.err("T002", f"invalid operand to '!' (have '{t}')", n,
                         context={"op": "!", "operand_type": t})
                return ERR
            if n.op == "-" and t not in NUMLIKE:
                self.err("T002", f"invalid operand to unary '-' (have '{t}')", n,
                         context={"op": "-", "operand_type": t})
                return ERR
            return "int" if t == "char" else t
        if isinstance(n, A.Binary):
            return self.binary(n)
        if isinstance(n, A.Call):
            return self.call(n)
        return ERR

    def binary(self, n: A.Binary) -> str:
        lt, rt = self.expr(n.left), self.expr(n.right)
        if ERR in (lt, rt):
            return ERR
        op = n.op

        def bad(hint: Optional[str] = None) -> str:
            ctx = {"op": op, "left_type": lt, "right_type": rt}
            if hint:
                ctx["hint"] = hint
            self.err("T002", f"invalid operands to binary {op} (have '{lt}' and '{rt}')", n, context=ctx)
            return ERR

        if "void" in (lt, rt):
            self.err("F003", "void value not ignored as it ought to be", n, context={"where": f"operator {op}"})
            return ERR
        if is_array(lt) or is_array(rt):
            return bad("arrays can't be used in calculations or comparisons; use one element like a[i]")
        if op == "+":
            if lt == rt == "string" or (lt == "string" and rt == "char") or (lt == "char" and rt == "string"):
                return "string"
            if lt in NUMLIKE and rt in NUMLIKE:
                return "float" if "float" in (lt, rt) else "int"
            if "string" in (lt, rt):
                return bad("no automatic conversion between string and numbers; use str(x)")
            return bad()
        if op in ("-", "*", "/"):
            if lt in NUMLIKE and rt in NUMLIKE:
                return "float" if "float" in (lt, rt) else "int"
            return bad()
        if op == "%":
            if lt in ("int", "char") and rt in ("int", "char"):
                return "int"
            return bad("'%' works only on int values")
        if op in ("<", "<=", ">", ">="):
            if lt in NUMLIKE and rt in NUMLIKE:
                return "bool"
            return bad("use strcmp() from <string.h> to compare strings" if "string" in (lt, rt) else None)
        if op in ("==", "!="):
            if lt == rt or (lt in NUMLIKE and rt in NUMLIKE):
                return "bool"
            return bad("both sides of a comparison must have the same type")
        if op in ("&&", "||"):
            if lt == rt == "bool":
                return "bool"
            return bad(f"'{op}' needs bool values on both sides")
        return bad()

    def call(self, n: A.Call) -> str:
        if n.name in self.funcs:
            f = self.funcs[n.name]
            ret, ptypes = f.ret, [p.type + ("[]" if p.is_array else "") for p in f.params]
            where = f.line
        elif n.name in BUILTINS:
            ret, ptypes = BUILTINS[n.name]
            where = "built-in"
        elif n.name in LIBRARY:
            header = FUNC_HEADER[n.name]
            if header not in self.includes and n.name not in self._reported_missing_header:
                self._reported_missing_header.add(n.name)
                self.err("N006", f"implicit declaration of function '{n.name}'; did you forget "
                                 f"'#include <{header}>'?", n, found=f"'{n.name}'", end_col=n.col + len(n.name),
                         context={"name": n.name, "header": header, "fix_window": [0, n.line]})
            ret, ptypes = LIBRARY[n.name]
            where = f"<{header}>"
            if ptypes == "...":
                return self.printf_call(n)
        else:
            if self.lookup(n.name) is not None:
                self.err("N004", f"called object '{n.name}' is not a function", n, context={"name": n.name})
            else:
                known = list(self.funcs) + list(BUILTINS) + list(LIBRARY)
                sugg = difflib.get_close_matches(n.name, known, n=1, cutoff=0.6)
                self.err("N003", f"implicit declaration of function '{n.name}'", n, found=f"'{n.name}'",
                         end_col=n.col + len(n.name),
                         context={"name": n.name, "suggestion": sugg[0] if sugg else None,
                                  "suggestion_header": FUNC_HEADER.get(sugg[0]) if sugg else None,
                                  "known_functions": sorted(self.funcs)[:12],
                                  **({"fix_window": [0, n.line]} if sugg and sugg[0] in FUNC_HEADER else {})})
            for a in n.args:
                self.expr(a)
            return ERR
        arg_types = [self.expr(a) for a in n.args]
        if len(arg_types) != len(ptypes):
            word = "few" if len(arg_types) < len(ptypes) else "many"
            self.err("F001", f"too {word} arguments to function '{n.name}'", n,
                     expected=str(len(ptypes)), found=str(len(arg_types)),
                     context={"function": n.name, "expected_count": len(ptypes), "given_count": len(arg_types),
                              "param_types": ptypes, "declared_line": where})
            return ret
        for i, (at, pt) in enumerate(zip(arg_types, ptypes)):
            ok = True
            if pt == "any":
                if at == "void":
                    self.err("F003", "void value not ignored as it ought to be", n.args[i])
                elif is_array(at):
                    ok = False
            elif pt == "string|array":
                ok = at in ("string", ERR) or is_array(at)
            else:
                ok = assignable(pt, at)
            if not ok:
                self.err("F002", f"incompatible type for argument {i + 1} of '{n.name}'", n.args[i],
                         expected=pt, found=at,
                         context={"function": n.name, "arg_index": i + 1, "param_type": pt, "arg_type": at,
                                  "declared_line": where})
        return ret

    def printf_call(self, n: A.Call) -> str:
        if not n.args:
            self.err("F001", "too few arguments to function 'printf'", n, expected="at least 1", found="0",
                     context={"function": "printf", "expected_count": 1, "given_count": 0, "param_types": ["string"]})
            return "void"
        types = [self.expr(a) for a in n.args]
        if types[0] not in ("string", ERR):
            self.err("F002", "incompatible type for argument 1 of 'printf'", n.args[0], expected="string",
                     found=types[0], context={"function": "printf", "arg_index": 1, "param_type": "string",
                                              "arg_type": types[0], "hint": 'printf("%d\\n", x);'})
            return "void"
        fmt_node = n.args[0]
        if not isinstance(fmt_node, A.Literal):
            return "void"
        specs = format_specs(fmt_node.value)
        given = types[1:]
        for k, (conv, _, _) in enumerate(specs):
            if conv not in SPEC_TYPES:
                self.err("F006", f"unknown conversion type character '{conv}' in format", fmt_node,
                         found=f"%{conv}", context={"spec": conv, "spec_index": k, "supported": "%d %i %f %s %c %%"})
                return "void"
        if len(specs) != len(given):
            word = "few" if len(given) < len(specs) else "many"
            self.err("F006", f"too {word} arguments for format (format has {len(specs)}, got {len(given)})", n,
                     expected=str(len(specs)), found=str(len(given)),
                     context={"specs": [s[0] for s in specs], "given": len(given), "format": fmt_node.value})
            return "void"
        for k, ((conv, _, _), at) in enumerate(zip(specs, given)):
            if at != ERR and at not in SPEC_TYPES[conv]:
                self.err("F006", f"format '%{conv}' expects a matching type, but argument {k + 2} has type '{at}'",
                         n.args[k + 1], expected=f"%{conv}", found=at,
                         context={"spec": conv, "spec_index": k, "arg_type": at, "format": fmt_node.value,
                                  "fmt_line": fmt_node.line, "fmt_col": fmt_node.col})
        return "void"


def analyze(prog: A.Program) -> list[CompileError]:
    return Analyzer().run(prog)
