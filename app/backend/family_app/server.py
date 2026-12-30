"""Builds the web application: the JSON API and the built frontend files."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

import httpx2
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from . import __version__
from .google import GoogleSignIn, SignInError
from .identity import GATEWAY_IP, GatewayOnly, HaUser, read_user


class PastedAddress(BaseModel):
    url: str


def known_user(request: Request) -> HaUser:
    """Refuse a request when Home Assistant did not say who it is from."""
    user = read_user(request.headers)
    if user is None:
        raise HTTPException(403)
    return user


def read_options(data_dir: Path) -> dict[str, Any]:
    """The app's settings from its Configuration tab. The Supervisor writes this file."""
    try:
        return json.loads((data_dir / "options.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def create_app(
    static_dir: Path,
    data_dir: Path,
    allowed_ip: str = GATEWAY_IP,
    google_http: httpx2.AsyncClient | None = None,
) -> FastAPI:
    """Create the app.

    `allowed_ip` exists for the local development stand-in and the tests. `main.py`, the only
    entry point in the add-on, does not set it and offers no way to change it. `google_http` lets
    the tests stand in for Google.
    """
    # The interactive API pages are off: they load scripts from the internet.
    app = FastAPI(title="Family", docs_url=None, redoc_url=None, openapi_url=None)

    options = read_options(data_dir)
    google = GoogleSignIn(
        client_id=options.get("google_client_id", "").strip(),
        client_secret=options.get("google_client_secret", "").strip(),
        data_dir=data_dir,
        http=google_http or httpx2.AsyncClient(timeout=10),
    )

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

    @app.exception_handler(SignInError)
    async def show_sign_in_error(_request: Request, error: SignInError) -> JSONResponse:
        return JSONResponse({"message": str(error)}, status_code=400)

    @app.get("/api/google/status")
    async def google_status() -> dict[str, bool]:
        return {"configured": google.configured, "connected": google.connected()}

    @app.post("/api/google/start")
    async def google_start(user: Annotated[HaUser, Depends(known_user)]) -> dict[str, str]:
        return {"url": google.start(user.id)}

    @app.post("/api/google/finish")
    async def google_finish(
        pasted: PastedAddress, user: Annotated[HaUser, Depends(known_user)]
    ) -> dict[str, Any]:
        await google.finish(user.id, pasted.url)
        return {}

    @app.get("/api/google/check")
    async def google_check() -> dict[str, int]:
        return {"calendars": await google.calendar_count()}

    # Mounted last, so it does not hide the API routes.
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
    return app
