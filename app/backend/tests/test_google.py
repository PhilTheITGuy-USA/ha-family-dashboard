"""Google sign-in by pasted address. Google itself is faked; every name and token is made up."""

import asyncio
import base64
import hashlib
import json
import logging
import sys
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient

from family_app.google import GoogleSignIn, SignInError
from family_app.server import create_app

GATEWAY = "172.30.32.2"
USER = {"X-Remote-User-Id": "ada-id"}
NOT_THE_ADDRESS = (
    "That is not the address from the Google page. Copy the whole address and try again."
)
EXPIRED = "That sign-in has expired. Tap Connect Google to start again."
ENDED = "Google access has ended. Connect Google again."
UNREACHABLE = "Google cannot be reached right now. Try again."


class FakeGoogle:
    """Answers like Google's token and calendar list addresses, and records what was sent."""

    def __init__(self) -> None:
        self.token_status = 200
        self.token_answer = {"access_token": "access-1", "refresh_token": "refresh-1"}
        self.pages = [{"items": [{}, {}], "nextPageToken": "page-2"}, {"items": [{}]}]
        self.calendar_status = 200
        self.down = False
        self.forms: list[dict[str, str]] = []
        self.http = httpx2.AsyncClient(transport=httpx2.MockTransport(self.answer))

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            raise httpx2.ConnectError("no network")
        if str(request.url) == "https://oauth2.googleapis.com/token":
            self.forms.append(dict(parse_qsl(request.content.decode())))
            return httpx2.Response(self.token_status, json=self.token_answer)
        assert request.url.host == "www.googleapis.com"
        assert request.url.path == "/calendar/v3/users/me/calendarList"
        assert request.headers["Authorization"] == "Bearer access-1"
        page = 1 if request.url.params.get("pageToken") == "page-2" else 0
        return httpx2.Response(self.calendar_status, json=self.pages[page])


class Clock:
    time = 1000.0

    def __call__(self) -> float:
        return self.time


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def sign_in(tmp_path, google, clock) -> GoogleSignIn:
    return GoogleSignIn("client-1", "secret-1", tmp_path, google.http, clock)


def query(url: str) -> dict[str, str]:
    return {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}


def landing(start_url: str, **answer: str) -> str:
    """The address the browser ends on after the Google page."""
    answer = answer or {"code": "code-1"}
    return "http://127.0.0.1:8765/?" + urlencode({"state": query(start_url)["state"]} | answer)


def finish(sign_in: GoogleSignIn, pasted: str, user: str = "ada-id") -> None:
    asyncio.run(sign_in.finish(user, pasted))


def refused(sign_in: GoogleSignIn, pasted: str, user: str = "ada-id") -> str:
    with pytest.raises(SignInError) as error:
        finish(sign_in, pasted, user)
    return str(error.value)


def count_refused(sign_in: GoogleSignIn) -> str:
    with pytest.raises(SignInError) as error:
        asyncio.run(sign_in.calendar_count())
    return str(error.value)


def test_start_url(sign_in):
    url = sign_in.start("ada-id")
    sent = query(url)
    assert urlsplit(url).hostname == "accounts.google.com"
    assert len(sent.pop("state")) >= 32
    assert sent.pop("code_challenge")
    assert sent == {
        "client_id": "client-1",
        "redirect_uri": "http://127.0.0.1:8765/",
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar.readonly",
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge_method": "S256",
    }


