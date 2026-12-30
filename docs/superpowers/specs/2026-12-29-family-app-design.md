# Family Dashboard app: design

Status: **approved by Phillip on 2026-12-29**, including the rule changes in section 8.

## 1. Intent
Replace the Family hub with a real application that meets the goals of the original design
without Home Assistant (HA) limits. From HA: tap **Family**, use the app, tap **Home** to return.

## 2. Goals and non-goals
**Goals**
- Calendar, Lists, Chores & Rewards and Settings, looking like `Code Mockup`.
- Server-enforced privacy: a personal login sees only its own data plus Family.
- Works on the wall kiosk, phones and desktop, at home and over Tailscale.
- Runs as a Home Assistant add-on, without Lovelace or its third-party cards.

- Feature parity with Skylight Calendar, including its paid Plus features (section 7a).

**Not in scope:** badge/XP gamification, licensed character themes, public internet access,
hosting multiple households.

**Failure looks like:** a new tab or second login on the kiosk, a calendar that is not a real
grid, data lost on restart, or one child able to change another's lists.

**Naming rule:** nothing in the new app is named "Family Hub" or "Skylight", or uses Skylight's
feature names or slogans. This covers screen text, code identifiers, file and folder names, the
add-on name and slug, domains and marketing. Internal documents may mention them to compare
features or to describe the old setup.

## 3. Approaches considered
| Approach | Trade-off |
|---|---|
| **A. App as a Home Assistant add-on with Ingress (chosen)** | Official, one HA login; needs Home Assistant OS |
| B. App on Proxmox behind `hass_ingress` | Third-party dependency |
| C. React panel over a custom integration | No frame, but tied to HA releases |

A first draft used a separate app with its own login inside a frame. It was rejected because
that login is unreliable in the Companion app.

## 4. Architecture
```
HA sidebar / Family button  ->  Ingress  ->  Family add-on (one container on the HA server)
                                            React UI <-> FastAPI <-> SQLite
                                                           |--> Google, Microsoft Graph, CalDAV
                                                           |--> HA notify API
```
- **Backend:** Python, FastAPI, SQLite in the add-on's `/data`. Ruff and pytest.
- **Frontend:** React + TypeScript + Tailwind from the mockup, standard Vite config. All
  URLs are relative so they work under the Ingress path.
- **Live updates:** the screen refreshes by itself and reconnects after sleep.
- **Code:** in `app/`. The existing integration in `custom_components/` is not changed. A separate add-on repository is
  the builder's choice if HA's repository layout requires it.

## 5. Home Assistant and Companion app
- Opens from the sidebar or a **Family** button. A **Home** button returns to the dashboard.
- Accepts connections only from the Ingress gateway (`172.30.32.2`). No exposed app port.
  The one other caller is the AI companion integration (section 7c), on a private listener.
- Remote use goes over the same Tailscale connection as HA itself.
- **Session expiry after sleep** (frontend issue 57069): fixed upstream in pull request
  57070, shipped in frontend `20261223.0`, expected in HA 2027.1. The app also treats a
  `401` as "reconnecting": it keeps the screen, retries, and never shows a sign-in form.

## 6. People and access
- **No app passwords.** HA signs the user in; Ingress passes the HA user id.
- **Member:** name, color, emoji avatar, birthdate (optional), features (Calendar, Lists,
  Chores), enabled flag, linked HA user. Maximum 8.
- **Family:** a built-in household entry with a shared calendar and lists. Not a person.
- **Kiosk:** its own HA user; sees everyone, with filter pills.
- **Personal:** sees own data and Family. An unlinked HA user sees Family only until linked.
- **Parent PIN:** set during setup (no default), 3-8 digits, stored hashed, locks out after
  repeated failures, unlock lasts 5 minutes. Changing it requires the old PIN, with a
  60-second window. Parent actions are checked on the server.
- **Roster changes** need the parent unlock. Disable hides and keeps data. Delete removes the
  member; their chores and rewards become Unassigned.

**Screen layouts** follow screen size; the account controls what is shown.

| Screen | Kiosk | Phone |
|---|---|---|
| Navigation | Tabs on top | Tabs at the bottom |
| Calendar | Bi-weekly or Month grid | Agenda by day with a small month picker |
| Lists | Wide, large touch targets | One full-width list |
| Chores | Children side by side | One child at a time |

No sideways scrolling, and no action that needs mouse hover.

## 7. Features
### Calendar
- **Day, Week, Bi-weekly, Month** and **Schedule** (list) views, previous/next, today
  highlighted. Grids are 7 columns.
- Filter pills per member, Family, Birthdays and Holidays. Colors editable in Settings.
- **Sources:** Google, Outlook (Microsoft Graph), and Apple or other CalDAV servers, one
  mapped calendar per member plus Family. Members without one get a local calendar. IMAP is
  email only and is not a calendar source. Each provider sits behind one common interface.
  - Sync every 5 minutes and after each write; resync fully when a sync token is rejected.
  - The Google project must be published "In production"; in "Testing" the sign-in expires
    after 7 days.
  - **To prove early:** completing each provider's sign-in from behind Ingress.
- **Add Event:** title, description, calendar, all-day, start, end, repeat (Daily, Weekly,
  Monthly, Annually, Every Weekday), reminders (weeks, days, hours, minutes).
- **Birthdays:** computed from birthdates; 29 February falls on 28 February in other years.
- **Holidays:** US and Philippines, from the Python `holidays` package.

### Reminders
- Keep the current `[[reminder:1d]]` / `[[reminder:2h30m]]` tags in event descriptions, so
  existing events still work. Several per event. All-day events are skipped.
