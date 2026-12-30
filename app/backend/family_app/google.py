"""Google sign-in for calendars, from behind Ingress.

Google cannot send the browser back to the app: Home Assistant's Ingress cookie is
SameSite=Strict, so the redirect would arrive without it and be refused. Instead Google redirects
to an address on the person's own device where nothing is listening. The page does not load, the
person copies its address, and pastes it into the app.
"""

import base64
import hashlib
import json
import logging
import os
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode

import httpx2

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CALENDAR_LIST_URL = "https://www.googleapis.com/calendar/v3/users/me/calendarList"
SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
REDIRECT_URI = "http://127.0.0.1:8765/"
SIGN_IN_SECONDS = 600

EXPIRED = "That sign-in has expired. Tap Connect Google to start again."

# The HTTP client logs every full address at INFO. Keep them out of the add-on's log.
logging.getLogger("httpx2").setLevel(logging.WARNING)


class SignInError(Exception):
    """Something the person can act on. The text is shown to them."""


class GoogleUnreachable(SignInError):
    """Google did not answer, so nothing is known to be wrong and trying again may work."""

    def __init__(self) -> None:
        super().__init__("Google cannot be reached right now. Try again.")


@dataclass(frozen=True)
class _Pending:
    """A sign-in that was started and not finished."""

    user_id: str
    verifier: str
    started: float


class GoogleSignIn:
    """Connects one Google account and keeps its refresh token in `data_dir`."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        data_dir: Path,
        http: httpx2.AsyncClient,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.configured = bool(client_id and client_secret)
        self._client = {"client_id": client_id, "client_secret": client_secret}
        self._token_file = data_dir / "google_token.json"
        self._http = http
        self._now = now
        # By `state`, the random value Google hands back. In memory only: they last 10 minutes.
        self._pending: dict[str, _Pending] = {}

    def start(self, user_id: str) -> str:
        """Begin a sign-in for this Home Assistant user and return the address to open."""
        if not self.configured:
            raise SignInError("Add the Google client in the app's configuration.")
        self._pending = {s: p for s, p in self._pending.items() if not self._expired(p)}

        state = secrets.token_urlsafe(32)
        # Google gets only the hash now and the verifier with the code later (PKCE), so a code
        # seen by someone else is useless to them.
        verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(verifier.encode()).digest()
        self._pending[state] = _Pending(user_id, verifier, self._now())
        return f"{AUTH_URL}?" + urlencode(
            {
                "client_id": self._client["client_id"],
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "scope": SCOPE,
                "state": state,
                "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
                "code_challenge_method": "S256",
                # Both are needed to get a refresh token every time, not only the first time.
                "access_type": "offline",
                "prompt": "consent",
            }
        )

    async def finish(self, user_id: str, pasted: str) -> None:
        """Complete the sign-in with the address the browser ended on."""
        # Not urlsplit: some phones copy the address without "http://", and it raises on nonsense.
        query = pasted.strip().partition("?")[2].partition("#")[0]
        answer = dict(parse_qsl(query))
        state = answer.get("state")
        if not state or not ("code" in answer or "error" in answer):
            raise SignInError(
                "That is not the address from the Google page. "
                "Copy the whole address and try again."
            )

        pending = self._pending.get(state)
        if pending is None or pending.user_id != user_id or self._expired(pending):
            raise SignInError(EXPIRED)
        # Removed before waiting for Google, so pasting twice cannot use it twice.
        del self._pending[state]
        if "error" in answer:
            raise SignInError("Google access was not allowed.")

        try:
            token = await self._request_token(
                grant_type="authorization_code",
                code=answer["code"],
                code_verifier=pending.verifier,
                redirect_uri=REDIRECT_URI,
            )
        except GoogleUnreachable:
            self._pending[state] = pending  # let the same address be tried again
            raise
        if token.get("error") == "invalid_grant":
            raise SignInError(EXPIRED)
        self._raise_if_refused(token)
        if not token.get("refresh_token"):
            raise SignInError("Google did not give lasting access. Start again and allow access.")
        self._save(token["refresh_token"])

    def connected(self) -> bool:
        """Whether a refresh token is stored. Google may have ended it since the last use."""
        return self._token_file.exists()

    async def calendar_count(self) -> int:
        """Ask Google how many calendars the account has, which proves the access works."""
        if not self.connected():
            raise SignInError("Connect Google first.")
        refresh_token = self._load()
        token = await self._request_token(grant_type="refresh_token", refresh_token=refresh_token)
        if token.get("error") == "invalid_grant":
            # Someone may have connected again while Google was answering. Keep that one.
            if self.connected() and self._load() == refresh_token:
                self._token_file.unlink()
            raise SignInError("Google access has ended. Connect Google again.")
        self._raise_if_refused(token)

        count = 0
        params: dict[str, str] = {}
        while True:
            response = await self._send(
                "GET",
                CALENDAR_LIST_URL,
                params=params,
                headers={"Authorization": f"Bearer {token['access_token']}"},
            )
            if response.status_code != 200:
                raise SignInError(
                    "Google did not allow reading the calendars. "
                    "Check that the Google Calendar API is turned on."
                )
            page = response.json()
            count += len(page.get("items", []))
            if not page.get("nextPageToken"):
                return count
            params = {"pageToken": page["nextPageToken"]}

    def _expired(self, pending: _Pending) -> bool:
        return self._now() - pending.started > SIGN_IN_SECONDS

    async def _request_token(self, **form: str) -> dict[str, Any]:
        """Return Google's answer, which is either tokens or an `error` name."""
        response = await self._send("POST", TOKEN_URL, data=self._client | form)
        return response.json()

    async def _send(self, method: str, url: str, **options: Any) -> httpx2.Response:
        try:
            response = await self._http.request(method, url, **options)
        except httpx2.TransportError as error:
            raise GoogleUnreachable from error
        if response.status_code >= 500:
            raise GoogleUnreachable
        return response

    @staticmethod
    def _raise_if_refused(token: dict[str, Any]) -> None:
        if "error" in token:
            raise SignInError(
                f"Google refused the request ({token['error']}). Check the app's configuration."
            )

    def _load(self) -> str:
        return json.loads(self._token_file.read_text(encoding="utf-8"))["refresh_token"]

    def _save(self, refresh_token: str) -> None:
        """Write to a temporary name first, so a power cut cannot leave half a file."""
        temporary = self._token_file.with_suffix(".tmp")
        # Private from the moment it exists, not changed afterwards.
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with open(descriptor, "w", encoding="utf-8") as file:
            json.dump({"refresh_token": refresh_token}, file)
        temporary.replace(self._token_file)
