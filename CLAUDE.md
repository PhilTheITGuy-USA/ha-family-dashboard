# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

The `family_dashboard` Home Assistant custom integration (repo: `ha-family-dashboard`,
installed via HACS). **Status: stable** (1.2.2) — feature-complete against the v1 plan.
Deliberately deferred (not a gap): a Meals module. Importing from a legacy `ha-family-hub`
install was dropped (not planned).

Layout:

- `custom_components/family_dashboard/` — the integration (the only thing HACS ships).
- `tests/`, `pytest.ini`, `requirements_test.txt` — the integration's pytest suite.
- `app/` — the add-on that will replace the integration (see "Successor app"). It has its own
  tests and tooling and shares no code with the integration.
- `README.md` (HACS-rendered), `SETUP.md` (end-user setup guide), `hacs.json`.
- `docs/superpowers/specs/` and `plans/` — tracked design specs and implementation plans for
  the chore scheduling and reminders/missed-list work. When a behavior rule they describe
  changes, update the spec along with this file.
- `testbench/` — the local HA test instance. Only `testbench/docker-compose.yml` is tracked;
  everything else there is gitignored local state: `config/` (HA's live `/config`),
  `config.base-snapshot.tar.gz`, `dev.env` (`HA_URL` + `HA_TOKEN` long-lived token),
  `screenshots/`, and `claude-code-kickoff.md` (the original project brief, which links to the
  living planning docs in `C:\Users\philt\CLAUDE_FOLDER\Family Dashboard Mockups\` — those are
  user-edited, reread them fresh before dashboard/config-flow work).

## Successor app (`app/`, in progress)

The approved design in `docs/superpowers/specs/2026-12-29-family-app-design.md` replaces the
integration with a standalone Home Assistant add-on (FastAPI + SQLite + React behind Ingress).
Read it and `docs/superpowers/2026-12-29-family-app-handover.md` before any work on the new app;
where they conflict with older docs, the design wins. The current milestone is 0, a proof of
concept: its tasks are in `docs/superpowers/plans/2026-12-29-family-app-milestone-0.md`, and live
proofs are recorded in `docs/superpowers/2026-12-29-milestone-0-results.md` (a blank or
"Blocked" result means not proven yet; Blocked rows say what they're waiting for). There is no database yet. Constraints that affect any session here:

- `custom_components/` stays unchanged until cutover.
- Work goes one milestone at a time. Each milestone's plan needs Phillip's approval before any
  code is written, and is written only after the previous milestone is accepted.
- The Docker test bench runs HA Container, which cannot run add-ons. Ingress needs the live HA server (HA OS in a Proxmox VM),
  which runs the live home: ask before installing or restarting anything there, and take an HA
  backup first.
- The `Code Mockup` visual reference contains real names, appointments and an address. Use
  fictional data only; this repo is pushed to GitHub.
- Nothing in the new app (code, UI, file names, slug) may be named "Family Hub" or "Skylight".

### App commands

Unlike the integration, the app runs natively on Windows (uv and Node). From the repo root:

```bash
uv run --directory app/backend pytest -q                         # one file: add tests/test_identity.py
uv run --directory app/backend ruff check . ../dev
uv run --directory app/backend ruff format --check . ../dev
npm --prefix app/frontend ci                                     # first time only
npm --prefix app/frontend test -- --run                          # one test: add -t "part of its name"
npm --prefix app/frontend run build                              # type-check + build to dist/
uv run --directory app/backend python ../dev/ingress_stub.py --user Ada
```

The last one runs the real app behind a fake Ingress at
http://127.0.0.1:8100/api/hassio_ingress/stub/, serving the built `dist/` (so build first; there
is no hot reload). `http://127.0.0.1:8100/stub/expire?seconds=30` imitates an expired session.
Packaging changes also need the image check in Task 3, Step 3 of the milestone 0 plan.

### App architecture

- **Identity comes only from Ingress.** The Supervisor names the HA user in `X-Remote-User-*`
  headers, which are trustworthy only because `GatewayOnly` (`identity.py`) refuses every peer
  except `172.30.32.2`. Keep it the outermost middleware (added last in `create_app`), and keep
  uvicorn's `proxy_headers=False`, or a caller could forge the peer address.
- **No switch may loosen that.** `create_app(allowed_ip=...)` exists for tests and the stub only;
  `main.py` must not expose it, a test forbids reading environment variables in the package, and
  `dev/` must never be copied into the image.
- **The user can be missing**: the headers aren't guaranteed, so handle `user: null`.
- **All frontend URLs are relative** (`fetch("api/...")`, Vite `base: "./"`), because the app
  isn't served from `/` under Ingress.
- **Any failed request means "reconnecting"**, including a 401, a hang or HTML with status 200:
  keep the last screen and retry, never show a sign-in form. `useWhoami.ts` is the pattern.
- **The version lives in two files**, `app/config.yaml` and `family_app/__init__.py` (a test
  compares them). HA offers an update only when it changes. `pyproject.toml` has a copy no test
  checks; if you bump it, run `uv lock` too, because the image build uses `--locked`.
- **Everything outside `/assets/` is sent `no-store`**, so devices load the new page after an
  update. Register API routes before the static mount at `/`, which would otherwise hide them.
- **`config.yaml` is locked down by a test**: `ingress: true`, `panel_admin: false`, and no
  `ports`, `host_network`, `homeassistant_api` or `hassio_api`. Changing any of these is a design
  decision, not a quick fix.
- **The HTTP client is `httpx2`**, the successor to `httpx`. Where the milestone 0 plan says
  `httpx`, use `httpx2`.

## Test bench (live HA in Docker)

You have a real Home Assistant instance to test against: container `ha-test-bench`
(`ghcr.io/home-assistant/home-assistant:stable`, with `testbench/config/` bind-mounted as
`/config`), http://localhost:8123, timezone `America/New_York`. Use it; don't
stop at green pytest.

**On this machine the bench's state lives in a second clone, `C:\ha-family-dashboard\testbench\`.**
This checkout's `testbench/` has only the compose file. Don't run `docker compose up` or `down`
from here: both clones use the same project and container name, so `up` would recreate the bench
on an empty config. Use the commands below, and read every `testbench/` state path in this file
(`config/`, `dev.env`, snapshots, `screenshots/`) as that folder.

```bash
BENCH=/c/ha-family-dashboard/testbench
docker compose -f $BENCH/docker-compose.yml up -d
docker compose -f $BENCH/docker-compose.yml restart   # pick up custom_components changes
docker compose -f $BENCH/docker-compose.yml logs -f
source $BENCH/dev.env                                  # $HA_URL, $HA_TOKEN for REST/WS calls
```

The base state (names here are fictional stand-ins; read the real ones from the live instance)
is roster Ada/Ben/Cleo/Dev; HA users Owner, Ben, and
Kiosk (password `kiosk`); `calendar.family`/`calendar.ada` fixtures; US/Philippines Holiday
entries; family_dashboard installed and configured; HACS installed (GitHub-authorized) with the
five Lovelace cards at SETUP.md's tested versions, served from `/hacsfiles/` like a real
install. Owner is linked to Ada and user Ben to member Ben, so their Settings tabs are personal
buckets (Owner's also shows Features & Mapping, being an admin). The dev.env token is
Owner's: for a browser session as Owner, put it in `localStorage.hassTokens` via a
Playwright init script. To restore it: `down`, rename
`testbench/config/`, `tar -xzf config.base-snapshot.tar.gz` inside `testbench/`, `up -d`.
To make the current state the new base, `stop` the container first (the SQLite recorder and
`.storage` JSON can be mid-write), then `tar -czf` and `start`. The snapshot contains the
real auth DB and token, so it's never committed.

### Live validation (required before calling any change done)

A predecessor project shipped 13/13 passing tests and still failed its first real install.
After tests pass:

1. Copy the integration onto the bench and restart:
   `rm -rf $BENCH/config/custom_components/family_dashboard && cp -r custom_components/family_dashboard $BENCH/config/custom_components/`
   (replace rather than overlay, so deleted files don't linger), then `restart`.
2. Check the container logs for errors. Pytest doesn't catch blocking I/O in entity properties
   or listeners missing `@callback`, but live HA logs do.
3. For config-flow changes, walk every step over REST (`POST /api/config/config_entries/flow`)
   and confirm the results via `GET /api/states` and `GET /api/config/config_entries/entry`,
   not just that the flow calls succeeded.
4. For dashboard changes, check the cards render in a real browser (next section). A
   generated config that looks right can still throw a JS template error or have a `card_mod`
   selector that misses the shadow DOM.

### Browser verification

No browser automation is installed on the host. Run a disposable
`mcr.microsoft.com/playwright/python` container on the `ha-test-bench_default` network, point
it at `http://ha-test-bench:8123`, and log in as a real account: `kiosk`/`kiosk` for the Kiosk
bucket (everyone at once), or a linked roster member's account for a personal bucket. Capture
console errors, and measure layout with `getComputedStyle`/`getBoundingClientRect` rather than
judging from one fixed-wait screenshot. Screenshots have produced false positives here before,
so corroborate against backend state before reporting a live bug. Put screenshots under
`testbench/screenshots/`.

## Running the integration's test suite

`pytest-homeassistant-custom-component` can't run on native Windows (a hardcoded
`pytest_socket.disable_socket` breaks the Proactor loop's self-pipe, and `homeassistant/runner.py`
imports Unix-only `fcntl`). Don't make a host venv. Run it in a disposable Linux container,
using `python:3.14-slim` (3.12-slim's pip fails to resolve the pinned version):

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/app" -w /app python:3.14-slim \
  bash -c "pip install -q -r requirements_test.txt && python -m pytest tests/ -v"
# single file / test: narrow the target, e.g. tests/test_config_flow.py::test_name
```

`requirements_test.txt` pins `holidays`/`babel` because `holidays_setup.py` drives HA's
built-in Holiday integration's real config flow under test, and the test container doesn't
auto-install other integrations' manifest requirements. Anything that exercises another
integration's flow needs its requirements added there. The pytest harness caps at an older HA
upstream than the live bench runs, so verify HA-core behavior against the live instance.

## Releasing

Bump `version` in `custom_components/family_dashboard/manifest.json`, keep README's "Status:" line and SETUP.md's
version banner in sync, then tag `vX.Y.Z` and publish a GitHub Release (not pre-release). `hacs.json` sets the minimum HA version
(2024.6.0).

## Integration architecture

- **Roster members** are the unit almost everything hangs off. Each has a stable `member_id`
  (generated once and never re-derived from name edits; see `util.slugify_unique`), plus
  `color`, `avatar`, `features` (which of Calendar/Lists/Chores & Rewards they opted into), and
  an optional `ha_user_id` for a personal dashboard view. Settings/Roster is always on.
  Disabling a feature must *hide* that member's entities (`hidden_by` in the entity registry),
  never delete them. `roster.py` holds the mutate+reload helpers for existing members.
- **`const.py`**: domain, the `FEATURES` registry, and colors/avatars. Its docstring records
  which decisions are locked.
- **`config_flow.py`**: the wizard (roster → colors → avatars → birthdates → per-member features
  → link HA users → per-feature sub-flows → confirm) and `FamilyDashboardOptionsFlow`. The
  per-member form builders/parsers (`build_*_schema`/`parse_*_input`) are module-level
  functions so the Options Flow can reuse them pre-filled; keep new steps in that shape. HA has
  no generic user selector, so build a `select` from `hass.auth.async_get_users()` (active,
  non-system). `dashboard/registry.py`'s Kiosk bucket reuses the same filter. Wizard steps stay
  plain dropdowns: no config-flow selector can render a color-swatch or avatar grid.
  `strings.json` and `translations/en.json` are byte-identical and both hand-maintained, so
  edit both.
- **`__init__.py` `async_setup_entry`**: forwards Settings' platforms plus the union of every
  member's feature platforms, seeds static assets (`assets.py` → `/config/www/family_dashboard/`,
  `/config/themes/`), provisions Holidays (`holidays_setup.py`, idempotent and best-effort),
  then builds and registers the dashboard.
- **`modules/<name>/`** (calendar, lists, chores, settings) hold the real entity logic, and
  each may add a `dashboard.py` and its own flow step. Top-level `<platform>.py` files are thin
  shims that call the modules' `async_setup_entry` with `async_add_entities` wrapped in
  `entity_ids.pin_entity_ids` (see Entity IDs below). See `modules/__init__.py`'s docstring
  for the new-module checklist. `modules/settings/` is the reference pattern.
- **`dashboard/`**: `registry.py` generates four uniformly labeled tabs
  (Calendar/Lists/Chores/Settings) for every viewer, and a custom strategy
  (`www/family-dashboard-strategy.js`) swaps per-viewer-bucket *content* client-side. An
  earlier per-person-named-views design was deliberately reverted, so read the docstring first.
  Views need `type: sections` + `subview: true`. `register.py` does storage-mode dashboard and
  resource registration against HA internals that differ by version. Reread its docstring
  before touching registration.
- **`user_watch.py` / `unmapped_users.py`**: `user_watch.py` reloads the entry (debounced)
  when HA user add/update/remove events change Kiosk-bucket membership. `unmapped_users.py`
  raises a Repair Issue per unlinked user, and dismissing one is a permanent per-user opt-out.
- **`services.yaml`**: declares only the schemas for the custom services the dashboard calls
  (task/points/member management, PIN unlock, the `add_event`/`add_chore`/`add_reward`
  popups). Each module registers its own handlers.
- **Entity IDs** are always `<domain>.family_dashboard_<slugified entity name>` (e.g.
  `select.family_dashboard_ada_color`), and the dashboard hardcodes many of them. Left to
  itself, HA derives a new entity's ID from the device's area and current name, so once the
  shared device is assigned to an area or renamed, new entities would come out as
  `select.living_room_family_dashboard_...` and their cards would break. `entity_ids.py`
  prevents that: every top-level platform wraps `async_add_entities` in `pin_entity_ids`,
  which sets each entity's canonical ID from its `_attr_name`, so entity classes don't pin
  IDs themselves (a class that does set `self.entity_id` keeps it). Setup also runs
  `async_repair_prefixed_entity_ids` after the platforms load, renaming any
  `<x>_family_dashboard_<name>` ID back in place so its state carries over. It leaves
  user-customised IDs alone and won't take an ID that's already in use.

### Calendar module specifics

- **Family calendar** is auto-detected: any `calendar.*` entity whose name is exactly "Family"
  (case-insensitive). See `_family_calendar_entity` in `modules/calendar/dashboard.py`. A
  shared calendar with any other name silently won't appear, which SETUP.md warns about.
  Check the entity name before assuming a code bug.
- **Add Event times** use a decomposed Date + Hour(1-12) + Minute + AM/PM group, not HA's
  `datetime` picker, because that picker's 12/24h display follows each viewer's profile and a
  shared kiosk can't rely on it. `event_time.py` owns the field IDs and the start→end
  recompute, which goes through real `datetime` so midnight rollover is correct.
- **Recurring events** call the calendar entity's `async_create_event` directly (`events.py`)
  because the `calendar.create_event` service schema has no `rrule`. That means replicating
  the service's `CREATE_EVENT` support check (`_resolve_calendar_entity`) and returning
  timezone-*aware* datetimes (`dt_util.as_local`).
- **Kiosk fit**: the whole Kiosk view must fit a 1920x1080 display without scrolling. The
  numbers in `_CARD_MOD_STYLE` / `_WEEK_PLANNER_STATIC_OPTIONS` (card height
  `calc(100vh - 240px)`, capped per-day event lists, overridden `--event-padding`) were
  live-measured and documented inline. Re-measure in a browser before changing them.

### Chores module specifics

- Chores & Rewards management sits behind the Parent PIN on the Chores tab, not on Settings.
- A chore's schedule is `repeat` (`days_of_week` / `monthly` / `one_time`) plus
  `schedule_days` (none = every day) or `month_days` (a day past the month's end falls on its
  last day). All date logic lives in the HA-free `modules/chores/schedule.py`. Old
  `frequency` data is upgraded once at setup (`modules/chores/upgrade.py`; weekly with no day
  becomes Sunday).
- Each due day is its own instance. The task sensor only allows a claim on a due day, records
  `claimed_on`, and sends an approved/denied chore back to `idle` once a newer due day
  starts: at 00:00:05 local, at startup, and right after a late review. A claim awaiting
  review is never reset by the clock. Approved rewards go straight back to `idle`.
  `reset_claim` undoes a pending claim.
- Kid tiles are one conditional per chore: its Due Today binary sensor is on, or it's
  claimed (one-time chores also hide once approved). Don't switch this to the task sensor's `due_today` attribute: dashboard conditions
  only match attributes from HA 2026.5 on, and the integration supports back to 2024.6. The
  schedule pickers are scratch entities (a Repeat select plus a days text holding tokens like
  `mon,thu` or `1,15`) toggled by `toggle_schedule_day`. The Edit popup pre-fills via Bubble
  Card's pop-up `open_action` calling `load_chore_schedule`.
- Splitting a chore across kids means one chore record per kid, because `assigned_to` is
  fixed per record.
- Reminders (`modules/chores/reminders.py`) fire at 16/18/19:00 for chores with
  `reminders` set that are due today and `idle`/`denied`. Phones are resolved by the Calendar
  module's `async_resolve_member_notify_targets`.
- Missed chores are recorded by each task sensor itself (`_record_missed_days`, at midnight
  and startup, before `_run_instance_check` resets the instance). It scans from its restored
  `checked_through` date, stopping at startup at the last day it was running (its restored
  `last_updated`, so a Chores-off stretch or HA outage isn't counted), into a per-entry `Store` (`missed.py`) that's flushed on unload so a
  reload can't read it before a pending save. One-time chores are never recorded. The list's
  card rows are conditionals on the missed sensor's count (its state), not on attributes.

### Third-party Lovelace cards

The dashboard needs `button-card`, `bubble-card`, `card-mod`, `config-template-card`, and
`week-planner-card` (pinned v1.14.1, since the calendar relies on its filter internals). Users
install them as a manual HACS prerequisite; SETUP.md lists the tested versions. Setup's
`async_repair_card_resources` (`register.py`) registers any of the five whose HACS file is on
disk but that no resource loads, and removes a v0.9.0-beta.2 to beta.4 bundled copy
(`/local/family_dashboard/vendor/`) only once another copy of that card is registered. v1.2.1
deleted the bundled copies unconditionally and broke a live install that loaded four of the
five only through them. Don't re-vendor
them: none guard `customElements.define`, so a duplicate copy races and breaks (history in
`assets.py`/`dashboard/register.py` docstrings). Keep SETUP.md in sync when card versions or
the Family-calendar naming rule change.
