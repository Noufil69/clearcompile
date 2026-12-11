"""Example programs shown in the playground."""

EXAMPLES = [
    {
        "id": "missing-semicolon",
        "title": "Missing semicolon (the slide example)",
        "source": "int age = 20\nprint(age);\n",
    },
    {
        "id": "type-mismatch",
        "title": "Text in a number variable",
        "source": 'int x = "hello";\nprint(x);\n',
    },
    {
        "id": "typo",
        "title": "Typo in a variable name",
        "source": 'int count = 0;\nwhile (count < 3) {\n    print(cuont);\n    count = count + 1;\n}\n',
    },
    {
        "id": "assign-in-if",
        "title": "'=' instead of '=='",
        "source": 'int score = 75;\nif (score = 100) {\n    print("perfect!");\n}\n',
    },
    {
        "id": "missing-return",
        "title": "Function that might not return",
        "source": ('int sign(int n) {\n    if (n > 0) {\n        return 1;\n    }\n    if (n < 0) {\n'
                   '        return -1;\n    }\n}\n\nprint(sign(-5));\n'),
    },
    {
        "id": "string-plus-int",
        "title": "Adding text and a number",
        "source": 'int total = 42;\nprint("Total: " + total);\n',
    },
    {
        "id": "several",
        "title": "Several errors at once",
        "source": ('integer width = 4;\nint height = 3\nint area = width * height;\nprint("Area: " + str(aera));\n'),
    },
    {
        "id": "missing-include",
        "title": "C library without #include",
        "source": ('#include <stdio.h>\n\nfloat side = 9;\nfloat root = sqrt(side);\n'
                   'printf("sqrt(%d) = %f\\n", side, root);\n'),
    },
    {
        "id": "array-bounds",
        "title": "Array index past the end",
        "source": ('int marks[5] = {70, 85, 90, 65, 88};\nint total = 0;\nfor (int i = 0; i < 5; i++) {\n'
                   '    total += marks[i];\n}\nprint(marks[5]);\n'),
    },
    {
        "id": "char-quotes",
        "title": "char vs string quotes",
        "source": "char initial = 'N';\nstring name = 'Noufil';\nprint(name + initial);\n",
    },
    {
        "id": "valid-c",
        "title": "Working program: arrays + C libraries",
        "source": ('#include <stdio.h>\n#include <math.h>\n#include <ctype.h>\n\n'
                   '// average of an array, using a function that takes an array\n'
                   'float average(int a[], int n) {\n    float sum = 0;\n    for (int i = 0; i < n; i++) {\n'
                   '        sum += a[i];\n    }\n    return sum / n;\n}\n\n'
                   'int marks[] = {70, 85, 90, 65, 88};\nstring name = "noufil";\n\n'
                   'printf("Student: %s (initial %c)\\n", name, toupper(name[0]));\n'
                   'printf("Average: %.2f\\n", average(marks, 5));\n'
                   'printf("sqrt(144) = %.0f\\n", sqrt(144));\n\n'
                   'for (int i = 0; i < len(marks); i++) {\n'
                   '    if (marks[i] >= 85) {\n        printf("marks[%d] = %d  (A)\\n", i, marks[i]);\n    }\n}\n'),
    },
    {
        "id": "valid",
        "title": "A working program",
        "source": ('// factorial and a loop: this one compiles and runs\nint fact(int n) {\n    if (n <= 1) {\n'
                   '        return 1;\n    }\n    return n * fact(n - 1);\n}\n\nfloat sum = 0;\n'
                   'for (int i = 1; i <= 5; i++) {\n    sum += i;\n    print("fact(" + str(i) + ") = " + str(fact(i)));\n}\n'
                   'print("average: " + str(sum / 5));\n'),
    },
]
