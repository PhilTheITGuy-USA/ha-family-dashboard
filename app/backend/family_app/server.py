"""Builds the web application: the JSON API and the built frontend files."""

from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from . import __version__
from .identity import GATEWAY_IP, GatewayOnly, read_user


def create_app(static_dir: Path, data_dir: Path, allowed_ip: str = GATEWAY_IP) -> FastAPI:
    """Create the app.

    `allowed_ip` exists for the local development stand-in and the tests. `main.py`, the only
    entry point in the add-on, does not set it and offers no way to change it.
    """
    # The interactive API pages are off: they load scripts from the internet.
    app = FastAPI(title="Family", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.data_dir = data_dir

    @app.middleware("http")
    async def never_cache_page_or_api(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Make devices load the new page after an update. Files in assets/ have unique names."""
        response = await call_next(request)
        if not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # Added last, so it runs before everything else.
    app.add_middleware(GatewayOnly, allowed_ip=allowed_ip)

    @app.get("/api/whoami")
    async def whoami(request: Request) -> dict[str, Any]:
        user = read_user(request.headers)
        return {"user": asdict(user) if user else None, "version": __version__}

    # Mounted last, so it does not hide the API routes.
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
    return app
