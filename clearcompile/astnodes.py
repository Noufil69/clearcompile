"""AST node definitions for MiniC."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, Optional


@dataclass
class Node:
    line: int
    col: int

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"node": type(self).__name__, "line": self.line}
        for f in fields(self):
            if f.name in ("line", "col"):
                continue
            v = getattr(self, f.name)
            out[f.name] = _conv(v)
        return out


def _conv(v: Any) -> Any:
    if isinstance(v, Node):
        return v.to_dict()
    if isinstance(v, list):
        return [_conv(x) for x in v]
    if isinstance(v, Param):
        return {"type": v.type + ("[]" if v.is_array else ""), "name": v.name}
    return v


# ---------- expressions ----------
@dataclass
class Literal(Node):
    value: Any
    type: str               # int, float, string, bool


@dataclass
class Var(Node):
    name: str


@dataclass
class Unary(Node):
    op: str
    operand: Node


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Call(Node):
    name: str
    args: list[Node]


@dataclass
class Index(Node):
    name: str               # array (or string) variable
    index: Node


@dataclass
class ArrayInit(Node):
    elements: list[Node]


@dataclass
class Include(Node):
    header: str


# ---------- statements ----------
@dataclass
class VarDecl(Node):
    type: str
    name: str
    init: Optional[Node]
    name_col: int = 0
    is_array: bool = False
    size: Optional[int] = None


@dataclass
class Assign(Node):
    name: str
    op: str                 # =, +=, -=
    value: Node
    index: Optional[Node] = None   # set for a[i] = ...


@dataclass
class Print(Node):
    value: Node


@dataclass
class ExprStmt(Node):
    expr: Node


@dataclass
class Block(Node):
    body: list[Node]


@dataclass
class If(Node):
    cond: Node
    then: Node
    otherwise: Optional[Node]


@dataclass
class While(Node):
    cond: Node
    body: Node


@dataclass
class For(Node):
    init: Optional[Node]
    cond: Optional[Node]
    step: Optional[Node]
    body: Node


@dataclass
class Return(Node):
    value: Optional[Node]


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class Param:
    type: str
    name: str
    line: int
    col: int
    is_array: bool = False


@dataclass
class FuncDecl(Node):
    ret: str
    name: str
    params: list[Param]
    body: Block
    end_line: int = 0


@dataclass
class Program(Node):
    body: list[Node] = field(default_factory=list)
