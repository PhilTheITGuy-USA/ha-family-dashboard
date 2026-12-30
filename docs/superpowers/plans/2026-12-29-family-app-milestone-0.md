# Family App Milestone 0 (Proof) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** waiting for Phillip's approval. No code before that.

**Goal:** Prove on the live HA server that a placeholder add-on shows the signed-in HA user through Ingress, recovers after 20 minutes in the background, and can complete a Google sign-in.

**Architecture:** One container: FastAPI serves a small JSON API and a built React page on port 8099, and accepts connections only from the Ingress gateway. The page polls the server and keeps its screen while reconnecting. It is installed as a *local* add-on (files copied to the HA server), so nothing has to be pushed to GitHub.

**Tech Stack:** Python 3.14, FastAPI, uvicorn, httpx, pytest, Ruff, uv; React, TypeScript, Tailwind, Vite, Vitest; Docker.

**Spec:** `docs/superpowers/specs/2026-12-29-family-app-design.md` (sections 4, 5, 6, 9, 10) and `docs/superpowers/2026-12-29-family-app-handover.md`

## Global Constraints

- All new code is in `app/`. `custom_components/` stays unchanged.
- Nothing (code, UI, files, slug) is named "Family Hub" or "Skylight". Add-on name `Family`, slug `family`.
- Accept connections only from `172.30.32.2`. No `ports:` entry.
- No sign-in form for the app, ever. A `401` means "reconnecting".
- Any stand-in for the Ingress user headers must be impossible to enable in the add-on.
- All frontend URLs are relative (no leading `/`).
- Fictional names only. No secrets, tokens or real calendar data in git, logs or the results file.
- Python is formatted and linted with Ruff. Comment code properly. Simplest approach wins.
- Ask Phillip before every install, update or restart on the HA server, and take an encrypted HA backup before the first one.
- If a proof fails: stop and report. No silent workaround.
- Work on local branch `family-app-m0`. Stage only the files each task names: `CLAUDE.md` and `docs/` hold uncommitted work that is not part of these commits. Never push without asking.

## What the current HA docs and source changed

Checked 2026-12-29 (docs moved to `contributors.home-assistant.io/apps/`; add-ons are now "Apps").

| Fact | Effect on this plan |
|---|---|
| `panel_admin` defaults to `true` | Must be `false`, or the kiosk and children never see the panel |
| Ingress sessions last 15 minutes; HA renews them on a 60 s timer | Explains the 20-minute test. The page only needs to keep retrying |
| `X-Ingress-Path` is deprecated, removed in HA 2027.12 | Not used. Relative URLs need no prefix |
| User headers are "not guaranteed" | The page must handle "no user" |
| `build.yaml` is deprecated | Everything goes in the `Dockerfile` |
| Apps are found at any depth in a repository | No separate add-on repository is needed later |
| Frontend fix 57070 merged 21 December, in pre-release `20261223.0` | The repeat test after HA 2027.1 is still needed |

### Decision to approve: how Google sign-in works

The obvious way, Google redirecting back to the app's Ingress address, **cannot work**: HA sets its Ingress cookie to `SameSite=Strict`, so the browser drops it on a redirect from Google and the Supervisor answers 401. Google's device-code flow does not allow Calendar scopes, and `my.home-assistant.io` returns to HA Core, not to an add-on.

**Chosen:** a Google **Desktop app** client with a loopback redirect. Tap *Connect Google*, sign in in a normal browser tab, and land on a `http://127.0.0.1:8765/...` page that does not load. Copy that address and paste it into the app. It is needed once per Google account, works at home and over Tailscale, and needs no public address or certificate.

**Alternative:** a small companion integration that receives the redirect inside HA Core. No pasting, but it is extra code tied to HA releases. The design already plans a companion integration in milestone 11, so this can be improved later.

## Review Focus

1. Another container sends a request with a forged `X-Remote-User-Id`, or a forged `X-Forwarded-For: 172.30.32.2`: expect 403. (Tasks 1, 3)
2. The user headers are missing, or the display name has accents (the Supervisor sends UTF-8, web frameworks decode Latin-1): expect a "not identified" message, and correct letters. (Task 1)
3. After sleep a request hangs, or returns an HTML error page instead of JSON: expect the last screen plus "Reconnecting", then recovery. (Task 2)
4. The person pastes the wrong address, pastes it twice, cancels at Google, or takes over 10 minutes: expect a plain message saying what to do. (Task 5)
5. Google access is revoked later: expect "connect again", not a crash. (Task 5)

