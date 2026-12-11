"""Built-in, rule-based explanations and fixes.

These run with no API key at all. They are used:
  * as the offline mode (demo, tests, or when the API budget is used up)
  * as the fallback when the LLM's answer fails verification
Their fixes go through exactly the same recompile check as the LLM's.
"""
from __future__ import annotations

import re
from typing import Optional

from ..errors import CompileError

DEFAULTS = {"int": "0", "float": "0.0", "string": '""', "bool": "false", "char": "' '"}
TYPE_WORDS = {"int": "a whole number (int)", "float": "a decimal number (float)",
              "string": "text (string)", "bool": "true/false (bool)", "void": "nothing (void)",
              "char": "a single character (char)",
              "nothing": "nothing"}


def _tw(t: Optional[str]) -> str:
    if t and t.endswith("[]"):
        return f"an array of {t[:-2]}"
    return TYPE_WORDS.get(t or "", f"'{t}'")


def _include_edit(lines: list[str], header: str) -> dict:
    """Insert '#include <header>' after the last existing #include (or at the very top)."""
    last = 0
    for i, l in enumerate(lines, 1):
        if l.lstrip().startswith("#include"):
            last = i
    return {"op": "insert_after", "line": last, "text": f"#include <{header}>"}


def _line(lines: list[str], n: int) -> str:
    return lines[n - 1] if 1 <= n <= len(lines) else ""


def _insert_at(text: str, col: int, s: str) -> str:
    i = max(0, min(len(text), col - 1))
    # put ';' / ')' right after the last code character, not after trailing spaces
    if s in (";", ")"):
        while i > 0 and text[i - 1] in " \t":
            i -= 1
    return text[:i] + s + text[i:]


def _replace_word(text: str, col: int, old: str, new: str) -> Optional[str]:
    i = col - 1
    if text[i:i + len(old)] == old:
        return text[:i] + new + text[i + len(old):]
    m = re.search(r"\b" + re.escape(old) + r"\b", text)
    if m:
        return text[:m.start()] + new + text[m.end():]
    return None


