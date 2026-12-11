# Improvements over the original proposal

The proposal's core idea holds up: ground the LLM in the compiler's own error record, then verify the fix by recompiling. Building it exposed a few gaps. Here is what changed and why.

## 1. "It recompiles" is not proof the fix is right

**Gap:** A fix can compile and still be wrong. The LLM could delete the broken line, comment it out, or "fix" one error while creating another somewhere else.

**Change:** The verifier (`clearcompile/explain/fixes.py`) now has five checks instead of one:

| Check | Rejects |
|---|---|
| Shape | more than 3 edits, or edits far from the error |
| Honest | replacing a line with much less code (deleting or commenting out the problem) |
| Resolves | the targeted error is still there after recompiling |
| Safe | any new error on an edited line, or a new error of a phase that already ran |
| Grounded | an explanation that mentions the wrong line number |

The slide's own example, `int age = "20";`, is rejected because the fix *itself* causes a type error on the edited line.

## 2. Multiple errors and cascades

**Gap:** Real student code often has several errors, and naive compilers bury the real one under follow-on errors.

**Change:**
- Panic-mode recovery in the parser, which resumes at the next statement, so one compile reports several syntax errors.
- A missing `;` or `)` is reported on the line that needs it, as in the slide (line 1, not line 2).
- At most one error per token position. Syntax errors on a line that already has a lexical error are hidden.
- Semantic checks only run on a tree that parsed cleanly, and an internal `error` type absorbs follow-ons (an undeclared variable is reported once).
- When fixing a syntax error reveals a semantic error that was hidden before, the verifier counts it as *revealed*, not *caused*.

## 3. What happens when the LLM is wrong

**Gap:** The proposal discards a bad answer and shows only the original message, which leaves the student with exactly the cryptic message the project set out to replace.

**Change:** A wrong answer gets **one retry** that includes the rejection reason, e.g. "recompiled: the fix itself causes 1:1: error: incompatible types...". If the retry also fails, ClearCompile shows its **built-in rule-based explanation**, and any fix from it goes through the same verifier. The card shows how the answer was checked, including each rejection, which also makes a good demo for the report.

## 4. Works without an API key

**Gap:** If the project depends on a paid API, it fails on presentation day when Wi-Fi or credits run out, and it can't be hosted publicly for free.

**Change:** `clearcompile/explain/templates.py` covers every error code with a plain-language explanation, and gives a verified automatic fix for the common ones (missing `;` or brackets, typos with a close match, `=` vs `==`, unknown type names, quoted numbers, missing return, wrong quotes). Tests and evaluation run fully offline.

## 5. Cost and abuse protection for public hosting

- Per-IP hourly limit and a global daily cap on LLM calls (`LLM_PER_IP_PER_HOUR`, `LLM_DAILY_CAP`). When a limit is hit, the app falls back to built-in rules instead of returning an error.
- Answers are cached per (program, error), so a refresh doesn't spend credits again.
- Limits on source size, plus interpreter step, output and recursion limits.
- Security headers (CSP, nosniff, frame options). The UI builds the DOM with `textContent` only, so user code is never parsed as HTML.
- The API key is read from an environment variable only (see `SECURITY.md`).

## 6. Extras that make it a better portfolio piece

- A tree-walking interpreter, so working programs actually run.
- A web playground with error highlighting, diff view, one-click "Apply fix" and "Fix all", plus Tokens and AST tabs that show each compiler phase.
- A command-line interface (`python -m clearcompile file.mc`).
- `scripts/evaluate.py` measures the proposal's targets and writes `docs/evaluation.md`.
- GitHub Actions run the tests and evaluation on every push.

## Suggested change to the deck

- Slide "Safety net": list the five checks, not just "recompile".
- Slide "Plan": add a held-out test set written by classmates, because our own corpus was written alongside the compiler.
- Slide "Measure": report fix **coverage** (how many errors get a verified fix) next to fix **accuracy**. Accuracy alone can look perfect if the system only attempts easy cases.