- Record each sent reminder so it is sent once, including after a restart.
- Delivery through HA's notify service, mapped per member.

### Lists
- Per member: To-Do, Gift Ideas, Shopping, Packing, Custom (each selectable), plus Family.
- Add, check, delete. Family lists are editable by everyone.

### Chores and rewards
- Chore: name, points, frequency (daily, weekly, one-time), owner or Unassigned, optional
  weekdays. Reward: name, cost, owner or Unassigned.
- Claim, then a parent approves or denies. Denial requires a reason, shown to the child.
- Approval adds chore points or deducts reward cost; refused if points are insufficient.
- Parents can adjust points (never below zero). Every change is kept in a points history.
- Parents add, edit and delete chores and rewards behind the PIN.

### Settings and first run
- Members, colors, avatars, event colors, parent PIN, calendar connection, notify mapping,
  HA user links.
- A first-run setup screen, for an HA admin, creates the parent PIN and members.

## 7a. Skylight parity
| Feature | What we build |
|---|---|
| Calendar subscriptions | Read-only iCal links (covers Cozi, TeamSnap and public calendars) |
| Routines | Recurring checklists by time of day; choose which to show |
| Event countdowns | Birthdays, vacations, holidays and chosen events |
| Weather | From an HA weather entity; a setting, off by default |
| New-event alerts | Through HA notify |
| Parental lock | Optional PIN for adding, editing and deleting on the kiosk |
| Meal planning | Breakfast, lunch, dinner, snack; recipe box; ingredients to Shopping |
| Photo screensaver | Uploaded photos and short videos, on a schedule |
| Sleep mode | Screen dims or blanks between set hours |
| Import from email, photo, PDF | AI extraction; a person reviews before anything is saved |

Import is optional and off until configured. It sends family documents to an AI service and
costs money per use, so it needs the owner's own API key. The HA server is not expected to run the
model. An IMAP mailbox can feed it forwarded school emails.

## 7b. Keeping a product option open
The goal is that a standalone version could later compete with Skylight.
- Sign-in, notifications, weather and storage paths each sit behind their own interface. HA
  is one implementation; nothing else imports HA specifics.
- The same container runs outside HA with a different sign-in adapter (adapter not in v1).
- The name, design and artwork are our own, with no Skylight branding.
- Before selling: Google and Microsoft app verification, a privacy policy, licence review of
  dependencies, and legal advice on patents and trademarks.

## 7c. AI access (MCP)
AI apps reach family data through Home Assistant's built-in MCP Server. Control of the rest of
the house is already covered by that server and is not rebuilt here.
- A small companion integration, separate from the old one, adds a family tool set to the MCP
  Server and calls the add-on on the private Home Assistant network with a secret token. No port
  is published. The app's rules stay in the add-on, so its own MCP server can be added later
  for use without HA.
- Sign-in is Home Assistant's OAuth. The MCP Server requires an administrator account by
  default, and we keep that, so this is for parents.
- **Read-only by default.** Adding events and list items is a separate setting, off at first.
- **No parent actions:** no chore or reward approval, points changes, deletes or member changes.
- **Calendar and list text is untrusted.** It can carry hidden instructions, for example in an
  outside invite. Family tools and device control use separate connections
  (the family tool set has its own URL).
- **To prove first:** that an integration can add this tool set, and whether it can tell the
  add-on which person is asking.

## 8. Approved changes to today's rules
1. **Claim limits.** Today a chore can be claimed again at any time, so it can earn points
   repeatedly. Approved: daily once a day, weekly once a week, one-time once.
2. **Unassigned chores.** Today approval awards nobody. Approved: record who claimed it and
   give that child the points.
3. **Weather.** The original plan ruled it out; parity brings it back as an off-by-default
   setting.
4. **Badge card.** The mockup shows a "QuarterMaster" badge with no rules behind it.
   Approved: leave it out of v1.
5. **Anniversaries and School colors.** The mockup lists them with no data source. Proposed:
   an optional category on events that selects the color.
6. **Editing events.** Not in the original spec. Approved: include edit and delete, since a
   calendar app without them sends you back to Google Calendar.

## 9. Data, security, cutover
- The mockup's sample data holds real names, appointments and an address. **Replace it with
  fictional data before any of it is committed**; this repo is pushed to GitHub.
- Secrets and tokens live in the add-on's data, never in git. HA backups include them,
  so backups must be encrypted.
- One-time import from HA: members, chores, rewards, points and list items.
- The current integration stays installed until the app passes acceptance.

## 10. Milestones (each ends with a working demo)
0. Proof: placeholder add-on on the HA server showing the signed-in HA user, on the kiosk and on a
   phone over mobile data. Reopen after 20 minutes in the background, before and after the HA
   2027.1 update. Prove the Google sign-in.
1. Foundation: database, HA user linking, PIN, members, both layouts.
2. Calendar: Google, then Outlook and CalDAV; Add/Edit Event, birthdays, holidays.
3. Lists.
4. Chores and rewards.
5. Settings and first-run setup.
6. Reminders, HA import, cutover.
7. Routines, countdowns, weather, alerts, iCal links, parental lock.
8. Meal planning.
9. Screensaver and sleep mode.
10. Import from email, photo and PDF.
11. AI access (section 7c). It may be moved earlier, to any point after milestone 6.

Acceptance for every milestone: tests and Ruff pass, **and** it is checked on the real kiosk
and phone. Data survives a restart.

## 11. Left to the builder
Database schema, API routes, library choices within the stack above, and the screens the
mockup lacks (login, setup, event form, chore and reward editors), in the mockup's style.
