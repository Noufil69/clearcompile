"""char type, arrays, #include and the C library subset."""
from clearcompile import compile_source
from clearcompile.explain import explain_program
from clearcompile.interpreter import run_program


def codes(src):
    return [(e.code, e.line) for e in compile_source(src).errors]


def run(src):
    r = compile_source(src)
    assert r.ok, [e.standard() for e in r.errors]
    out = run_program(r.ast)
    assert out["ok"], out
    return out["output"]


def fix_of(src, i=0):
    return explain_program(src, use_llm=False)["items"][i].get("fix")


# ---------- char ----------
def test_char_literals_and_arithmetic():
    assert run("char c = 'a';\nc += 2;\nprint(c);\nint code = 'A';\nprint(code);\nprint('b' - 'a');") == ["c", "65", "1"]


def test_char_escape_and_string_concat():
    assert run("string s = \"ab\";\nprint(s + 'c');\nprint(len(\"x\\ty\"));") == ["abc", "3"]


def test_char_literal_errors():
    assert codes("char c = 'ab';") == [("L004", 1)]
    assert codes("char c = '';") == [("L004", 1)]
    assert codes("char c = 5;") == [("T001", 1)]


def test_string_index_reads_char_but_cannot_write():
    assert run('string s = "hey";\nprint(s[1]);') == ["e"]
    assert codes('string s = "hey";\ns[0] = \'H\';') == [("T007", 2)]


# ---------- arrays ----------
def test_arrays_basics():
    src = ("int a[5] = {1, 2, 3};\na[4] = 10;\na[0] += 5;\nint t = 0;\n"
           "for (int i = 0; i < len(a); i++) { t += a[i]; }\nprint(t);\nprint(a[3]);")
    assert run(src) == ["21", "0"]


def test_array_size_from_initializer_and_params_by_reference():
    src = ("void fill(int a[], int v) {\n  for (int i = 0; i < len(a); i++) { a[i] = v; }\n}\n"
           "int b[] = {1, 2, 3};\nfill(b, 7);\nprint(b[0] + b[1] + b[2]);")
    assert run(src) == ["21"]


def test_array_compile_errors():
    assert codes("int a[];") == [("S008", 1)]
    assert codes("int a[0];") == [("S008", 1)]
    assert codes("int a[2] = {1, 2, 3};") == [("T011", 1)]
    assert codes("int a[3];\nprint(a[3]);") == [("T010", 2)]
    assert codes("int a[3];\nprint(a[-1]);") == [("T010", 2)]
    assert codes("int a[3];\nprint(a[1.5]);") == [("T008", 2)]
    assert codes("int x = 1;\nprint(x[0]);") == [("T009", 2)]
    assert codes("int a[3];\nint b[3];\na = b;") == [("T007", 3)]
    assert codes("int a[3];\nprint(a);") == [("T007", 2)]
    assert codes("int a[3];\nint x = a + 1;") == [("T002", 2)]
    assert codes('int a[2] = {1, "x"};') == [("T001", 1)]


def test_runtime_out_of_bounds():
    r = compile_source("int a[3];\nint i = 3;\nprint(a[i]);")
    out = run_program(r.ast)
    assert not out["ok"] and out["line"] == 3 and "out of bounds" in out["error"]


def test_too_many_initializers_fix():
    f = fix_of("int a[2] = {1, 2, 3};")
    assert f and f["diff"][0]["after"] == "int a[3] = {1, 2, 3};"


# ---------- #include + library ----------
def test_library_needs_include_and_fix_adds_it():
    src = "int n = 9;\nprint(sqrt(n));"
    assert codes(src) == [("N006", 2)]
    f = fix_of(src)
    assert f["diff"][0] == {"line": 0, "op": "insert_after", "before": None, "after": "#include <math.h>"}
    assert compile_source(f["fixed_source"]).ok


def test_include_fix_goes_after_existing_includes():
    src = "#include <stdio.h>\nprint(strlen(\"hi\"));"
    f = fix_of(src)
    assert f["diff"][0]["line"] == 1 and f["diff"][0]["after"] == "#include <string.h>"


def test_unknown_header_and_directives():
    assert codes("#include <maths.h>") == [("N005", 1)]
    assert fix_of("#include <maths.h>")["diff"][0]["after"] == "#include <math.h>"
    assert codes("#define N 5") == [("L005", 1)]
    assert codes("int x = 1;\n{\n#include <math.h>\n}") == [("S001", 3)]


def test_library_typo_fix_renames_and_includes():
    f = fix_of("print(sqr(4.0));")
    assert f and compile_source(f["fixed_source"]).ok


def test_library_functions_run():
    src = ("#include <math.h>\n#include <stdlib.h>\n#include <string.h>\n#include <ctype.h>\n"
           "print(sqrt(16));\nprint(pow(2, 3));\nprint(abs(-4));\nprint(floor(2.7));\nprint(strlen(\"abc\"));\n"
           "print(strcmp(\"a\", \"b\"));\nprint(toupper('q'));\nprint(isdigit('5'));\nprint(atoi(\"42\") + 1);")
    assert run(src) == ["4.0", "8.0", "4", "2.0", "3", "-1", "Q", "true", "43"]


def test_rand_is_reproducible():
    src = "#include <stdlib.h>\nsrand(7);\nprint(rand());\nsrand(7);\nprint(rand());"
    a, b = run(src)
    assert a == b


def test_math_runtime_errors():
    out = run_program(compile_source("#include <math.h>\nprint(sqrt(-1));").ast)
    assert not out["ok"] and "negative" in out["error"]


# ---------- printf ----------
def test_printf_output_and_newlines():
    src = ('#include <stdio.h>\nint n = 3;\nfloat avg = 2.5;\nchar g = \'B\';\n'
           'printf("n=%d avg=%.2f g=%c name=%s 100%%\\n", n, avg, g, "x");\nprintf("a");\nprintf("b\\n");')
    assert run(src) == ["n=3 avg=2.50 g=B name=x 100%", "ab"]


def test_printf_checks_format():
    assert codes('#include <stdio.h>\nfloat f = 1.5;\nprintf("%d\\n", f);') == [("F006", 3)]
    assert codes('#include <stdio.h>\nprintf("%d %d\\n", 1);') == [("F006", 2)]
    assert codes('#include <stdio.h>\nprintf("%q\\n", 1);') == [("F006", 2)]
    assert codes('#include <stdio.h>\nprintf(5);') == [("F002", 2)]


def test_printf_fix_swaps_placeholder():
    f = fix_of('#include <stdio.h>\nfloat avg = 2.5;\nprintf("avg = %d\\n", avg);')
    assert f and f["diff"][0]["after"] == 'printf("avg = %f\\n", avg);'
