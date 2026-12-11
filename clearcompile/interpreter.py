"""Tree-walking interpreter so programs that compile can actually run.

Bounded by a step limit, an output limit and a recursion limit so it is
safe to expose on a public web server. Values:
  int -> int, float -> float, bool -> bool, string -> str,
  char -> str of length 1, arrays -> Arr (a list that knows its element type)
"""
from __future__ import annotations

import math
from typing import Any

from . import astnodes as A
from .library import FORMAT_RE

DEFAULTS = {"int": 0, "float": 0.0, "string": "", "bool": False, "char": "\0"}


class RuntimeErr(Exception):
    def __init__(self, msg: str, line: int):
        super().__init__(msg)
        self.line = line


class _Return(Exception):
    def __init__(self, value: Any):
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class Arr(list):
    def __init__(self, elem: str, items):
        super().__init__(items)
        self.elem = elem


class Cell:
    __slots__ = ("type", "value")

    def __init__(self, type_: str, value: Any):
        self.type = type_
        self.value = value


def _fmt(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        s = f"{v:.6f}".rstrip("0")
        return s + "0" if s.endswith(".") else s
    return str(v)


def coerce(value: Any, target: str) -> Any:
    """Apply MiniC's implicit conversions: char->int, int/char->float."""
    if target == "int" and isinstance(value, str):
        return ord(value)
    if target == "float":
        if isinstance(value, str):
            return float(ord(value))
        if isinstance(value, int) and not isinstance(value, bool):
            return float(value)
    return value


def _num(v: Any) -> Any:
    return ord(v) if isinstance(v, str) and len(v) == 1 else v


class Interpreter:
    def __init__(self, prog: A.Program, max_steps: int = 300_000, max_output: int = 20_000):
        self.prog = prog
        self.funcs = {n.name: n for n in prog.body if isinstance(n, A.FuncDecl)}
        self.env: list[dict[str, Cell]] = [{}]
        self.buf: list[str] = []
        self.out_len = 0
        self.steps = 0
        self.max_steps = max_steps
        self.max_output = max_output
        self.depth = 0
        self.seed = 1

    def tick(self, line: int) -> None:
        self.steps += 1
        if self.steps > self.max_steps:
            raise RuntimeErr("step limit reached (possible infinite loop)", line)

    def write(self, text: str, line: int) -> None:
        self.out_len += len(text)
        if self.out_len > self.max_output:
            raise RuntimeErr("output limit reached", line)
        self.buf.append(text)

    def lines(self) -> list[str]:
        out = "".join(self.buf).split("\n")
        if out and out[-1] == "":
            out.pop()
        return out

    def run(self) -> dict:
        try:
            for n in self.prog.body:
                if not isinstance(n, (A.FuncDecl, A.Include)):
                    self.exec(n)
            return {"ok": True, "output": self.lines(), "steps": self.steps}
        except RuntimeErr as e:
            return {"ok": False, "output": self.lines(), "error": str(e), "line": e.line, "steps": self.steps}

    # ---------- environment ----------
    def cell(self, name: str, line: int) -> Cell:
        for s in reversed(self.env):
            if name in s:
                return s[name]
        raise RuntimeErr(f"unknown variable '{name}'", line)

    def get(self, name: str, line: int) -> Any:
        v = self.cell(name, line).value
        if v is None:
            raise RuntimeErr(f"variable '{name}' used before it was given a value", line)
        return v

    def bounds(self, seq, i: Any, name: str, line: int) -> int:
        i = _num(i)
        if not (0 <= i < len(seq)):
            raise RuntimeErr(f"index {i} is out of bounds for '{name}' (size {len(seq)}, valid 0 to {len(seq) - 1})",
                             line)
        return i

    # ---------- statements ----------
    def exec(self, n: A.Node) -> None:
        self.tick(n.line)
        if isinstance(n, A.VarDecl):
            if n.is_array:
                items = [coerce(self.eval(e), n.type) for e in n.init.elements] if isinstance(n.init, A.ArrayInit) else []
                size = n.size if n.size is not None else len(items)
                items += [DEFAULTS[n.type]] * (size - len(items))
                self.env[-1][n.name] = Cell(n.type + "[]", Arr(n.type, items))
            else:
                v = coerce(self.eval(n.init), n.type) if n.init is not None else None
                self.env[-1][n.name] = Cell(n.type, v)
        elif isinstance(n, A.Assign):
            v = self.eval(n.value)
            c = self.cell(n.name, n.line)
            if n.index is not None:
                arr = c.value
                i = self.bounds(arr, self.eval(n.index), n.name, n.line)
                if n.op != "=":
                    v = self.combine(arr[i], v, n.op, arr.elem)
                arr[i] = coerce(v, arr.elem)
            else:
                if n.op != "=":
                    cur = self.get(n.name, n.line)
                    v = self.combine(cur, v, n.op, c.type)
                c.value = coerce(v, c.type)
        elif isinstance(n, A.Print):
            self.write(_fmt(self.eval(n.value)) + "\n", n.line)
        elif isinstance(n, A.ExprStmt):
            self.eval(n.expr)
        elif isinstance(n, A.Block):
            self.env.append({})
            try:
                for s in n.body:
                    self.exec(s)
            finally:
                self.env.pop()
        elif isinstance(n, A.If):
            if self.eval(n.cond):
                self.exec(n.then)
            elif n.otherwise is not None:
                self.exec(n.otherwise)
        elif isinstance(n, A.While):
            while self.eval(n.cond):
                try:
                    self.exec(n.body)
                except _Break:
                    break
                except _Continue:
                    continue
        elif isinstance(n, A.For):
            self.env.append({})
            try:
                if n.init is not None:
                    self.exec(n.init)
                while n.cond is None or self.eval(n.cond):
                    self.tick(n.line)
                    try:
                        self.exec(n.body)
                    except _Break:
                        break
                    except _Continue:
                        pass
                    if n.step is not None:
                        self.exec(n.step)
            finally:
                self.env.pop()
        elif isinstance(n, A.Return):
            raise _Return(self.eval(n.value) if n.value is not None else None)
        elif isinstance(n, A.Break):
            raise _Break()
        elif isinstance(n, A.Continue):
            raise _Continue()

    def combine(self, cur: Any, v: Any, op: str, target: str) -> Any:
        if target == "string":
            return cur + v
        cur, v = _num(cur), _num(v)
        r = cur + v if op == "+=" else cur - v
        return chr(r % 256) if target == "char" else r

    # ---------- expressions ----------
    def eval(self, n: A.Node) -> Any:
        self.tick(n.line)
        if isinstance(n, A.Literal):
            return n.value
        if isinstance(n, A.Var):
            return self.get(n.name, n.line)
        if isinstance(n, A.Index):
            seq = self.get(n.name, n.line)
            i = self.bounds(seq, self.eval(n.index), n.name, n.line)
            return seq[i]
        if isinstance(n, A.Unary):
            v = self.eval(n.operand)
            return (not v) if n.op == "!" else -_num(v)
        if isinstance(n, A.Binary):
            return self.binary(n)
        if isinstance(n, A.Call):
            return self.call(n)
        raise RuntimeErr("cannot evaluate expression", n.line)

    def binary(self, n: A.Binary) -> Any:
        op = n.op
        if op == "&&":
            return bool(self.eval(n.left)) and bool(self.eval(n.right))
        if op == "||":
            return bool(self.eval(n.left)) or bool(self.eval(n.right))
        a, b = self.eval(n.left), self.eval(n.right)
        result_type = getattr(n, "_type", None)
        if op == "+" and result_type == "string":
            return a + b
        if isinstance(a, str) != isinstance(b, str) or result_type in ("int", "float"):
            a, b = _num(a), _num(b)        # char takes part in arithmetic as its character code
        if op in ("/", "%") and b == 0:
            raise RuntimeErr("division by zero", n.line)
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if isinstance(a, int) and isinstance(b, int):
                q = abs(a) // abs(b)          # C-style truncation toward zero
                return q if (a >= 0) == (b >= 0) else -q
            return a / b
        if op == "%":
            r = abs(a) % abs(b)
            return r if a >= 0 else -r
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}[op]

    def call(self, n: A.Call) -> Any:
        if n.name in self.funcs:
            return self.call_user(n)
        args = [self.eval(a) for a in n.args]
        lib = getattr(self, "lib_" + n.name, None)
        if lib is None:
            raise RuntimeErr(f"unknown function '{n.name}'", n.line)
        return lib(n, args)

    def call_user(self, n: A.Call) -> Any:
        f = self.funcs[n.name]
        args = [self.eval(a) for a in n.args]
        self.depth += 1
        if self.depth > 200:
            raise RuntimeErr("recursion too deep", n.line)
        frame = {}
        for p, v in zip(f.params, args):
            if p.is_array:
                frame[p.name] = Cell(p.type + "[]", v)       # arrays are passed by reference, like C
            else:
                frame[p.name] = Cell(p.type, coerce(v, p.type))
        saved = self.env
        self.env = [self.env[0], frame]
        try:
            for s in f.body.body:
                self.exec(s)
            result = None
        except _Return as r:
            result = r.value
        finally:
            self.env = saved
            self.depth -= 1
        return coerce(result, f.ret) if result is not None else None

    # ---------- MiniC built-ins ----------
    def lib_len(self, n, a):
        return len(a[0])

    def lib_str(self, n, a):
        return _fmt(a[0])

    # ---------- <stdio.h> ----------
    def lib_printf(self, n, a):
        fmt, rest = a[0], list(a[1:])
        out, pos, k = [], 0, 0
        for m in FORMAT_RE.finditer(fmt):
            out.append(fmt[pos:m.start()])
            pos = m.end()
            conv = m.group(4)
            if conv == "%":
                out.append("%")
                continue
            if k >= len(rest):
                raise RuntimeErr("printf: not enough arguments for format", n.line)
            v = rest[k]
            k += 1
            spec = m.group(0)
            if conv in "di":
                v = int(_num(v))
            elif conv == "f":
                v = float(_num(v))
            elif conv == "c":
                v = chr(v) if isinstance(v, int) else v
            elif conv == "s":
                v = _fmt(v)
            out.append(spec % v)
        out.append(fmt[pos:])
        self.write("".join(out), n.line)

    def lib_puts(self, n, a):
        self.write(a[0] + "\n", n.line)

    def lib_putchar(self, n, a):
        self.write(a[0], n.line)

    # ---------- <math.h> ----------
    def lib_sqrt(self, n, a):
        x = float(_num(a[0]))
        if x < 0:
            raise RuntimeErr(f"sqrt of a negative number ({_fmt(x)})", n.line)
        return math.sqrt(x)

    def lib_pow(self, n, a):
        try:
            return float(math.pow(_num(a[0]), _num(a[1])))
        except (OverflowError, ValueError):
            raise RuntimeErr("pow: result is too large or undefined", n.line)

    def lib_fabs(self, n, a):
        return float(abs(_num(a[0])))

    def lib_floor(self, n, a):
        return float(math.floor(_num(a[0])))

    def lib_ceil(self, n, a):
        return float(math.ceil(_num(a[0])))

    def lib_round(self, n, a):
        x = float(_num(a[0]))
        return float(math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5))

    def lib_sin(self, n, a):
        return math.sin(_num(a[0]))

    def lib_cos(self, n, a):
        return math.cos(_num(a[0]))

    def lib_log(self, n, a):
        x = float(_num(a[0]))
        if x <= 0:
            raise RuntimeErr(f"log of a number that is not positive ({_fmt(x)})", n.line)
        return math.log(x)

    # ---------- <stdlib.h> ----------
    def lib_abs(self, n, a):
        return abs(_num(a[0]))

    def lib_rand(self, n, a):
        # the classic C example implementation: deterministic, so runs are reproducible
        self.seed = (self.seed * 1103515245 + 12345) % (2 ** 31)
        return (self.seed // 65536) % 32768

    def lib_srand(self, n, a):
        self.seed = _num(a[0])

    def lib_atoi(self, n, a):
        s = a[0].strip()
        i = 1 if s[:1] in "+-" and s[:1] else 0
        while i < len(s) and s[i].isdigit():
            i += 1
        try:
            return int(s[:i])
        except ValueError:
            return 0

    def lib_atof(self, n, a):
        try:
            return float(a[0].strip())
        except ValueError:
            return 0.0

    # ---------- <string.h> ----------
    def lib_strlen(self, n, a):
        return len(a[0])

    def lib_strcmp(self, n, a):
        return (a[0] > a[1]) - (a[0] < a[1])

    # ---------- <ctype.h> ----------
    def lib_isdigit(self, n, a):
        return a[0].isdigit()

    def lib_isalpha(self, n, a):
        return a[0].isalpha()

    def lib_isupper(self, n, a):
        return a[0].isupper()

    def lib_islower(self, n, a):
        return a[0].islower()

    def lib_isspace(self, n, a):
        return a[0].isspace()

    def lib_toupper(self, n, a):
        return a[0].upper()

    def lib_tolower(self, n, a):
        return a[0].lower()


def run_program(prog: A.Program) -> dict:
    return Interpreter(prog).run()
