# ClearCompile

A compiler for **MiniC**, a teaching subset of C with arrays, `char`, and `#include` for parts of the C standard library, whose error messages explain themselves.
Every suggested fix is **checked by recompiling** before a student ever sees it.

```
int age = 20
print(age);
```

| Standard compiler | ClearCompile |
|---|---|
| `1:13: error: expected ';' after declaration before 'print'` | Line 1 is missing a semicolon at the end. The compiler kept reading and hit `print` on the next line, which is why it got confused. Add `;` at the end of line 1. |
| | Fix: `int age = 20;` ✓ verified, recompiled with 0 errors |

Compiler Construction project, Iqra University: **Abdul Rauf (72812) · Maaz Siddique (72881) · Noufil Naveed (72253)**

---

## How it works

```
source ─► 1 Lexer ─► 2 Parser ─► 3 Semantic checks ─► error records
                                                         │
             ┌───────────────────────────────────────────┘
             ▼
        4 Explain (Claude API, or built-in rules)
             │  explanation + minimal edit
             ▼
        5 Verify: apply edit ─► recompile ─► accept / reject
             │  rejected? retry once with the reason, then fall back to built-in rules
             ▼
        student sees: original message + plain-language one + verified fix
```

1. **Lexer** (`clearcompile/lexer.py`) turns text into tokens. Bad characters are recorded and lexing continues.
2. **Parser** (`clearcompile/parser.py`) is recursive descent with **panic-mode recovery**, so one pass reports several syntax errors. A missing `;` or `)` is reported on the line that needs it, not on the next line.
3. **Semantic analysis** (`clearcompile/semantic.py`) handles scopes, types and functions. It uses an internal `error` type so one mistake doesn't cause a chain of follow-on errors.
4. **Explainer** (`clearcompile/explain/llm.py`) sends Claude *only* the structured error record and the numbered program, and asks for JSON: `{explanation, edits}`.
5. **Verifier** (`clearcompile/explain/fixes.py`) applies the edit and recompiles. A fix is shown only if it passes **all** of these:
   - **shape**: 1–3 edits, inside a small window around the error
   - **honest**: it doesn't delete or comment out the code just to make the error disappear
   - **resolves**: the targeted error is gone after recompiling
   - **safe**: no new error on an edited line, and no new error elsewhere. (Semantic errors that were hidden behind a syntax error count as *revealed*, not *caused*.)
   - **grounded**: the explanation doesn't point at the wrong line

If Claude's answer fails, it gets **one retry** with the rejection reason. If that fails too, ClearCompile shows its **built-in rule-based explanation**, and that fix goes through the same verifier. With no API key at all, the whole app still works using the built-in rules.

Programs that compile are run by a small tree-walking **interpreter** (`clearcompile/interpreter.py`), with step, output and recursion limits.

## What we changed from the proposal

See [`docs/improvements.md`](docs/improvements.md). In short: "it recompiles" isn't enough proof that a fix is right, so the verifier also checks that the fix is minimal, is honest, and doesn't introduce new errors. We also added a retry with the rejection reason, an offline mode with built-in rules, multi-error recovery, cascade suppression, caching, cost limits, an interpreter and a web playground.

## Run it locally (Windows PowerShell)

```powershell
cd clearcompile
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest -q
uvicorn server.app:app --reload
```

Then open http://127.0.0.1:8000.

To turn on AI explanations, copy `.env.example` to `.env` and set your key in the terminal session. Never paste the key into code or commit it.

```powershell
$env:ANTHROPIC_API_KEY = "your-key-here"
uvicorn server.app:app --reload
```

Command line:

```powershell
python -m clearcompile corpus\faulty\f01_semi_decl.mc
python -m clearcompile corpus\valid\v40_fizzbuzz.mc
python -m clearcompile myprogram.mc --no-llm --tokens
```

## Evaluation

```powershell
python scripts/evaluate.py          # built-in explainer, free
python scripts/evaluate.py --llm    # also scores Claude's raw suggestions (uses API credits)
```

The corpus has **40 valid + 60 faulty** programs (`corpus/`). Each faulty program contains one known error; `corpus/faulty/manifest.json` lists its code, class and line. The latest results are in [`docs/evaluation.md`](docs/evaluation.md).

| Target (from proposal) | Goal | Result (built-in) |
|---|---|---|
| Valid programs parse without error | 95% | 40/40 |
| Faulty programs: right error class and line | 90% | 60/60 |
| Suggested fixes that recompile | 80% | 32/32 (fixes offered for 32 of 60 errors) |
| Clarity rating vs standard messages | +1 point | survey: [`docs/survey.md`](docs/survey.md) |

> We wrote this corpus alongside the compiler, so 100% here is an upper bound. For the final report, also run a held-out set of programs written by classmates.

## Deploy

See [`docs/deploy.md`](docs/deploy.md) for Render (free) and a custom subdomain such as `clearcompile.noufilnaveed.com`.

## MiniC at a glance

MiniC is a teaching subset of C.

```c
#include <stdio.h>               // C library headers (see table below)
#include <math.h>

float average(int a[], int n) {  // functions at top level, array params use []
    float sum = 0;
    for (int i = 0; i < n; i++) {
        sum += a[i];
    }
    return sum / n;
}

int marks[] = {70, 85, 90, 65, 88};   // 1-D arrays, size from the list or int a[5];
char grade = 'A';                      // char: one character in single quotes
string name = "Noufil";                // MiniC extra: a real string type

printf("%s: %.2f (%c)\n", name, average(marks, 5), grade);
print(sqrt(144));                      // print(), len(), str() are always available
```

Types: `int` `float` `char` `bool` `string`, plus `void` for functions. Arrays are one-dimensional, indexes start at 0, and indexes are checked both at compile time (for constant indexes) and at run time.

| Header | Functions |
|---|---|
| `<stdio.h>` | `printf` (`%d %i %f %.2f %s %c %%`, format checked against the arguments), `puts`, `putchar` |
| `<math.h>` | `sqrt pow fabs floor ceil round sin cos log` |
| `<stdlib.h>` | `abs rand srand atoi atof` |
| `<string.h>` | `strlen strcmp` |
| `<ctype.h>` | `isdigit isalpha isupper islower isspace toupper tolower` |

Calling a library function without its header gives `N006 Missing #include`. ClearCompile then suggests the `#include` line and checks it by recompiling.

Not supported: pointers, structs, 2-D arrays, `#define` and macros, casts, `scanf`.

Error codes: `L` lexical · `S` syntax · `N` names/scope/headers · `T` types and arrays · `F` functions and printf. The full list is in `clearcompile/errors.py`.

## Project layout

```
clearcompile/          compiler package
  lexer.py parser.py semantic.py compiler.py interpreter.py errors.py library.py
  explain/             llm.py (Claude client) · templates.py (built-in rules) · fixes.py (verifier) · pipeline.py
server/                FastAPI app + static web playground
corpus/                40 valid + 60 faulty programs, manifest.json
scripts/               build_corpus.py · evaluate.py
tests/                 pytest suite (lexer, parser, semantics, verifier, retry/fallback, API, corpus)
docs/                  improvements, evaluation, survey, deploy
```

## License

MIT
