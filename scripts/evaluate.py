"""Evaluate ClearCompile against the proposal's success targets.

  python scripts/evaluate.py            # built-in explainer only (free, offline)
  python scripts/evaluate.py --llm      # also query Claude (needs ANTHROPIC_API_KEY)

Writes docs/evaluation.md and prints a summary.
Target 4 (clarity survey) is human-rated: see docs/survey.md.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clearcompile import compile_source                      # noqa: E402
from clearcompile.explain import templates                   # noqa: E402
from clearcompile.explain import llm                         # noqa: E402
from clearcompile.explain.fixes import verify_fix            # noqa: E402
from clearcompile.interpreter import run_program             # noqa: E402

TARGETS = {"valid": 0.95, "faulty": 0.90, "fixes": 0.80}


def pct(a: int, b: int) -> str:
    return f"{(100 * a / b):.1f}%" if b else "n/a"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="also evaluate Claude's suggestions")
    args = ap.parse_args()

    valid_files = sorted((ROOT / "corpus" / "valid").glob("*.mc"))
    faulty_dir = ROOT / "corpus" / "faulty"
    manifest = json.loads((faulty_dir / "manifest.json").read_text(encoding="utf-8"))

    # Target 1: valid programs parse (and we also run them)
    valid_ok, ran_ok, valid_fail = 0, 0, []
    for f in valid_files:
        r = compile_source(f.read_text(encoding="utf-8"))
        if r.ok:
            valid_ok += 1
            ran_ok += run_program(r.ast)["ok"]
        else:
            valid_fail.append((f.name, r.errors[0].standard()))

    # Target 2: faulty programs get the right class + line
    class_line, exact_code, faulty_fail = 0, 0, []
    results = {}
    for name, exp in manifest.items():
        src = (faulty_dir / name).read_text(encoding="utf-8")
        r = compile_source(src)
        results[name] = (src, r)
        if not r.errors:
            faulty_fail.append((name, "no error reported"))
            continue
        e = r.errors[0]
        if e.error_class == exp["class"] and e.line == exp["line"]:
            class_line += 1
            exact_code += e.code == exp["code"]
        else:
            faulty_fail.append((name, f"expected {exp['code']}@{exp['line']}, got {e.code}@{e.line}"))

    # Target 3: suggested fixes that recompile
    def fix_stats(source_kind: str):
        suggested = passed = 0
        rejections = []
        for name, (src, r) in results.items():
            if not r.errors:
                continue
            err = r.errors[0]
            if source_kind == "builtin":
                _, edits = templates.explain(err, src)
            else:
                try:
                    reply, _ = llm.ask(err, src)
                    edits = reply["edits"]
                except llm.LLMUnavailable as ex:
                    rejections.append((name, f"API: {ex}"))
                    continue
                time.sleep(0.3)
            if not edits:
                continue
            suggested += 1
            v = verify_fix(src, r, err, edits)
            if v.ok:
                passed += 1
            else:
                rejections.append((name, v.reason))
        return suggested, passed, rejections

    b_sug, b_pass, b_rej = fix_stats("builtin")
    rows = [
        ("1. Valid programs parse without error", f"{valid_ok}/{len(valid_files)}", pct(valid_ok, len(valid_files)),
         "95%", valid_ok / len(valid_files) >= TARGETS["valid"]),
        ("2. Faulty programs: right class and line", f"{class_line}/{len(manifest)}", pct(class_line, len(manifest)),
         "90%", class_line / len(manifest) >= TARGETS["faulty"]),
        ("3a. Built-in suggested fixes that recompile", f"{b_pass}/{b_sug}", pct(b_pass, b_sug), "80%",
         b_sug and b_pass / b_sug >= TARGETS["fixes"]),
    ]
    l_rej = []
    if args.llm:
        if not llm.is_configured():
            print("ANTHROPIC_API_KEY not set; skipping --llm")
        else:
            l_sug, l_pass, l_rej = fix_stats("llm")
            rows.append(("3b. Claude suggested fixes that recompile", f"{l_pass}/{l_sug}", pct(l_pass, l_sug),
                         "80%", l_sug and l_pass / l_sug >= TARGETS["fixes"]))

    lines = ["# Evaluation results", "",
             f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `scripts/evaluate.py`"
             f"{' --llm' if args.llm else ''}.", "",
             "| Target | Result | Rate | Goal | Met |", "|---|---|---|---|---|"]
    for label, frac, rate, goal, met in rows:
        lines.append(f"| {label} | {frac} | {rate} | {goal} | {'yes' if met else 'no'} |")
    lines += ["", f"Extra: {ran_ok}/{valid_ok} valid programs also ran to completion in the interpreter; "
                  f"{exact_code}/{len(manifest)} faulty programs got the exact error code.",
              f"Built-in explainer offered a fix for {b_sug}/{len(manifest)} errors; the rest get an "
              f"explanation only (the fix needs a human decision).",
              "", "Target 4 (clarity survey, +1 point over standard messages) is measured with students; "
                  "see `docs/survey.md`.", ""]
    for title, items in (("Valid programs that failed", valid_fail), ("Faulty programs misreported", faulty_fail),
                         ("Rejected built-in fixes", b_rej), ("Rejected Claude fixes", l_rej)):
        if items:
            lines.append(f"## {title}")
            lines += [f"- `{n}`: {why}" for n, why in items]
            lines.append("")
    out = ROOT / "docs" / "evaluation.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[4:4 + len(rows) + 2]))
    print(f"\nreport written to {out.relative_to(ROOT)}")
    return 0 if all(r[4] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
