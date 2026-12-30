"""Who may connect, and who Home Assistant says is signed in."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import family_app
from family_app.server import create_app

GATEWAY = "172.30.32.2"
OTHER_CONTAINER = "172.30.33.5"
USER = {
    "X-Remote-User-Id": "abc123",
    "X-Remote-User-Name": "ada",
    "X-Remote-User-Display-Name": "Ada",
}


def make_client(tmp_path: Path, ip: str) -> TestClient:
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<p>page</p>", encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    return TestClient(create_app(static, data), client=(ip, 5000))


def test_gateway_request_returns_user(tmp_path):
    r = make_client(tmp_path, GATEWAY).get("/api/whoami", headers=USER)
    assert r.json()["user"] == {"id": "abc123", "username": "ada", "display_name": "Ada"}
    assert r.json()["version"] == family_app.__version__
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/", "/api/whoami"])
def test_other_callers_are_refused(tmp_path, path):
    forged = USER | {"X-Forwarded-For": GATEWAY}
    assert make_client(tmp_path, OTHER_CONTAINER).get(path, headers=forged).status_code == 403


def test_other_callers_cannot_open_a_websocket(tmp_path):
    client = make_client(tmp_path, OTHER_CONTAINER)
    with pytest.raises(WebSocketDisconnect) as refused, client.websocket_connect("/api/live"):
        pass
    # 1008 is "policy violation": refused by the gateway check, not by a missing route.
    assert refused.value.code == 1008


def test_missing_user_is_null(tmp_path):
    r = make_client(tmp_path, GATEWAY).get("/api/whoami")
    assert (r.status_code, r.json()["user"]) == (200, None)


def test_accented_name_is_decoded(tmp_path):
    headers = USER | {"X-Remote-User-Display-Name": "Zoë".encode()}
    r = make_client(tmp_path, GATEWAY).get("/api/whoami", headers=headers)
    assert r.json()["user"]["display_name"] == "Zoë"


def test_page_is_not_cached(tmp_path):
    r = make_client(tmp_path, GATEWAY).get("/")
    assert "<p>page</p>" in r.text
    assert r.headers["cache-control"] == "no-store"


def test_package_reads_no_environment():
    # No environment variable may loosen the gateway check.
    for source in Path(family_app.__file__).parent.glob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert "environ" not in text, source.name
        assert "getenv" not in text, source.name
