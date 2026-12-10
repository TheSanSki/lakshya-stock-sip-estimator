"""Lakshya web app: read-only FastAPI serving static pages and a JSON API (section 9)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import routes_digest, routes_lab, routes_market, routes_planner
from lakshya import store
from lakshya.config import DISCLAIMER, get_settings

STATIC = Path(__file__).parent / "static"
PAGES = {
    "/": "index.html",
    "/plan": "plan.html",
    "/calibration": "calibration.html",
    "/digest": "digest.html",
    "/lab": "lab.html",
    "/about": "about.html",
}
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)

app = FastAPI(title="Lakshya", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    path = request.url.path
    if path.startswith("/static/vendor/"):
        response.headers["Cache-Control"] = "public, max-age=604800"
    elif not path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"  # revalidate (ETag) so a deploy is picked up at once
    else:
        response.headers["Cache-Control"] = "no-store"
    return response


def _page(name: str):
    async def handler() -> FileResponse:
        return FileResponse(STATIC / name, media_type="text/html")

    return handler


for route, filename in PAGES.items():
    app.add_api_route(route, _page(filename), methods=["GET", "HEAD"], include_in_schema=False)

app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(routes_planner.router)
app.include_router(routes_digest.router)
app.include_router(routes_lab.router)
app.include_router(routes_market.router)


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.get("/api/status")
def status() -> JSONResponse:
    s = get_settings()
    data = store.read_status(s.store_dir)
    data["mode"] = s.mode
    data["disclaimer"] = DISCLAIMER
    return JSONResponse(data)