## File Structure

```
app/
  config.yaml            add-on manifest
  Dockerfile             builds the frontend, then the Python image
  .dockerignore          keeps dev/, tests and caches out of the image
  .gitignore             node_modules, dist, .venv, caches
  backend/
    pyproject.toml, uv.lock
    family_app/__init__.py   __version__
    family_app/identity.py   gateway check and HA user headers
    family_app/server.py     create_app(): routes and static files
    family_app/google.py     Google sign-in and token storage (Task 5)
    family_app/main.py       production entry point, no switches
    tests/
  frontend/
    index.html, package.json, package-lock.json, vite.config.ts, tsconfig.json
    src/main.tsx, src/App.tsx, src/theme.css
    src/useWhoami.ts         polling and reconnecting
    src/GooglePanel.tsx      (Task 5)
  dev/ingress_stub.py    local stand-in for Ingress; never in the image
docs/superpowers/2026-12-29-milestone-0-results.md   filled in on the HA server
```

---

### Task 1: Backend that knows who is asking

**Files:**
- Create: `app/.gitignore`, `app/backend/pyproject.toml`, `app/backend/family_app/{__init__,identity,server,main}.py`
- Test: `app/backend/tests/test_identity.py`

**Interfaces:**
- Produces:
  - `identity.GATEWAY_IP = "172.30.32.2"`
  - `identity.HaUser` frozen dataclass: `id: str`, `username: str | None`, `display_name: str | None`
  - `identity.read_user(headers: starlette.datastructures.Headers) -> HaUser | None`
  - `identity.GatewayOnly(app, allowed_ip: str)`: pure ASGI middleware
  - `server.create_app(static_dir: Path, data_dir: Path, allowed_ip: str = GATEWAY_IP) -> FastAPI`
  - `GET /api/whoami` -> `{"user": {"id", "username", "display_name"} | null, "version": str}`

- [ ] **Step 1: Set up the project**

`uv init` equivalent `pyproject.toml`: `requires-python = ">=3.14"`; dependencies `fastapi`, `uvicorn`, `httpx`; dev group `pytest`, `ruff`; Ruff line length 100. Commit `uv.lock`.

- [ ] **Step 2: Write the failing tests**

`make_client(tmp_path, ip)` builds `TestClient(create_app(static, data), client=(ip, 5000))` with a static folder holding an `index.html` that contains `<p>page</p>`.

```python
USER = {
    "X-Remote-User-Id": "abc123",
    "X-Remote-User-Name": "ada",
    "X-Remote-User-Display-Name": "Ada",
}

def test_gateway_request_returns_user(tmp_path):
    r = make_client(tmp_path, "172.30.32.2").get("/api/whoami", headers=USER)
    assert r.json()["user"] == {"id": "abc123", "username": "ada", "display_name": "Ada"}
    assert r.headers["cache-control"] == "no-store"

@pytest.mark.parametrize("path", ["/", "/api/whoami"])
def test_other_callers_are_refused(tmp_path, path):
    forged = USER | {"X-Forwarded-For": "172.30.32.2"}
    assert make_client(tmp_path, "172.30.33.5").get(path, headers=forged).status_code == 403

def test_missing_user_is_null(tmp_path):
    r = make_client(tmp_path, "172.30.32.2").get("/api/whoami")
    assert (r.status_code, r.json()["user"]) == (200, None)

def test_accented_name_is_decoded(tmp_path):
    headers = USER | {"X-Remote-User-Display-Name": "Zoë".encode()}
    r = make_client(tmp_path, "172.30.32.2").get("/api/whoami", headers=headers)
    assert r.json()["user"]["display_name"] == "Zoë"

def test_page_is_not_cached(tmp_path):
    r = make_client(tmp_path, "172.30.32.2").get("/")
    assert "<p>page</p>" in r.text
    assert r.headers["cache-control"] == "no-store"

def test_package_reads_no_environment():
    # No environment variable may loosen the gateway check.
    for f in Path(family_app.__file__).parent.glob("*.py"):
        assert "environ" not in f.read_text(encoding="utf-8")
        assert "getenv" not in f.read_text(encoding="utf-8")
```

- [ ] **Step 3: Run and see them fail**

Run: `uv run --directory app/backend pytest -q`. Expected: import errors.

- [ ] **Step 4: Implement**

