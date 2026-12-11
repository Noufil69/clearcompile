"""Fix verification, retry/fallback logic and grounding checks (no network: the LLM is faked)."""
import pytest

from clearcompile import compile_source
from clearcompile.explain import explain_program, fix_all, verify_fix
from clearcompile.explain import llm
from clearcompile.explain.pipeline import _cache, check_grounding

SLIDE = "int age = 20\nprint(age);"


@pytest.fixture(autouse=True)
def clear_cache():
    _cache.clear()


def verdict(src, edits, i=0):
    before = compile_source(src)
    return verify_fix(src, before, before.errors[i], edits)


# ---------- verifier ----------
def test_good_fix_accepted():
    v = verdict(SLIDE, [{"op": "replace", "line": 1, "text": "int age = 20;"}])
    assert v.ok and v.reason == "recompiled with 0 errors"


def test_slide_bad_suggestion_rejected():
    # The LLM "fixes" the missing ';' but turns the number into text.
    v = verdict(SLIDE, [{"op": "replace", "line": 1, "text": 'int age = "20";'}])
    assert not v.ok and "T001" not in v.reason and "causes" in v.reason


def test_fix_that_deletes_code_rejected():
    src = "int count = 1;\nprint(cuont);"
    v = verdict(src, [{"op": "replace", "line": 2, "text": "// removed"}])
    assert not v.ok


def test_fix_outside_window_rejected():
    src = "int a = 1;\nint b = 2;\nint c = 3;\nint d = 4;\nint e = 5;\nint f = 6;\nprint(zz);"
    v = verdict(src, [{"op": "replace", "line": 1, "text": "int zz = 1;"}])
    assert not v.ok and "window" in v.reason


def test_fix_that_does_not_resolve_rejected():
    v = verdict(SLIDE, [{"op": "replace", "line": 2, "text": "print(age );"}])
    assert not v.ok


def test_malformed_edits_rejected():
    for edits in [[], None, "x", [{"line": 1}], [{"op": "delete", "line": 1, "text": "x"}],
                  [{"op": "replace", "line": 99, "text": "x"}]] + [[{"op": "replace", "line": 1, "text": "int age = 20;"}] * 4]:
        assert not verdict(SLIDE, edits).ok


def test_fixing_syntax_may_reveal_hidden_semantic_errors():
    src = "int a = 1\nprint(zz);"
    v = verdict(src, [{"op": "replace", "line": 1, "text": "int a = 1;"}])
    assert v.ok and v.revealed == 1


def test_insert_after_for_missing_brace():
    src = "int f(int a) {\n  return a;\n"
    v = verdict(src, [{"op": "insert_after", "line": 2, "text": "}"}])
    assert v.ok


# ---------- grounding ----------
def test_grounding_rejects_wrong_line():
    err = compile_source(SLIDE).errors[0]
    assert check_grounding("Line 1 needs a semicolon.", err) is None
    assert check_grounding("Line 7 needs a semicolon.", err) is not None


# ---------- pipeline with a fake LLM ----------
def fake(replies):
    calls = []

    def fn(err, source, retry_reason=None, previous=None):
        calls.append(retry_reason)
        r = replies[min(len(calls) - 1, len(replies) - 1)]
        if isinstance(r, Exception):
            raise r
        return r, {"model": "fake"}
    fn.calls = calls
    return fn


def test_llm_answer_accepted_when_verified():
    fn = fake([{"explanation": "Line 1 needs a ';' at the end.",
                "edits": [{"op": "replace", "line": 1, "text": "int age = 20;"}]}])
    item = explain_program(SLIDE, llm_fn=fn)["items"][0]
    assert item["explained_by"] == "llm" and item["fix"]["verification"]["ok"]


def test_llm_retry_after_rejection_then_success():
    bad = {"explanation": "Line 1 is wrong.", "edits": [{"op": "replace", "line": 1, "text": 'int age = "20";'}]}
    good = {"explanation": "Line 1 needs a ';'.", "edits": [{"op": "replace", "line": 1, "text": "int age = 20;"}]}
    fn = fake([bad, good])
    item = explain_program(SLIDE, llm_fn=fn)["items"][0]
    assert item["explained_by"] == "llm"
    assert fn.calls[0] is None and fn.calls[1]          # second call got the rejection reason
    assert [a["accepted"] for a in item["attempts"]] == [False, True]


def test_llm_wrong_twice_falls_back_to_builtin():
    bad = {"explanation": "Line 1 is wrong.", "edits": [{"op": "replace", "line": 1, "text": 'int age = "20";'}]}
    item = explain_program(SLIDE, llm_fn=fake([bad, bad]))["items"][0]
    assert item["explained_by"] == "builtin"
    assert item["fix"]["fixed_source"].startswith("int age = 20;")   # built-in fix, still verified


def test_llm_outage_falls_back():
    item = explain_program(SLIDE, llm_fn=fake([llm.LLMUnavailable("timeout")]))["items"][0]
    assert item["explained_by"] == "builtin" and item["llm_error"] == "timeout"


def test_explanation_only_answer_is_allowed():
    src = "int a = 1;\nint a = 2;"
    fn = fake([{"explanation": "You declared 'a' twice, on line 1 and line 2.", "edits": []}])
    item = explain_program(src, llm_fn=fn)["items"][0]
    assert item["explained_by"] == "llm" and item["fix"] is None


def test_results_are_cached():
    fn = fake([{"explanation": "Line 1 needs ';'.", "edits": [{"op": "replace", "line": 1, "text": "int age = 20;"}]}])
    explain_program(SLIDE, llm_fn=fn)
    again = explain_program(SLIDE, llm_fn=fn)["items"][0]
    assert again["cached"] and len(fn.calls) == 1


def test_parse_reply_tolerates_fences():
    r = llm.parse_reply('```json\n{"explanation": "x", "edits": []}\n```')
    assert r == {"explanation": "x", "edits": []}


def test_fix_all_repairs_multi_error_program():
    src = "integer width = 4;\nint height = 3\nint area = width * height;\nprint(area);"
    fixed, applied = fix_all(src)
    assert applied == 2 and compile_source(fixed).ok
