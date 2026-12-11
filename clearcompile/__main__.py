"""Command-line interface.

  python -m clearcompile program.mc            compile, explain errors, run if it compiles
  python -m clearcompile program.mc --no-llm   built-in explanations only
  python -m clearcompile program.mc --tokens   also print the token list
"""
from __future__ import annotations

import argparse
import sys

from . import compile_source
from .explain import explain_program, llm
from .interpreter import run_program

RED, GREEN, CYAN, DIM, BOLD, END = "\033[31m", "\033[32m", "\033[36m", "\033[2m", "\033[1m", "\033[0m"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="clearcompile", description="MiniC compiler with explained errors")
    ap.add_argument("file")
    ap.add_argument("--no-llm", action="store_true", help="use built-in explanations only")
    ap.add_argument("--tokens", action="store_true", help="print tokens")
    ap.add_argument("--no-color", action="store_true")
    args = ap.parse_args(argv)
    if args.no_color or not sys.stdout.isatty():
        global RED, GREEN, CYAN, DIM, BOLD, END
        RED = GREEN = CYAN = DIM = BOLD = END = ""

    with open(args.file, encoding="utf-8") as f:
        source = f.read()

    if args.tokens:
        for t in compile_source(source).tokens:
            print(f"{t.line:>3}:{t.col:<3} {t.kind:<8} {t.value}")
        print()

    use_llm = not args.no_llm and llm.is_configured()
    result = explain_program(source, use_llm=use_llm)
    comp = result["compile"]
    if comp.ok:
        print(f"{GREEN}{BOLD}Compiled with 0 errors.{END}\n")
        out = run_program(comp.ast)
        for line in out["output"]:
            print(line)
        if not out["ok"]:
            print(f"{RED}runtime error on line {out['line']}: {out['error']}{END}")
            return 2
        return 0

    lines = source.split("\n")
    for item in result["items"]:
        e = item["error"]
        print(f"{RED}{BOLD}{args.file}:{e['standard']}{END}  {DIM}[{e['code']} {e['title']}]{END}")
        src_line = lines[e["line"] - 1] if e["line"] <= len(lines) else ""
        print(f"  {e['line']:>3} | {src_line}")
        print(f"      | {' ' * (e['col'] - 1)}{RED}^{END}")
        if item.get("explanation"):
            who = "Claude" if item["explained_by"] == "llm" else "ClearCompile"
            print(f"  {CYAN}{who}:{END} {item['explanation']}")
        if item.get("fix"):
            for d in item["fix"]["diff"]:
                if d["before"] is not None:
                    print(f"  {RED}- {d['line']:>3} | {d['before']}{END}")
                n = d["line"] + 1 if d["op"] == "insert_after" else d["line"]
                print(f"  {GREEN}+ {n:>3} | {d['after']}{END}")
            print(f"  {GREEN}verified: {item['fix']['verification']['reason']}{END}")
        print()
    print(f"{len(comp.errors)} error(s).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