def explain(err: CompileError, source: str) -> tuple[str, Optional[list[dict]]]:
    """Return (plain-language explanation, edits or None)."""
    lines = source.split("\n")
    L = err.line
    text = _line(lines, L)
    c = err.context
    code = err.code

    if code == "S002":
        nxt = c.get("next_line_starts_with")
        why = f" The compiler kept reading and hit {nxt} on the next line, which is why it got confused." if nxt else ""
        return (f"Line {L} is missing a semicolon at the end. In MiniC every statement must finish with ';' "
                f"so the compiler knows where it stops.{why} Add ';' at the end of line {L}.",
                [{"op": "replace", "line": L, "text": _insert_at(text, err.col, ";")}])

    if code == "S003":
        if err.expected == "'}'":
            open_line = c.get("open_line", L)
            last = len(lines)
            while last > 1 and not lines[last - 1].strip():
                last -= 1
            indent = re.match(r"\s*", _line(lines, open_line)).group(0)
            return (f"The '{{' on line {open_line} opens a block that is never closed. Every '{{' needs a "
                    f"matching '}}'. Add '}}' where that block should end (probably after line {last}).",
                    [{"op": "insert_after", "line": last, "text": indent + "}"}])
        return (f"Line {L} opens a '(' that is never closed. Count your brackets: every '(' needs a ')'. "
                f"Add ')' where the expression ends.",
                [{"op": "replace", "line": L, "text": _insert_at(text, err.col, ")")}])

    if code == "S007":
        name = err.found.strip("'") if err.found else ""
        sugg = c.get("suggestion")
        valid = ", ".join(c.get("valid_types", []))
        if sugg:
            new = _replace_word(text, err.col, name, sugg)
            return (f"'{name}' on line {L} is not a MiniC type. The types are {valid}. "
                    f"You probably meant '{sugg}'.", [{"op": "replace", "line": L, "text": new}] if new else None)
        return f"'{name}' on line {L} is not a MiniC type. The types are {valid}.", None

    if code == "S001":
        hint = c.get("hint", "")
        if "==" in hint:
            new = text[:err.col - 1] + "==" + text[err.col:] if text[err.col - 1:err.col] == "=" else None
            return (f"On line {L} you wrote '=' inside a condition. A single '=' stores a value; to compare two "
                    f"values use '=='.", [{"op": "replace", "line": L, "text": new}] if new else None)
        if "no matching '{'" in err.message:
            return (f"Line {L} has a '}}' that doesn't close anything. Either an extra '}}' slipped in, or a '{{' "
                    f"is missing earlier. Check which block you meant to close.", None)
        if "'else' without" in err.message:
            return (f"The 'else' on line {L} has no 'if' directly before it. Usually a ';' after the if's "
                    f"closing ')' or a missing '{{ }}' broke the link. Make sure 'else' comes right after the "
                    f"if-block.", None)
        if "top level" in err.message:
            return (f"A function is being declared inside another block on line {L}. In MiniC functions must "
                    f"be written at the top level of the file, outside any '{{ }}'.", None)
        exp = err.expected or "something else"
        extra = f" Hint: {hint}." if hint else ""
        return (f"On line {L} the compiler expected {exp} but found {err.found}. Look at the code just before "
                f"that spot; something is missing or in the wrong order.{extra}", None)

    if code == "S004":
        prev = c.get("previous_token", "the previous token")
        hint = c.get("hint")
        extra = f" Note: {hint}." if hint else ""
        return (f"After {prev} on line {L} the compiler needed a value (a number, a variable, text in quotes, or "
                f"a calculation) but found {err.found}. Something is missing there.{extra}", None)

    if code == "S005":
        hint = c.get("hint")
        extra = f" {hint[0].upper() + hint[1:]}." if hint else ""
        return (f"Line {L} needs a variable name here, but found {err.found}. Names start with a letter or "
                f"'_' and can contain letters, digits and '_'.{extra}", None)

    if code == "S006":
        return (f"Line {L} tries to store a value into something that is not a variable. Only a plain variable "
                f"name can be on the left of '='. If you meant to compare, use '=='.", None)

    if code == "L001":
        ch = c.get("char", "?")
        hint = c.get("hint")
        if hint == '"':
            new = text.replace("“", '"').replace("”", '"').replace("‘", '"').replace(
                "’", '"').replace("'", '"')
            return (f"Line {L} uses the quote character {ch}, which MiniC doesn't understand (often pasted from a "
                    f"word processor, or a single quote). Use straight double quotes \" for text.",
                    [{"op": "replace", "line": L, "text": new}])
        if hint in ("&&", "||"):
            new = _replace_word(text, err.col, ch, hint)
            return (f"Line {L} has a single '{ch}'. MiniC's logical operators are written twice: '{hint}'.",
                    [{"op": "replace", "line": L, "text": new}] if new else None)
        if hint:
            return f"Line {L} contains '{ch}', and {hint}.", None
        return (f"Line {L} contains the character '{ch}', which is not part of MiniC. Remove it or replace it "
                f"with the operator you meant.", None)

    if code == "L002" and c.get("quote") == "'":
        return (f"The character on line {L} has an opening ' but no closing '. A char is one character between "
                f"single quotes, like 'a'. For text, use double quotes: \"hello\".", None)

    if code == "L004":
        lit = c.get("literal", "''")
        if c.get("empty"):
            return (f"Line {L} has '' with nothing inside. A char must hold exactly one character, like 'a' or ' '.",
                    None)
        new = text.replace(lit, '"' + lit[1:-1] + '"', 1)
        return (f"{lit} on line {L} uses single quotes around more than one character. In C, single quotes are for "
                f"ONE character (char), like 'a'. For text, use double quotes.",
                [{"op": "replace", "line": L, "text": new}])

    if code == "L005":
        word = c.get("directive", "")
        if word == "include":
            return (f"The #include on line {L} is not written correctly. It should look like #include <stdio.h> "
                    f"with the header name inside < >.", None)
        return (f"Line {L} starts with '#{word}'. MiniC only understands #include lines (no #define, #if or "
                f"macros). If you meant a comment, start the line with //.", None)

    if code == "L002":
        stripped = text.rstrip()
        new = stripped[:-1] + '";' if stripped.endswith(";") else stripped + '"'
        return (f"The text that starts on line {L} has an opening \" but no closing \". Text must start and end "
                f"on the same line. Add the closing quote.", [{"op": "replace", "line": L, "text": new}])

    if code == "L003":
        lit = c.get("literal", "")
        return (f"'{lit}' on line {L} mixes digits and letters. A number can only contain digits, and a "
                f"variable name cannot start with a digit. Rename it (e.g. 'n{lit}') or split it.", None)

    if code == "N001":
        name = c.get("name")
        sugg = c.get("suggestion")
        if sugg:
            new = _replace_word(text, err.col, name, sugg)
            return (f"'{name}' on line {L} hasn't been declared. You do have a variable called '{sugg}'; "
                    f"it looks like a typo.", [{"op": "replace", "line": L, "text": new}] if new else None)
        return (f"'{name}' on line {L} is used before it was created. Declare it first with a type, "
                f"for example: int {name} = 0;", None)

    if code == "N002":
        name = c.get("name")
        prev = c.get("previous_line")
        return (f"'{name}' is declared twice in the same block: first on line {prev}, again on line {L}. "
                f"If you only want to change its value, drop the type on line {L} (write {name} = ...). "
                f"Otherwise, use a different name.", None)

    if code == "N003" and c.get("suggestion_header") and c.get("suggestion"):
        name, sugg, h = c.get("name"), c.get("suggestion"), c.get("suggestion_header")
        new = _replace_word(text, err.col, name, sugg)
        return (f"There is no function called '{name}' (line {L}). Did you mean '{sugg}' from <{h}>? "
                f"It also needs #include <{h}> at the top.",
                ([{"op": "replace", "line": L, "text": new}]
                 + ([] if f"#include <{h}>" in source else [_include_edit(lines, h)])) if new else None)

    if code == "N003":
        name = c.get("name")
        sugg = c.get("suggestion")
        if sugg:
            new = _replace_word(text, err.col, name, sugg)
            return (f"There is no function called '{name}' (line {L}). Did you mean '{sugg}'?",
                    [{"op": "replace", "line": L, "text": new}] if new else None)
        return (f"Line {L} calls '{name}', but no function with that name exists. Define it at the top level "
                f"of the file, or check the spelling.", None)

    if code == "N004":
        name = c.get("name")
        return (f"'{name}' on line {L} is used the wrong way: functions must be called with brackets, like "
                f"{name}(...), and variables can't be called.", None)

    if code == "T001":
        var = c.get("variable")
        dt, vt = c.get("declared_type"), c.get("value_type")
        if c.get("narrowing"):
            if text.lstrip().startswith("int "):
                new = _replace_word(text, err.col, "int", "float")
                return (f"'{var}' is an int (whole numbers only), but line {L} gives it a decimal value. "
                        f"Declare it as float to keep the decimals.",
                        [{"op": "replace", "line": L, "text": new}] if new else None)
            return (f"'{var}' is an int, but line {L} stores a decimal value in it. Make '{var}' a float, or "
                    f"store a whole number.", None)
        edits = None
        if dt == "int" and vt == "string":
            m = re.search(r'"(-?\d+)"', text)
            if m:
                edits = [{"op": "replace", "line": L, "text": text[:m.start()] + m.group(1) + text[m.end():]}]
                return (f"'{var}' is an int, but line {L} gives it \"{m.group(1)}\" in quotes, which is text. "
                        f"Remove the quotes to make it a number.", edits)
        if text.lstrip().startswith(dt + " ") and vt in DEFAULTS:
            new = _replace_word(text, err.col, dt, vt)
            edits = [{"op": "replace", "line": L, "text": new}] if new else None
        return (f"'{var}' is declared as {_tw(dt)}, but line {L} gives it {_tw(vt)}. Use a value of the right "
                f"kind, or change the type of '{var}' to {vt}.", edits)

    if code == "T002":
        op = c.get("op")
        lt, rt = c.get("left_type"), c.get("right_type")
        hint = c.get("hint")
        if "operand_type" in c:
            return (f"The '{op}' on line {L} can't be used on {_tw(c['operand_type'])}.", None)
        if "string" in (lt, rt) and op == "+":
            return (f"Line {L} adds {_tw(lt)} and {_tw(rt)}. MiniC does not turn numbers into text "
                    f"automatically. Wrap the number in str(...), e.g. \"Total: \" + str(total).", None)
        extra = f" {hint[0].upper() + hint[1:]}." if hint else ""
        return f"On line {L}, '{op}' can't combine {_tw(lt)} with {_tw(rt)}.{extra}", None

    if code == "T003":
        t = c.get("actual_type")
        where = c.get("where")
        var = c.get("variable")
        edits = None
        if var and t in ("int", "float"):
            new = _replace_word(text, err.col, var, f"{var} != 0")
            edits = [{"op": "replace", "line": L, "text": new}] if new else None
        return (f"The condition of this '{where}' on line {L} is {_tw(t)}, but it must be true or false. "
                f"Compare it to something, e.g. {var or 'x'} > 0 or {var or 'x'} != 0.", edits)

    if code == "T004":
        f, rt, vt = c.get("function"), c.get("return_type"), c.get("value_type")
        if rt == "void":
            return (f"'{f}' is declared void, so it can't return a value (line {L}). Either remove the value "
                    f"after 'return', or change the function's return type.", None)
        return (f"'{f}' promises to return {_tw(rt)}, but line {L} returns {_tw(vt)}. Return a value of type "
                f"{rt}, or change the function's declared return type.", None)

    if code == "T005":
        f, rt = c.get("function"), c.get("return_type")
        end = L
        body_indent = "    "
        for i in range(end - 1, 0, -1):
            if lines[i - 1].strip():
                body_indent = re.match(r"\s*", lines[i - 1]).group(0) or "    "
                break
        return (f"'{f}' must return {_tw(rt)}, but it can reach its closing '}}' (line {end}) without "
                f"returning anything — for example when no 'if' branch runs. Add a return at the end.",
                [{"op": "insert_after", "line": end - 1, "text": f"{body_indent}return {DEFAULTS.get(rt, '0')};"}])

    if code == "T006":
        return (f"'void' means 'no value', so nothing on line {L} can be a void variable or parameter. "
                f"Use int, float, string or bool.", None)

    if code == "F001":
        f, ec, gc = c.get("function"), c.get("expected_count"), c.get("given_count")
        pt = ", ".join(c.get("param_types", []))
        return (f"'{f}' takes {ec} argument(s) ({pt}), but line {L} passes {gc}. Pass exactly {ec}.", None)

    if code == "F002":
        f, i, pt, at = c.get("function"), c.get("arg_index"), c.get("param_type"), c.get("arg_type")
        return (f"Argument {i} of '{f}' (line {L}) should be {_tw(pt)}, but you passed {_tw(at)}.", None)

    if code == "F003":
        return (f"Line {L} uses the result of a void function. A void function returns nothing, so there is no "
                f"value to print or calculate with.", None)

    if code == "F004":
        return (f"'return' on line {L} is outside every function. It only makes sense inside a function body.",
                None)

    if code == "N005":
        h, sugg = c.get("header"), c.get("suggestion")
        avail = ", ".join(f"<{x}>" for x in c.get("available", []))
        if sugg:
            new = text.replace(h, sugg, 1)
            return (f"There is no header called <{h}>. You probably meant <{sugg}>. MiniC has {avail}.",
                    [{"op": "replace", "line": L, "text": new}])
        return f"There is no header called <{h}>. MiniC has {avail}.", None

    if code == "N006":
        name, h = c.get("name"), c.get("header")
        return (f"'{name}' (line {L}) is part of C's library, but its header isn't included. Add "
                f"#include <{h}> at the top of the file so the compiler knows about it.",
                [_include_edit(lines, h)])

    if code == "S008":
        name = c.get("name", "the array")
        return (f"The size of array '{name}' on line {L} is missing or not valid. Give a positive whole number, "
                f"like int {name}[5];, or let the list set the size: int {name}[] = {{1, 2, 3}};", None)

    if code == "T007":
        hint = c.get("hint")
        extra = f" Tip: {hint}." if hint else ""
        return (f"Line {L} uses a whole array (or a string) in a way C doesn't allow. You can't assign, print or "
                f"compare a whole array at once; work with one element at a time, like a[i].{extra}", None)

    if code == "T008":
        return (f"The index inside [ ] on line {L} is {_tw(c.get('index_type'))}. Array positions must be whole "
                f"numbers (int), like a[0] or a[i].", None)

    if code == "T009":
        name, t = c.get("name"), c.get("actual_type")
        return (f"'{name}' on line {L} is {_tw(t)}, not an array, so you can't use [ ] on it. Only arrays (and "
                f"strings, for reading one character) can be indexed.", None)

    if code == "T010":
        name, k, size = c.get("name"), c.get("index"), c.get("size")
        return (f"'{name}' has {size} elements, so its positions are 0 to {size - 1}. Line {L} uses position {k}, "
                f"which doesn't exist. Remember: arrays start counting at 0, so the last one is {name}[{size - 1}].",
                None)

    if code == "T011":
        name, size, given = c.get("name"), c.get("size"), c.get("given")
        new = None
        m = re.search(re.escape(name) + r"\s*\[\s*" + str(size) + r"\s*\]", text)
        if m:
            new = text[:m.start()] + f"{name}[{given}]" + text[m.end():]
        return (f"'{name}' was declared with room for {size} values, but line {L} gives it {given}. Make the array "
                f"bigger ({name}[{given}]) or remove some values.",
                [{"op": "replace", "line": L, "text": new}] if new else None)

    if code == "F006":
        if "specs" in c:
            return (f"The printf on line {L} has {len(c['specs'])} placeholder(s) (like %d) but {c['given']} "
                    f"value(s) after the text. Each %d, %f, %s or %c needs exactly one value, in order.", None)
        conv, at = c.get("spec"), c.get("arg_type")
        if "supported" in c:
            return (f"%{conv} on line {L} is not a printf placeholder MiniC knows. Use %d (int), %f (float), "
                    f"%s (string), %c (char) or %% for a percent sign.", None)
        from ..library import SPEC_FOR_TYPE, format_specs
        want = SPEC_FOR_TYPE.get(at)
        fmt, k = c.get("format", ""), c.get("spec_index", 0)
        edits = None
        if want and c.get("fmt_line") == L:
            specs = format_specs(fmt)
            if k < len(specs):
                _, s0, e0 = specs[k]
                old_spec = fmt[s0:e0]
                new_fmt = fmt[:s0] + old_spec[:-1] + want + fmt[e0:]
                quoted_old = '"' + fmt.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t") + '"'
                quoted_new = '"' + new_fmt.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t") + '"'
                if quoted_old in text:
                    edits = [{"op": "replace", "line": L, "text": text.replace(quoted_old, quoted_new, 1)}]
        tip = f" Use %{want} for {_tw(at)}." if want else ""
        return (f"On line {L}, placeholder %{conv} doesn't match its value, which is {_tw(at)}.{tip} "
                f"(%d int, %f float, %s string, %c char.)", edits)

    if code == "F005":
        kw = c.get("keyword", "break")
        return f"'{kw}' on line {L} is not inside a loop. It can only be used in 'while' or 'for' loops.", None

    return err.message, None