`GatewayOnly` compares `scope["client"][0]` for `http` and `websocket` scopes and never looks at a forwarded header. Decode header values Latin-1 to UTF-8, keeping the original if that fails. Serve files under `static_dir`, with `no-store` on `index.html` and `/api/*`. `main.py` runs `create_app(Path("/app/static"), Path("/data"))` on `0.0.0.0:8099` with `proxy_headers=False`; otherwise uvicorn could replace the real peer address with a forwarded one.

- [ ] **Step 5: Run tests and Ruff**

Run: `uv run --directory app/backend pytest -q`, `uv run --directory app/backend ruff check .`, `uv run --directory app/backend ruff format --check .`. Expected: all pass.

- [ ] **Step 6: Commit** `app/.gitignore app/backend` as "Add family app backend with Ingress identity".

### Task 2: Placeholder page that survives sleep

**Files:**
- Create: `app/frontend/*` as listed under File Structure (without `GooglePanel.tsx`), `app/dev/ingress_stub.py`
- Test: `app/frontend/src/useWhoami.test.tsx`

**Interfaces:**
- Consumes: `GET api/whoami`, `create_app(..., allowed_ip=...)`
- Produces:
  - `useWhoami(): { user: User | null; loaded: boolean; status: "ok" | "reconnecting"; lastGapSeconds: number | null }`
  - `lastGapSeconds` is the time from the page becoming visible to the first good answer, and is shown on screen for the live test
  - `ingress_stub.py --user <name> --port 8100`: local only

- [ ] **Step 1: Set up Vite** with React, TypeScript, `@tailwindcss/vite`, `base: "./"`, and Vitest with jsdom. `index.html` has `<meta charset="utf-8">`, because the Supervisor drops the charset from the content type.

- [ ] **Step 2: Write the failing tests** (fake timers, mocked `fetch`)

  - `requests a relative URL`: `fetch` is called with `"api/whoami"`.
  - `keeps the user and reconnects after a 401`: good answer, then 401. `user.display_name` is still `"Ada"`, `status` is `"reconnecting"`. The next good answer gives `"ok"`.
  - `treats an HTML 200 and a 502 as reconnecting`: same assertions.
  - `gives up on a hung request after 10 seconds and retries`.
  - `checks at once when the page becomes visible`: dispatch `visibilitychange`; `fetch` is called without advancing timers, and `lastGapSeconds` is set after the answer.
  - `App never shows a sign-in form`: during `"reconnecting"`, there is no `input` and the name is still visible.
  - `App explains a missing user`: `user: null` shows "Home Assistant did not say who is signed in."

- [ ] **Step 3: Run and see them fail.** Run: `npm --prefix app/frontend test -- --run`

- [ ] **Step 4: Implement**

Poll every 15 s when `ok` and every 3 s when `reconnecting`, plus at once on `visibilitychange` (visible), `pageshow` and `online`. Only one request runs at a time. The page is one white rounded card on the mockup's background: colors `#dde4ee`, `#1a2235`, `#4a90d9`, `#6b7a99`. It shows "Signed in as **name**", the status, the last gap and the version. No sideways scrolling at 360 px.

- [ ] **Step 5: Write `ingress_stub.py`**

It imports `create_app(..., allowed_ip="127.0.0.1")`, listens on `127.0.0.1` only, and wraps it in middleware that sets the three user headers for a fictional user. It serves everything under `/api/hassio_ingress/stub/`, so an absolute URL breaks locally as it would on the HA server. `POST /stub/expire?seconds=30` makes every Ingress request answer `401: Unauthorized` for that long.

- [ ] **Step 6: Check** tests, `npm --prefix app/frontend run build`, and Ruff on `app/dev`. Then open the stub in a browser at 1920x1080 and 360x740, call expire, and watch it recover with no console errors other than the failed requests.

- [ ] **Step 7: Commit** `app/frontend app/dev` as "Add placeholder page that reconnects after sleep".

### Task 3: Package it as an add-on

**Files:**
- Create: `app/config.yaml`, `app/Dockerfile`, `app/.dockerignore`

**Interfaces:**
- Produces: an image that serves on 8099, with static files in `/app/static` and data in `/data`

- [ ] **Step 1: Write `app/config.yaml`**

```yaml
name: Family
version: "0.0.1"
slug: family
description: Family calendar, lists and chores (proof of concept)
arch:
  - aarch64
  - amd64
ingress: true
ingress_port: 8099
panel_title: Family
panel_icon: mdi:account-group
panel_admin: false # the kiosk and the children are not administrators
```

No `ports`, `homeassistant_api`, `hassio_api` or `map`: the proof needs none of them.

- [ ] **Step 2: Write the `Dockerfile`**

