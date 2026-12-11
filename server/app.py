"""ClearCompile web server (FastAPI).

Run locally:   uvicorn server.app:app --reload
Environment:   see .env.example
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from clearcompile import __version__, compile_source
from clearcompile.examples import EXAMPLES
from clearcompile.explain import explain_program
from clearcompile.explain import llm
from clearcompile.explain.pipeline import fix_all
from clearcompile.interpreter import run_program

STATIC = Path(__file__).parent / "static"
MAX_SOURCE_CHARS = int(os.environ.get("MAX_SOURCE_CHARS", "6000"))
MAX_SOURCE_LINES = int(os.environ.get("MAX_SOURCE_LINES", "250"))
LLM_PER_IP_PER_HOUR = int(os.environ.get("LLM_PER_IP_PER_HOUR", "30"))
LLM_DAILY_CAP = int(os.environ.get("LLM_DAILY_CAP", "400"))
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]

app = FastAPI(title="ClearCompile", version=__version__, docs_url="/api/docs", redoc_url=None)

if ALLOWED_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                       allow_headers=["content-type"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'")
    return resp


# ---------- LLM budget: per-IP sliding window + global daily cap ----------
class Budget:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.per_ip: dict[str, deque] = defaultdict(deque)
        self.day = time.strftime("%Y-%m-%d")
        self.day_count = 0

    def take(self, ip: str, n: int) -> Optional[str]:
        now = time.time()
        with self.lock:
            today = time.strftime("%Y-%m-%d")
            if today != self.day:
                self.day, self.day_count = today, 0
            if self.day_count + n > LLM_DAILY_CAP:
                return "daily AI budget used up; showing built-in explanations"
            q = self.per_ip[ip]
            while q and now - q[0] > 3600:
                q.popleft()
            if len(q) + n > LLM_PER_IP_PER_HOUR:
                return "hourly AI limit reached for your connection; showing built-in explanations"
            for _ in range(n):
                q.append(now)
            self.day_count += n
            return None


budget = Budget()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ---------- API ----------
class CompileRequest(BaseModel):
    source: str = Field(..., max_length=50_000)
    use_llm: bool = True
    run: bool = True


class SourceRequest(BaseModel):
    source: str = Field(..., max_length=50_000)


def too_big(source: str) -> Optional[JSONResponse]:
    if len(source) > MAX_SOURCE_CHARS or source.count("\n") + 1 > MAX_SOURCE_LINES:
        return JSONResponse({"detail": f"program too long (limit {MAX_SOURCE_CHARS} characters / "
                                       f"{MAX_SOURCE_LINES} lines)"}, status_code=413)
    return None


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__, "llm_enabled": llm.is_configured(),
            "model": os.environ.get("CLEARCOMPILE_MODEL", llm.DEFAULT_MODEL) if llm.is_configured() else None}


@app.get("/api/examples")
def examples():
    return EXAMPLES


@app.post("/api/compile")
def compile_endpoint(req: CompileRequest, request: Request):
    if (r := too_big(req.source)):
        return r
    started = time.perf_counter()
    first = compile_source(req.source)
    use_llm = req.use_llm and llm.is_configured()
    note = None
    if use_llm and first.errors:
        # worst case: up to 2 calls per explained error
        note = budget.take(client_ip(request), min(len(first.errors), 5))
        if note:
            use_llm = False
    result = explain_program(req.source, use_llm=use_llm)
    comp = result["compile"]
    body = comp.to_dict()
    body["items"] = result["items"]
    body["llm_used"] = use_llm
    body["llm_available"] = llm.is_configured()
    body["note"] = note
    if comp.ok and req.run:
        body["run"] = run_program(comp.ast)
    body["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
    return body


@app.post("/api/run")
def run_endpoint(req: SourceRequest):
    if (r := too_big(req.source)):
        return r
    comp = compile_source(req.source)
    if not comp.ok:
        return {"ok": False, "detail": "program has compile errors"}
    return run_program(comp.ast)


@app.post("/api/fix-all")
def fix_all_endpoint(req: SourceRequest):
    if (r := too_big(req.source)):
        return r
    fixed, applied = fix_all(req.source)
    remaining = compile_source(fixed)
    return {"source": fixed, "applied": applied, "remaining_errors": len(remaining.errors)}


# ---------- static frontend ----------
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/favicon.svg")
def favicon():
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")
