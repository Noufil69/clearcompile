# Evaluation results

Generated 2026-12-11 21:11 by `scripts/evaluate.py`.

| Target | Result | Rate | Goal | Met |
|---|---|---|---|---|
| 1. Valid programs parse without error | 40/40 | 100.0% | 95% | yes |
| 2. Faulty programs: right class and line | 60/60 | 100.0% | 90% | yes |
| 3a. Built-in suggested fixes that recompile | 33/33 | 100.0% | 80% | yes |

Extra: 40/40 valid programs also ran to completion in the interpreter; 60/60 faulty programs got the exact error code.
Built-in explainer offered a fix for 33/60 errors; the rest get an explanation only (the fix needs a human decision).

Target 4 (clarity survey, +1 point over standard messages) is measured with students; see `docs/survey.md`.