Stage 1, `node:24-slim`: `npm ci`, then build. Stage 2, `python:3.14-slim`: install locked dependencies without the dev group, copy only `backend/family_app` and the built files, `CMD ["python", "-m", "family_app.main"]`. Copy named paths, never `COPY . .`. `.dockerignore` lists `dev`, `**/tests`, `**/node_modules`, `**/dist`, `**/.venv`.

- [ ] **Step 3: Test the real image on a network like the Supervisor's**

First run `docker network ls` and confirm nothing uses `172.30.32.0/23`. Then:

```bash
docker build -t family-m0 app
docker network create --subnet 172.30.32.0/23 family-m0
docker run -d --name family-m0 --network family-m0 --ip 172.30.33.10 family-m0
C="docker run --rm --network family-m0"; H="X-Remote-User-Id: abc123"
$C --ip 172.30.32.2 curlimages/curl -s -H "$H" http://172.30.33.10:8099/api/whoami
$C --ip 172.30.33.20 curlimages/curl -s -o /dev/null -w "%{http_code}" -H "$H" -H "X-Forwarded-For: 172.30.32.2" http://172.30.33.10:8099/api/whoami
docker exec family-m0 python -c "import pathlib; print(list(pathlib.Path('/app').rglob('*stub*')))"
```

Expected, in order: JSON with `abc123`; `403`; `[]`. Afterwards remove only this container, network and image.

- [ ] **Step 4: Commit** the three files as "Package the family app as a Home Assistant add-on".

### Task 4: Prove Ingress on the HA server, the kiosk and a phone

Done with Phillip, one step at a time. **Ask before each step marked (live).**

**Files:** Create: `docs/superpowers/2026-12-29-milestone-0-results.md`

- [ ] **Step 1:** Create the results file: a table with proof, device, HA version, result, seconds to recover, notes. No real names.
- [ ] **Step 2 (live):** Phillip takes an encrypted full HA backup, plus a Proxmox backup or snapshot of the VM, and confirms both finished. Record the HA versions.
- [ ] **Step 3 (live):** Copy `app/` (without `node_modules`, `dist`, `.venv`, `dev`, tests) to the HA server's local apps share as `family`. Settings > Apps > Install app > menu > Check for updates, then install **Family** and turn on *Show in sidebar*. The first build runs on the HA server and can be slow.
- [ ] **Step 4:** Check the app log has no errors, and that HA and the current dashboard still work.
- [ ] **Step 5:** Open **Family** from the sidebar on each device. Pass: the correct user is shown, in the same tab, with no second login.
  - wall kiosk, with the kiosk's own HA user
  - Companion app on a phone, on **mobile data with Tailscale**, Wi-Fi off, with a non-admin user
  - a desktop browser, with a different user
- [ ] **Step 6:** On kiosk and phone, leave the app open, put the device to sleep or in the background for **20 minutes**, then return. Do this twice each. Pass: the page comes back by itself within **90 seconds**, still showing the user. That allows for HA's 60 s renewal timer. Record the on-screen gap.
- [ ] **Step 7:** Restart the app from its page (live: ask) while it is open on the kiosk. Pass: "Reconnecting", then normal.
- [ ] **Step 8:** Report to Phillip. If anything failed, including HA's own "401: Unauthorized" page replacing the app, **stop here**.

### Task 5: Google sign-in

**Files:**
- Create: `app/backend/family_app/google.py`, `app/frontend/src/GooglePanel.tsx`
- Modify: `server.py` (routes), `App.tsx` (show the panel), `config.yaml` (options, version `0.0.2`)
- Test: `app/backend/tests/test_google.py`, `app/frontend/src/GooglePanel.test.tsx`

**Interfaces:**
- Produces:
  - `GoogleSignIn(client_id: str, client_secret: str, data_dir: Path, http: httpx.AsyncClient, now: Callable[[], float] = time.time)`
  - `.start(user_id: str) -> str` (address to open); `async .finish(user_id: str, pasted: str) -> None`; `.connected() -> bool`; `async .calendar_count() -> int`
  - `SignInError(Exception)`, whose text is shown to the person
  - `create_app` gains `google_http: httpx.AsyncClient | None = None`, and reads the client id and secret from `data_dir / "options.json"`, which the Supervisor writes
  - Routes: `GET api/google/status` -> `{"configured", "connected"}`; `POST api/google/start` -> `{"url"}`; `POST api/google/finish` with `{"url"}`; `GET api/google/check` -> `{"calendars": int}`. `SignInError` becomes status 400 with `{"message"}`. Without an HA user, both POST routes answer 403.
