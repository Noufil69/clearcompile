"""HTTP API tests (LLM disabled)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from server.app import app
    return TestClient(app)


def test_health(client):
    r = client.get("/api/health").json()
    assert r["ok"] and r["llm_enabled"] is False


def test_index_and_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200 and "ClearCompile" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_compile_with_error(client):
    r = client.post("/api/compile", json={"source": "int age = 20\nprint(age);"}).json()
    assert not r["ok"] and r["errors"][0]["code"] == "S002"
    item = r["items"][0]
    assert item["explained_by"] == "builtin" and item["fix"]["verification"]["ok"]


def test_compile_and_run(client):
    r = client.post("/api/compile", json={"source": 'print("hi " + str(2));'}).json()
    assert r["ok"] and r["run"]["output"] == ["hi 2"]


def test_size_limit(client):
    r = client.post("/api/compile", json={"source": "print(1);\n" * 1000})
    assert r.status_code == 413


def test_examples_all_behave(client):
    for ex in client.get("/api/examples").json():
        r = client.post("/api/compile", json={"source": ex["source"]}).json()
        assert r["ok"] == ex["id"].startswith("valid"), ex["id"]


def test_fix_all(client):
    r = client.post("/api/fix-all", json={"source": "int a = 1\nprint(a)"}).json()
    assert r["applied"] == 2 and r["remaining_errors"] == 0