def test_finish_saves_refresh_token(sign_in, google, tmp_path):
    assert not sign_in.connected()
    url = sign_in.start("ada-id")
    finish(sign_in, f"  {landing(url)}\n")

    form = google.forms[0]
    digest = hashlib.sha256(form.pop("code_verifier").encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == query(url)["code_challenge"]
    assert form == {
        "client_id": "client-1",
        "client_secret": "secret-1",
        "code": "code-1",
        "grant_type": "authorization_code",
        "redirect_uri": "http://127.0.0.1:8765/",
    }
    assert sign_in.connected()
    assert GoogleSignIn("client-1", "secret-1", tmp_path, google.http).connected()


def test_address_copied_without_http_is_accepted(sign_in):
    # Some phone browsers leave out the "http://" when copying.
    finish(sign_in, landing(sign_in.start("ada-id")).removeprefix("http://"))
    assert sign_in.connected()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such file modes")
def test_token_file_is_private(sign_in, tmp_path):
    finish(sign_in, landing(sign_in.start("ada-id")))
    files = [f for f in tmp_path.iterdir() if f.is_file()]
    assert [f.stat().st_mode & 0o777 for f in files] == [0o600]


@pytest.mark.parametrize(
    "pasted", ["hello", "", "http://[", "http://127.0.0.1:8765/?state=x", "http://x/?code=1"]
)
def test_wrong_address(sign_in, pasted):
    assert refused(sign_in, pasted) == NOT_THE_ADDRESS
    assert not sign_in.connected()


def test_unknown_state(sign_in):
    assert refused(sign_in, "http://127.0.0.1:8765/?state=x&code=code-1") == EXPIRED
    assert not sign_in.connected()


def test_address_works_only_once(sign_in, google):
    pasted = landing(sign_in.start("ada-id"))
    finish(sign_in, pasted)
    assert refused(sign_in, pasted) == EXPIRED
    assert len(google.forms) == 1


def test_another_users_address(sign_in, google):
    pasted = landing(sign_in.start("ada-id"))
    assert refused(sign_in, pasted, user="ben-id") == EXPIRED
    assert not google.forms
    # Ben's mistake does not use up Ada's sign-in.
    finish(sign_in, pasted)
    assert sign_in.connected()


def test_ten_minute_limit(sign_in, clock):
    in_time, late = landing(sign_in.start("ada-id")), landing(sign_in.start("ada-id"))
    clock.time += 600
    finish(sign_in, in_time)
    clock.time += 1
    assert refused(sign_in, late) == EXPIRED


def test_cancelled_at_google(sign_in):
    pasted = landing(sign_in.start("ada-id"), error="access_denied")
    assert refused(sign_in, pasted) == "Google access was not allowed."
    assert not sign_in.connected()


def test_no_lasting_access(sign_in, google):
    del google.token_answer["refresh_token"]
    message = refused(sign_in, landing(sign_in.start("ada-id")))
    assert message == "Google did not give lasting access. Start again and allow access."
    assert not sign_in.connected()


def test_code_refused_by_google(sign_in, google):
    google.token_status, google.token_answer = 400, {"error": "invalid_grant"}
    assert refused(sign_in, landing(sign_in.start("ada-id"))) == EXPIRED


def test_wrong_client_secret(sign_in, google):
    google.token_status, google.token_answer = 401, {"error": "invalid_client"}
    message = refused(sign_in, landing(sign_in.start("ada-id")))
    assert message == "Google refused the request (invalid_client). Check the app's configuration."


def test_same_address_works_after_google_was_unreachable(sign_in, google):
    pasted = landing(sign_in.start("ada-id"))
    google.down = True
    assert refused(sign_in, pasted) == UNREACHABLE
    google.down = False
    finish(sign_in, pasted)
    assert sign_in.connected()


def test_calendar_count_adds_up_all_pages(sign_in, google):
    finish(sign_in, landing(sign_in.start("ada-id")))
    assert asyncio.run(sign_in.calendar_count()) == 3
    assert google.forms[-1] == {
        "client_id": "client-1",
        "client_secret": "secret-1",
        "refresh_token": "refresh-1",
        "grant_type": "refresh_token",
    }


def test_calendar_count_when_not_connected(sign_in):
    assert count_refused(sign_in) == "Connect Google first."


def test_revoked_access(sign_in, google):
    finish(sign_in, landing(sign_in.start("ada-id")))
    google.token_status, google.token_answer = 400, {"error": "invalid_grant"}
    assert count_refused(sign_in) == ENDED
    assert not sign_in.connected()


def test_google_unreachable(sign_in, google):
    finish(sign_in, landing(sign_in.start("ada-id")))
    google.down = True
    assert count_refused(sign_in) == UNREACHABLE
    google.down, google.token_status = False, 503
    assert count_refused(sign_in) == UNREACHABLE
    assert sign_in.connected()


def test_calendar_api_not_enabled(sign_in, google):
    finish(sign_in, landing(sign_in.start("ada-id")))
    google.calendar_status = 403
    assert count_refused(sign_in) == (
        "Google did not allow reading the calendars. "
        "Check that the Google Calendar API is turned on."
    )
    assert sign_in.connected()


def test_secrets_not_logged(sign_in, google, caplog):
    caplog.set_level(logging.DEBUG)
    finish(sign_in, landing(sign_in.start("ada-id")))
    asyncio.run(sign_in.calendar_count())
    # Not even the addresses: the HTTP client logs them in full at INFO.
    assert "googleapis" not in caplog.text
    for secret in ("code-1", "access-1", "refresh-1", "secret-1"):
        assert secret not in caplog.text


# The same through the web API.


@pytest.fixture
def make_client(tmp_path, google):
    def make(options: dict[str, str] | None = None) -> TestClient:
        if options is not None:
            (tmp_path / "options.json").write_text(json.dumps(options), encoding="utf-8")
        app = create_app(tmp_path, tmp_path, google_http=google.http)
        return TestClient(app, client=(GATEWAY, 5000))

    return make


OPTIONS = {"google_client_id": " client-1 ", "google_client_secret": "secret-1"}


@pytest.mark.parametrize("options", [None, {}, OPTIONS | {"google_client_secret": ""}])
def test_not_configured(make_client, options):
    client = make_client(options)
    status = client.get("/api/google/status", headers=USER).json()
    assert status == {"configured": False, "connected": False}
    r = client.post("/api/google/start", headers=USER)
    assert r.status_code == 400
    assert r.json() == {"message": "Add the Google client in the app's configuration."}


def test_sign_in_through_the_api(make_client):
    client = make_client(OPTIONS)
    url = client.post("/api/google/start", headers=USER).json()["url"]
    assert query(url)["client_id"] == "client-1"
    r = client.post("/api/google/finish", headers=USER, json={"url": landing(url)})
    assert r.status_code == 200
    status = client.get("/api/google/status", headers=USER).json()
    assert status == {"configured": True, "connected": True}
    # Only the count leaves the server.
    assert client.get("/api/google/check", headers=USER).json() == {"calendars": 3}


def test_api_error_has_a_message(make_client):
    r = make_client(OPTIONS).post("/api/google/finish", headers=USER, json={"url": "hello"})
    assert (r.status_code, r.json()) == (400, {"message": NOT_THE_ADDRESS})


@pytest.mark.parametrize(("path", "body"), [("start", None), ("finish", {"url": "hello"})])
def test_unknown_user_cannot_connect(make_client, path, body):
    assert make_client(OPTIONS).post(f"/api/google/{path}", json=body).status_code == 403
