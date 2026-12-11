"""The 100-program corpus must keep meeting the proposal targets."""
import json
from pathlib import Path

import pytest

from clearcompile import compile_source

CORPUS = Path(__file__).resolve().parent.parent / "corpus"
MANIFEST = json.loads((CORPUS / "faulty" / "manifest.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", sorted((CORPUS / "valid").glob("*.mc")), ids=lambda p: p.name)
def test_valid(path):
    r = compile_source(path.read_text(encoding="utf-8"))
    assert r.ok, [e.standard() for e in r.errors]


@pytest.mark.parametrize("name", sorted(MANIFEST), ids=str)
def test_faulty(name):
    exp = MANIFEST[name]
    r = compile_source((CORPUS / "faulty" / name).read_text(encoding="utf-8"))
    assert r.errors, "no error reported"
    e = r.errors[0]
    assert (e.error_class, e.line) == (exp["class"], exp["line"]), e.standard()
