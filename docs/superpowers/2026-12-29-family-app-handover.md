# Handover: Family Dashboard app

## Your job now
1. Read, in this order:
   - `docs/superpowers/specs/2026-12-29-family-app-design.md` (approved; it wins over older docs)
   - `CLAUDE.md`
   - `C:\Users\philt\CLAUDE_FOLDER\Family Dashboard Mockups\Code Mockup` (visual reference)
2. Write an implementation plan for **milestone 0 only** (use superpowers:writing-plans) in
   `docs/superpowers/plans/`. Wait for Phillip's approval before writing code.
3. Plan each later milestone after the one before it is accepted.

## Milestone 0: what must be proven
- A placeholder add-on installs on the live HA server (HA OS 18.4, a Proxmox VM) and shows the signed-in HA user
  through Ingress.
- It works on the wall kiosk and in the Companion app over mobile data with Tailscale.
- It recovers after 20 minutes in the background. Repeat after HA 2027.1.
- Google sign-in can be completed from behind Ingress.

If any of these fails, stop and report. Do not work around it silently.

## Watch out
- **The Docker test bench cannot run add-ons** (it is HA Container). Test logic locally, but
  Ingress needs the live HA server (HA OS in a Proxmox VM).
- **The HA server runs the live home.** Ask before installing or restarting anything, and take an HA
  backup first.
- Any local stand-in for the Ingress user headers must be impossible to enable in the add-on.
- **The working tree already had uncommitted changes** to `CLAUDE.md`, avatars, the background
  and screenshots before this design work. Do not commit, revert or stage them without asking.
  `docs/` is new and uncommitted; `*.bak` there is a backup, not for commit.
- **The mockup holds real names, appointments and an address.** Use fictional data only.
- Never put secrets or tokens in git.
- `custom_components/` stays unchanged until cutover.
- Naming rule (design, section 2): no "Family Hub" or "Skylight" naming in the new app.
- Check current Home Assistant developer docs for add-ons (now called Apps) and Ingress
  before relying on memory.

## How Phillip works
- Back up or record a file's state before changing it.
- Explain reasoning before code. Comment code properly. Prefer the simplest approach.
- Python formatted and linted with Ruff.
- Point out flaws and suggest better ways.
- Keep answers short. For setup and troubleshooting, give one step and wait for the result.
- Commands he must run in Windows Terminal: one line each, no continuation characters.
- Passing tests are not enough: validate end to end on the real kiosk and phone.