- `config.yaml` adds `options: {google_client_id: "", google_client_secret: ""}` and `schema: {google_client_id: "str?", google_client_secret: "password?"}`

- [ ] **Step 1: Write the failing backend tests** (Google faked with `httpx.MockTransport`)

  - `test_start_url`: host `accounts.google.com`; `redirect_uri=http://127.0.0.1:8765/`, `response_type=code`, `scope=https://www.googleapis.com/auth/calendar.readonly`, `access_type=offline`, `prompt=consent`, `code_challenge_method=S256`; `state` has at least 32 characters.
  - `test_finish_saves_refresh_token`: the exchange sends the matching `code_verifier`; `connected()` is true, and still true for a new `GoogleSignIn` on the same folder.
  - `test_token_file_is_private`: mode is `0o600` (skipped on Windows).
  - `test_finish_errors`, parametrized. Each raises `SignInError` and saves nothing:

    | Pasted | Message |
    |---|---|
    | `hello`, or a URL with no `code` | "That is not the address from the Google page. Copy the whole address and try again." |
    | unknown or already used `state`, another user's `state`, or older than 600 s | "That sign-in has expired. Tap Connect Google to start again." |
    | `error=access_denied` with a valid `state` | "Google access was not allowed." |
    | valid, but the token answer has no `refresh_token` | "Google did not give lasting access. Start again and allow access." |

  - `test_revoked_access`: the token endpoint answers `invalid_grant`; `calendar_count()` raises `SignInError("Google access has ended. Connect Google again.")` and `connected()` becomes false.
  - `test_google_unreachable`: a connection error raises `SignInError("Google cannot be reached right now. Try again.")` and `connected()` stays true.
  - `test_secrets_not_logged`: with `caplog` at DEBUG, no code, token or client secret appears.

- [ ] **Step 2: Write the failing panel tests**

  - Not configured: shows "Add the Google client in the app's configuration."
  - After *Connect Google*: a link with `target="_blank"` and `rel="noopener noreferrer"`, the text "After you allow access, the page will not load. That is expected. Copy its full address and paste it here.", and one text box.
  - Error message from the server is shown and the box stays filled. On success: "Connected. 3 calendars found."

- [ ] **Step 3: Run and see them fail,** then implement. Pending sign-ins stay in memory, are bound to the HA user and work once. Write the token file to a temporary name, then rename it. Set the `httpx` logger to WARNING, because it logs full addresses. Only the calendar *count* leaves the server, never names.

- [ ] **Step 4: Run everything:** both test suites, Ruff, the build, and Task 3 Step 3 again.

- [ ] **Step 5: Commit** as "Prove Google sign-in from behind Ingress".

### Task 6: Prove Google on the HA server, then repeat after HA 2027.1

**Files:** Modify: `docs/superpowers/2026-12-29-milestone-0-results.md`

- [ ] **Step 1:** Phillip, in Google Cloud: enable the Google Calendar API, set publishing status to **In production** (in "Testing", access ends after 7 days), and create an OAuth client of type **Desktop app**. Google will warn that the app is unverified; that is expected for a private app.
- [ ] **Step 2 (live):** Copy version `0.0.2` over, check for updates, update, and enter the client id and secret on the app's Configuration tab. They never go in chat or git.
- [ ] **Step 3:** Complete the sign-in from a desktop browser and again from the Companion app on mobile data. Pass: "Connected" with a plausible calendar count.
- [ ] **Step 4 (live):** Restart the app. Pass: still connected, and the check works without a new sign-in.
- [ ] **Step 5:** At least 8 days later, run the check again. Pass: still connected, which proves the 7-day limit does not apply.
- [ ] **Step 6 (live):** After Phillip has updated to HA 2027.1, repeat Task 4 Steps 5 and 6. Target: recovery within 30 seconds. Record it.
- [ ] **Step 7:** Give Phillip the results table and ask whether milestone 0 is accepted. Milestone 1 is planned only after that. Steps 5 and 6 depend on dates, so Phillip decides whether milestone 1 planning may start before they finish.

## Known limits of the proof

- Any signed-in HA user can use the Google panel, because the parent PIN arrives in milestone 1. Connect a test account, or remove access after the test.
- The Google token is inside HA backups, so backups must be encrypted (design, section 9).
- Outlook and CalDAV sign-in are not proven here. The design puts them in milestone 2, and the same paste method should be checked for Outlook then.
- The Home button is not in the handover's proof list, so it waits for milestone 1.
