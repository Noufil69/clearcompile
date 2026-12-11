# Clarity survey (target 4)

**Goal:** ClearCompile messages score at least **+1 point** higher than standard messages on a 1–5 clarity scale, rated by 20 beginner students.

## Setup

1. Pick 10 faulty programs from `corpus/faulty/`, covering at least one of each class (lexical, syntax, name, type, function).
2. For each one, produce:
   - **A**: the standard message (the "Compiler says" box, or `python -m clearcompile file.mc --no-llm`)
   - **B**: the ClearCompile explanation (with `ANTHROPIC_API_KEY` set, so Claude is used where it passes verification)
3. Randomise the order of A and B for each question. Don't label which is which.
4. Participants: 20 students in their first or second programming course.

## Questions (per program)

For message A and message B separately:

1. How clearly does this message tell you **what is wrong**? (1 = not at all, 5 = completely)
2. How clearly does it tell you **how to fix it**? (1–5)

Then once per program: **Which message would you rather get?** (A / B / no preference)

Optional task: give half the students only A, and the other half only B, and time how long each takes to fix the program.

## Analysis

- Mean clarity score for A vs B per question; overall difference, with the target being ≥ 1.0.
- Paired comparison per student (Wilcoxon signed-rank, since the ratings are ordinal).
- Preference percentage.
- Report any explanation that students rated low, and why.

Template table for the report:

| Program | Error | A: what (mean) | B: what (mean) | A: how-to-fix | B: how-to-fix | Prefer B |
|---|---|---|---|---|---|---|
| f01_semi_decl | S002 | | | | | |
