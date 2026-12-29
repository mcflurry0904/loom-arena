"""FastAPI serves the checked-in Vite output. No runtime JS toolchain."""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, Response

DIST = Path(__file__).parent / "web_dist"
MARKER = '<meta name="application-name" content="Loom Arena">'
POLICY = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


def is_console(html: str) -> bool:
    return MARKER in html or "/console/arena.js" in html


def page(entry: str) -> Response:
    path = DIST / entry
    if path.is_file():
        return FileResponse(path, headers=POLICY)
    return HTMLResponse(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        f"{MARKER}<title>请构建考场前端</title><h1>考场前端尚未构建</h1>"
        "<p>请在仓库的 <code>frontend/</code> 目录依次执行 "
        "<code>npm ci</code> 和 <code>npm run build</code>，完成后刷新此页面。</p></html>",
        status_code=503,
        headers=POLICY,
    )


def install_assets(app: FastAPI) -> None:
    @app.get("/assets/{name}")
    def asset(name: str) -> Response:
        # Vite writes flat, content-hashed files. Only this directory is public.
        path = DIST / "assets" / name
        if (
            not name.replace("-", "").replace("_", "").replace(".", "").isalnum()
            or not path.is_file()
        ):
            return Response(status_code=404)
        return FileResponse(path, headers={"Cache-Control": "public,max-age=31536000,immutable"})

    @app.get("/mark.svg")
    @app.get("/console/mark.svg")
    def mark() -> Response:
        return page("mark.svg")

    @app.get("/cloth/layout.json")
    def layout() -> Response:
        return page("cloth/layout.json")

    @app.get("/sdk/arena-bridge.js")
    @app.get("/cloth/arena-bridge.js")
    def sdk() -> Response:
        return page("sdk/arena-bridge.js")

    @app.get("/mobile-assets/channel.js")
    def channel() -> Response:
        # Preserve the original module address for clients embedding this channel.
        manifest = DIST / "manifest.json"
        if not manifest.is_file():
            return Response(status_code=503)
        target = json.loads(manifest.read_text(encoding="utf8"))["src/mobile/channel.ts"]["file"]
        return page(target)
