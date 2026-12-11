"""Generates the 100-program test corpus (40 valid, 60 faulty) and its manifest.

Run:  python scripts/build_corpus.py
Each faulty program has exactly one intended error; the manifest records its
code, class and line, which the evaluation script checks against.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "corpus"

VALID = {
    "hello": 'print("Hello, world!");\n',
    "variables": 'int a = 5;\nfloat b = 2.5;\nstring s = "hi";\nbool t = true;\nprint(a);\nprint(b);\nprint(s);\nprint(t);\n',
    "arithmetic": "int x = 7;\nint y = 3;\nprint(x + y);\nprint(x - y);\nprint(x * y);\nprint(x / y);\nprint(x % y);\n",
    "float_math": "float r = 2.0;\nfloat area = 3.14159 * r * r;\nprint(area);\n",
    "int_to_float": "int n = 4;\nfloat f = n;\nf = f / 3;\nprint(f);\n",
    "concat": 'string first = "Ada";\nstring last = "Lovelace";\nprint(first + " " + last);\n',
    "str_builtin": 'int age = 21;\nprint("Age: " + str(age));\n',
    "len_builtin": 'string w = "compiler";\nprint(len(w));\n',
    "if_else": 'int t = 30;\nif (t > 25) {\n    print("hot");\n} else {\n    print("fine");\n}\n',
    "else_if": ('int m = 72;\nif (m >= 85) {\n    print("A");\n} else if (m >= 70) {\n    print("B");\n}'
                ' else {\n    print("C");\n}\n'),
    "while_loop": "int i = 0;\nwhile (i < 5) {\n    print(i);\n    i = i + 1;\n}\n",
    "for_loop": "for (int i = 0; i < 3; i++) {\n    print(i * i);\n}\n",
    "nested_loops": ('for (int i = 1; i <= 3; i++) {\n    for (int j = 1; j <= 3; j++) {\n'
                     '        print(i * j);\n    }\n}\n'),
    "break_loop": "int n = 0;\nwhile (true) {\n    n++;\n    if (n == 4) {\n        break;\n    }\n}\nprint(n);\n",
    "continue_loop": "for (int i = 0; i < 6; i++) {\n    if (i % 2 == 0) {\n        continue;\n    }\n    print(i);\n}\n",
    "function_basic": "int square(int x) {\n    return x * x;\n}\nprint(square(9));\n",
    "function_void": 'void greet(string name) {\n    print("Hi " + name);\n}\ngreet("Sara");\n',
    "function_multi": "float avg(int a, int b, int c) {\n    return (a + b + c) / 3.0;\n}\nprint(avg(1, 2, 4));\n",
    "recursion_fact": "int fact(int n) {\n    if (n <= 1) {\n        return 1;\n    }\n    return n * fact(n - 1);\n}\nprint(fact(6));\n",
    "recursion_fib": ("int fib(int n) {\n    if (n < 2) {\n        return n;\n    }\n"
                      "    return fib(n - 1) + fib(n - 2);\n}\nprint(fib(10));\n"),
    "bool_logic": "bool a = true;\nbool b = false;\nprint(a && b);\nprint(a || b);\nprint(!b);\n",
    "comparison": 'int a = 3;\nint b = 3;\nif (a == b && a != 0) {\n    print("same");\n}\n',
    "compound_assign": "int s = 10;\ns += 5;\ns -= 3;\nprint(s);\n",
    "string_append": 'string msg = "a";\nmsg += "b";\nmsg += "c";\nprint(msg);\n',
    "scopes": "int x = 1;\n{\n    int x = 2;\n    print(x);\n}\nprint(x);\n",
    "shadow_param": "int x = 100;\nint f(int x) {\n    return x + 1;\n}\nprint(f(1));\nprint(x);\n",
    "call_before_def": "print(twice(4));\nint twice(int n) {\n    return n * 2;\n}\n",
    "sum_loop": "int total = 0;\nfor (int i = 1; i <= 100; i++) {\n    total += i;\n}\nprint(total);\n",
    "gcd": ("int gcd(int a, int b) {\n    while (b != 0) {\n        int t = b;\n        b = a % b;\n"
            "        a = t;\n    }\n    return a;\n}\nprint(gcd(48, 18));\n"),
    "is_prime": ("bool isPrime(int n) {\n    if (n < 2) {\n        return false;\n    }\n"
                 "    for (int d = 2; d * d <= n; d++) {\n        if (n % d == 0) {\n            return false;\n"
                 "        }\n    }\n    return true;\n}\nprint(isPrime(97));\n"),
    "max_func": "int max(int a, int b) {\n    if (a > b) {\n        return a;\n    } else {\n        return b;\n    }\n}\nprint(max(3, 8));\n",
    "unary_minus": "int a = -5;\nint b = -a;\nprint(a + b);\nprint(-(a * 2));\n",
    "parens": "int r = (2 + 3) * (4 - 1);\nprint(r);\n",
    "comments": "// a line comment\nint x = 1; // trailing comment\n/* block\n   comment */\nprint(x);\n",
    "temperature": "float c = 37.0;\nfloat f = c * 9 / 5 + 32;\nprint(f);\n",
    "countdown": 'int n = 3;\nwhile (n > 0) {\n    print(n);\n    n--;\n}\nprint("liftoff");\n',
    "power": ("int power(int b, int e) {\n    int r = 1;\n    for (int i = 0; i < e; i++) {\n        r = r * b;\n"
              "    }\n    return r;\n}\nprint(power(2, 10));\n"),
    "decl_no_init": "int x;\nx = 42;\nprint(x);\n",
    "string_compare": 'string pw = "secret";\nif (pw == "secret") {\n    print("ok");\n}\n',
    "fizzbuzz": ('for (int i = 1; i <= 15; i++) {\n    if (i % 15 == 0) {\n        print("FizzBuzz");\n'
                 '    } else if (i % 3 == 0) {\n        print("Fizz");\n    } else if (i % 5 == 0) {\n'
                 '        print("Buzz");\n    } else {\n        print(i);\n    }\n}\n'),
}

# name: (source, code, line)
FAULTY = {
    # ---- syntax: missing semicolon (S002) ----
    "semi_decl": ("int age = 20\nprint(age);\n", "S002", 1),
    "semi_assign": ("int x = 1;\nx = x + 1\nprint(x);\n", "S002", 2),
    "semi_print": ('print("a")\nprint("b");\n', "S002", 1),
    "semi_return": ("int f() {\n    return 1\n}\nprint(f());\n", "S002", 2),
    "semi_in_loop": ("int i = 0;\nwhile (i < 3) {\n    i = i + 1\n}\n", "S002", 3),
    "semi_same_line": ("int a = 1 int b = 2;\n", "S002", 1),
    "semi_last_line": ("int a = 1;\nprint(a)", "S002", 2),
    "semi_break": ("while (true) {\n    break\n}\n", "S002", 2),
    "semi_call": ("void f() {\n    print(1);\n}\nf()\nprint(2);\n", "S002", 4),
    "semi_compound": ("int s = 0;\ns += 2\nprint(s);\n", "S002", 2),
    # ---- syntax: brackets (S003) ----
    "paren_print": ("print((1 + 2);\n", "S003", 1),
    "paren_if": ("int a = 1;\nif (a > 0 {\n    print(a);\n}\n", "S003", 2),
    "paren_call": ("int f(int a) {\n    return a;\n}\nprint(f(1);\n", "S003", 4),
    "brace_func": ("int f(int a) {\n    return a;\n\nprint(f(2));\n", "S003", 1),
    "brace_if": ("int a = 1;\nif (a > 0) {\n    print(a);\n", "S003", 2),
    "brace_while": ("int i = 0;\nwhile (i < 2) {\n    i++;\n", "S003", 2),
    # ---- syntax: other ----
    "assign_in_if": ("int x = 3;\nif (x = 3) {\n    print(x);\n}\n", "S001", 2),
    "assign_in_while": ("int x = 0;\nwhile (x = 0) {\n    x++;\n}\n", "S001", 2),
    "unknown_type": ("integer x = 5;\nprint(x);\n", "S007", 1),
    "unknown_type_String": ('String s = "hi";\nprint(s);\n', "S007", 1),
    "unknown_type_double": ("double d = 1.5;\n", "S007", 1),
    "stray_close_brace": ("int a = 1;\n}\nprint(a);\n", "S001", 2),
    "else_without_if": ('int a = 1;\nelse {\n    print("x");\n}\n', "S001", 2),
    "missing_paren_if": ("int a = 1;\nif a > 0 {\n    print(a);\n}\n", "S001", 2),
    "missing_expr": ("int x = ;\n", "S004", 1),
    "missing_operand": ("int x = 3 + ;\n", "S004", 1),
    "keyword_as_name": ("int while = 3;\n", "S005", 1),
    "digit_name": ("int 2x = 3;\n", "L003", 1),
    "bad_assign_target": ("int a = 1;\na + 1 = 3;\n", "S006", 2),
    "missing_equals": ("int x 5;\n", "S001", 1),
    # ---- lexical ----
    "stray_at": ("int x = 5 @ 3;\n", "L001", 1),
    "stray_hash": ("int x = 5;\n#print(x);\n", "L005", 2),
    "single_quote": ("string s = 'hi';\n", "L004", 1),
    "smart_quotes": ("string s = “hello”;\n", "L001", 1),
    "single_amp": ("bool a = true;\nbool b = a & false;\n", "L001", 2),
    "unterminated_string": ('string s = "abc;\nprint(s);\n', "L002", 1),
    "bad_number": ("int n = 12abc;\n", "L003", 1),
    # ---- names ----
    "undeclared": ("print(total);\n", "N001", 1),
    "typo_var": ("int count = 1;\nprint(cuont);\n", "N001", 2),
    "use_out_of_scope": ("if (true) {\n    int t = 1;\n}\nprint(t);\n", "N001", 4),
    "loop_var_scope": ("for (int i = 0; i < 3; i++) {\n    print(i);\n}\nprint(i);\n", "N001", 4),
    "assign_undeclared": ("x = 5;\n", "N001", 1),
    "redeclare": ("int a = 1;\nint a = 2;\n", "N002", 2),
    "redeclare_param": ("int f(int a) {\n    int a = 2;\n    return a;\n}\n", "N002", 2),
    "undeclared_func": ("print(sqaure(3));\n", "N003", 1),
    "typo_func": ("int square(int x) {\n    return x * x;\n}\nprint(sqare(3));\n", "N003", 4),
    # ---- types ----
    "str_to_int": ('int x = "hello";\n', "T001", 1),
    "quoted_number": ('int age = "20";\n', "T001", 1),
    "float_to_int": ("int x = 2.5;\n", "T001", 1),
    "int_to_string_assign": ('string s = "a";\ns = 5;\n', "T001", 2),
    "string_plus_int": ('int n = 3;\nprint("n = " + n);\n', "T002", 2),
    "mod_float": ("float a = 5.0;\nprint(a % 2);\n", "T002", 2),
    "not_int": ("int a = 1;\nprint(!a);\n", "T002", 2),
    "int_condition": ("int a = 1;\nif (a) {\n    print(a);\n}\n", "T003", 2),
    "return_wrong_type": ('int f() {\n    return "x";\n}\n', "T004", 2),
    "missing_return": ("int f(int a) {\n    if (a > 0) {\n        return 1;\n    }\n}\n", "T005", 5),
    # ---- functions ----
    "too_few_args": ("int add(int a, int b) {\n    return a + b;\n}\nprint(add(1));\n", "F001", 4),
    "too_many_args": ("int one() {\n    return 1;\n}\nprint(one(1));\n", "F001", 4),
    "wrong_arg_type": ('int dbl(int a) {\n    return a * 2;\n}\nprint(dbl("4"));\n', "F002", 4),
    "break_outside": ("int a = 1;\nbreak;\n", "F005", 2),
}


def main() -> None:
    assert len(VALID) == 40, len(VALID)
    assert len(FAULTY) == 60, len(FAULTY)
    for sub in ("valid", "faulty"):
        d = ROOT / sub
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*.mc"):
            f.unlink()
    for i, (name, src) in enumerate(VALID.items(), 1):
        (ROOT / "valid" / f"v{i:02d}_{name}.mc").write_text(src, encoding="utf-8")
    from clearcompile.errors import ERROR_CODES
    manifest = {}
    for i, (name, (src, code, line)) in enumerate(FAULTY.items(), 1):
        fname = f"f{i:02d}_{name}.mc"
        (ROOT / "faulty" / fname).write_text(src, encoding="utf-8")
        manifest[fname] = {"code": code, "class": ERROR_CODES[code][0], "line": line}
    (ROOT / "faulty" / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(VALID)} valid and {len(FAULTY)} faulty programs to {ROOT}")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT.parent))
    main()
