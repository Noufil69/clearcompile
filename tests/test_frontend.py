"""Lexer, parser and semantic checks."""
from clearcompile import compile_source
from clearcompile.lexer import tokenize
from clearcompile.interpreter import run_program


def codes(src):
    return [(e.code, e.line) for e in compile_source(src).errors]


# ---------- lexer ----------
def test_tokens_of_slide_example():
    toks, errs = tokenize("int age = 20\nprint(age);")
    assert not errs
    assert [t.value for t in toks[:-1]] == ["int", "age", "=", "20", "print", "(", "age", ")", ";"]
    assert toks[4].line == 2


def test_lexer_keeps_going_after_bad_char():
    toks, errs = tokenize("int x = 5 @ 3;\nint y = 2;")
    assert [e.code for e in errs] == ["L001"]
    assert any(t.value == "y" for t in toks)


def test_unterminated_string_and_bad_number():
    assert codes('string s = "abc;\nprint(s);') == [("L002", 1)]
    assert codes("int n = 12abc;") == [("L003", 1)]


def test_wrong_quotes_reported_once():
    assert codes("string s = 'hi';") == [("L004", 1)]


def test_comments_ignored():
    assert codes("// hi\nint x = 1; /* a\nb */ print(x);") == []


# ---------- parser ----------
def test_missing_semicolon_reported_on_its_own_line():
    errs = compile_source("int age = 20\nprint(age);").errors
    assert [(e.code, e.line) for e in errs] == [("S002", 1)]
    assert errs[0].context["next_line_starts_with"] == "'print'"


def test_recovery_reports_several_syntax_errors():
    assert codes("int a = 1\nint b = 2\nprint(a + b);") == [("S002", 1), ("S002", 2)]


def test_unclosed_brace_points_at_opening_line():
    assert codes("int f(int a) {\n  return a;\n") == [("S003", 1)]


def test_assignment_in_condition():
    errs = compile_source("int x = 1;\nif (x = 1) { print(x); }").errors
    assert errs[0].code == "S001" and "==" in errs[0].context["hint"]


def test_unknown_type_suggests_real_one():
    e = compile_source("integer x = 5;").errors[0]
    assert e.code == "S007" and e.context["suggestion"] == "int"


def test_parser_never_loops_on_garbage():
    for src in [")))", "}}}{{{", "int", "if", "for (;;", "print(", "= = =", "int f( {"]:
        compile_source(src)   # must terminate


# ---------- semantic ----------
def test_semantic_skipped_when_syntax_broken():
    r = compile_source("int x = 1\nprint(y);")
    assert not r.semantic_ran and [e.code for e in r.errors] == ["S002"]


def test_type_mismatch_and_widening():
    assert codes('int x = "hello";') == [("T001", 1)]
    assert codes("float f = 3;") == []
    assert codes("int i = 3.5;") == [("T001", 1)]


def test_undeclared_suggests_close_name_and_reports_once():
    errs = compile_source("int count = 1;\nprint(cuont);\nprint(cuont);").errors
    assert len(errs) == 1 and errs[0].context["suggestion"] == "count"


def test_scopes():
    assert codes("if (true) { int t = 1; }\nprint(t);") == [("N001", 2)]
    assert codes("int x = 1;\n{ int x = 2; }") == []
    assert codes("int a = 1;\nint a = 2;") == [("N002", 2)]


def test_functions():
    base = "int add(int a, int b) {\n  return a + b;\n}\n"
    assert codes(base + "print(add(1, 2));") == []
    assert codes(base + "print(add(1));") == [("F001", 4)]
    assert codes(base + 'print(add(1, "2"));') == [("F002", 4)]
    assert codes("print(nope(1));") == [("N003", 1)]
    assert codes("int f(int a) {\n  if (a > 0) { return 1; }\n}") == [("T005", 3)]
    assert codes("int f(int a) {\n  if (a > 0) { return 1; } else { return 2; }\n}") == []


def test_operators():
    assert codes('int n = 1;\nprint("n" + n);') == [("T002", 2)]
    assert codes('print("a" + str(1));') == []
    assert codes("int a = 1;\nif (a) { }") == [("T003", 2)]
    assert codes("break;") == [("F005", 1)]


# ---------- interpreter ----------
def test_interpreter_runs_programs():
    src = ("int fact(int n) {\n if (n <= 1) { return 1; }\n return n * fact(n - 1);\n}\n"
           "float s = 0;\nfor (int i = 1; i <= 4; i++) { s += i; }\nprint(fact(5));\nprint(s / 4);\nprint(7 / 2);\nprint(-7 / 2);")
    r = compile_source(src)
    assert r.ok
    assert run_program(r.ast)["output"] == ["120", "2.5", "3", "-3"]


def test_interpreter_stops_infinite_loops():
    r = compile_source("while (true) { }")
    out = run_program(r.ast)
    assert not out["ok"] and "step limit" in out["error"]


def test_runtime_division_by_zero():
    r = compile_source("int z = 0;\nprint(1 / z);")
    out = run_program(r.ast)
    assert not out["ok"] and out["line"] == 2
