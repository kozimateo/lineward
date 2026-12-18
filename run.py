"""Lineward · corridor watch. Serves the console on http://127.0.0.1:8110 (loopback only)."""

import json
import os
import secrets
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
from lineward import pipeline  # noqa: E402

DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
JOBS = {}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/static", StaticFiles(directory="static"))


@app.middleware("http")
async def guard(request: Request, call_next):
    h = request.headers
    if h.get("sec-fetch-site") in {"cross-site", "same-site"} or (
        "origin" in h and h["origin"] != "http://" + h["host"]
    ):
        return PlainTextResponse("Only same-origin requests are accepted.", 403)
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
    )
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


class Run(BaseModel):
    geojson: dict
    buffer_m: int = 150
    before: tuple[str, str] | None = None
    after: tuple[str, str] | None = None
    max_cloud: int = 25
    scenes: int = 3
    min_area: int = 1500
    sensitivity: float = 1.0
    operator: str = ""
    asset: str = ""
    easement: str = ""
    contact: str = ""
    address: str = ""
    signatory: str = ""


def start(fn):
    jid = secrets.token_urlsafe(8)
    JOBS[jid] = {"state": "running", "log": [], "t": time.time()}

    def go():
        try:
            JOBS[jid]["result"] = fn(JOBS[jid]["log"].append)
            JOBS[jid]["state"] = "done"
        except Exception as e:
            JOBS[jid]["state"] = "error"
            JOBS[jid]["error"] = str(e)[:500]

    threading.Thread(target=go, daemon=True).start()
    return jid


@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "pages" / "index.html").read_text(encoding="utf-8")


@app.get("/api/sample")
def sample():
    return json.loads((ROOT / "samples" / "thessaloniki-ring.geojson").read_text())


@app.post("/api/run")
def run(r: Run):
    ctx = {
        k: getattr(r, k)
        for k in ("operator", "asset", "easement", "contact", "address", "signatory")
    }

    def job(log):
        res = pipeline.run(
            r.geojson,
            r.buffer_m,
            r.before,
            r.after,
            r.max_cloud,
            max(1, min(r.scenes, 5)),
            r.min_area,
            r.sensitivity,
            ctx,
            log,
        )
        (DATA / f"run-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(
            json.dumps(
                {k: v for k, v in res.items() if k not in ("base", "base_before", "overlay")}
            )
        )
        return res

    return {"job": start(job)}


@app.get("/api/job/{jid}")
def job(jid: str):
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404)
    return j


if __name__ == "__main__":
    print("Lineward → http://127.0.0.1:8110")
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(os.environ.get("LINEWARD_PORT", "8110")),
        log_level="warning",
    )
