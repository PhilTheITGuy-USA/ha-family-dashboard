"""Who may connect, and who Home Assistant says is signed in.

Home Assistant signs people in. Its Supervisor forwards each request to this app and names the
person in request headers. Those headers can be trusted only because `GatewayOnly` refuses every
other caller.
"""

from dataclasses import dataclass

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# The Supervisor's fixed address on Home Assistant's internal network.
GATEWAY_IP = "172.30.32.2"

# WebSocket close code for "policy violation".
WS_POLICY_VIOLATION = 1008


@dataclass(frozen=True)
class HaUser:
    """The Home Assistant account behind a request."""

    id: str
    username: str | None
    display_name: str | None


def _text(value: str | None) -> str | None:
    """Undo Starlette's Latin-1 decoding: the Supervisor sends names as UTF-8."""
    if value is None:
        return None
    try:
        return value.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return value


def read_user(headers: Headers) -> HaUser | None:
    """Return the signed-in user, or None if Home Assistant did not say who it is."""
    user_id = headers.get("X-Remote-User-Id")
    if not user_id:
        return None
    return HaUser(
        id=user_id,
        username=_text(headers.get("X-Remote-User-Name")),
        display_name=_text(headers.get("X-Remote-User-Display-Name")),
    )


class GatewayOnly:
    """Refuse every connection that does not come from `allowed_ip`.

    It checks the real network peer and never a forwarded header, which any caller can forge.
    """

    def __init__(self, app: ASGIApp, allowed_ip: str) -> None:
        self.app = app
        self.allowed_ip = allowed_ip

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # "lifespan" is the server starting and stopping, not a caller.
        if scope["type"] == "lifespan" or self._is_allowed(scope):
            await self.app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": WS_POLICY_VIOLATION})
        else:
            await PlainTextResponse("Forbidden", status_code=403)(scope, receive, send)

    def _is_allowed(self, scope: Scope) -> bool:
        client = scope.get("client")
        return client is not None and client[0] == self.allowed_ip
