# Milestone 0 results

No real names here: write "parent", "child" or "kiosk".

| # | Proof | Device | HA version | Result | Seconds to recover | Notes |
|---|---|---|---|---|---|---|
| 1 | App installs, log is clean, HA and the current dashboard still work | HA server | 2026.12.3 | Pass (2026-12-30) | n/a | App 0.0.1. Encrypted HA backup and Proxmox backup taken first |
| 2 | Correct user shown, same tab, no second login | Kiosk | 2026.12.3 | Blocked | n/a | Kiosk touchscreen destroyed by a power event, reported 2026-12-30. Needs the replacement |
| 3 | Same, on mobile data with Tailscale, not an administrator | Phone (Companion app) | 2026.12.3 | Pass (2026-12-30) | n/a | Android |
| 4 | Same, as a different user | Desktop browser | 2026.12.3 | Pass (2026-12-30) | n/a | Parent account. Kiosk and phone must use other accounts |
| 5 | Back by itself after 20 minutes, twice (90 s or less) | Kiosk | 2026.12.3 | Blocked | | Waiting for the replacement kiosk, see 2 |
| 6 | Back by itself after 20 minutes, twice (90 s or less) | Phone | 2026.12.3 | Pass (2026-12-30) | 0, 0 | Android. On-screen values. 0 means under half a second, so the session had probably not expired; slow recovery was not exercised |
| 7 | "Reconnecting", then normal, after an app restart | Kiosk | 2026.12.3 | Blocked | | Waiting for the replacement kiosk, see 2 |
| 8 | Google sign-in completed | Desktop and phone | 2026.12.3 | | n/a | |
| 9 | Google still connected after an app restart | HA server | 2026.12.3 | | n/a | |
| 10 | Google still connected 8 days later | HA server | | | n/a | |
| 11 | Repeat 2 to 6 after the HA 2027.1 update (30 s or less) | All | | | | |

Checked on the PC first: backend and page tests pass, the image builds, and on a network
like the Supervisor's the gateway gets the page while another container gets 403.
