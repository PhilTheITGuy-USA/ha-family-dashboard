"""Local stand-in for Home Assistant's Ingress. For development only; never in the add-on.

It runs the real app, but signs in a fictional user, and it can imitate an expired session. The
add-on image is built without this folder, and the app itself has no setting that does the same.

    uv run --directory app/backend python ../dev/ingress_stub.py --user Ada

Then open http://127.0.0.1:8100/api/hassio_ingress/stub/
"""

import argparse
import sys
import tempfile
import time
from pathlib import Path

import uvicorn
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.types import Receive, Scope, Send

APP_FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_FOLDER / "backend"))

from family_app.server import create_app  # noqa: E402 (needs the path above)

LOCALHOST = "127.0.0.1"
# Like the real Ingress, the app is not at "/", so an absolute URL breaks here too.
PREFIX = "/api/hassio_ingress/stub"


class IngressStub:
    """Adds the user headers and removes the prefix, as the Supervisor does."""

    def __init__(self, app, user: str) -> None:
        self.app = app
        self.user = user
        self.expired_until = 0.0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        if path == "/stub/expire":
            seconds = float(Request(scope).query_params.get("seconds", "30"))
            self.expired_until = time.monotonic() + seconds
            await PlainTextResponse(f"Expired for {seconds:g} s")(scope, receive, send)
        elif not path.startswith(f"{PREFIX}/"):
            await PlainTextResponse("Outside Ingress", status_code=404)(scope, receive, send)
        elif time.monotonic() < self.expired_until:
            await PlainTextResponse("401: Unauthorized", status_code=401)(scope, receive, send)
        else:
            await self.app(self._forwarded(scope), receive, send)

    def _forwarded(self, scope: Scope) -> Scope:
        path = scope["path"].removeprefix(PREFIX)
        user_headers = [
            (b"x-remote-user-id", b"stub-user"),
            (b"x-remote-user-name", self.user.lower().encode()),
            (b"x-remote-user-display-name", self.user.encode()),
        ]
        headers = [h for h in scope["headers"] if not h[0].startswith(b"x-remote-user-")]
        return scope | {
            "path": path,
            "raw_path": path.encode(),
            "headers": headers + user_headers,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--user", default="Ada", help="display name of the fictional user")
    parser.add_argument("--port", type=int, default=8100)
    args = parser.parse_args()

    data_dir = Path(tempfile.gettempdir()) / "family-app-dev"
    data_dir.mkdir(exist_ok=True)
    app = create_app(APP_FOLDER / "frontend" / "dist", data_dir, allowed_ip=LOCALHOST)
    uvicorn.run(IngressStub(app, args.user), host=LOCALHOST, port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
