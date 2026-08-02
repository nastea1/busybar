# BarPilot

An **unofficial, single-file web app** for controlling a BUSY Bar® over its local HTTP API.
Everything lives in one `barpilot.html` — no install, no server, no build step, no dependencies.
Double-click it on Windows or macOS and it talks straight to your bar.

[![Release](https://img.shields.io/github/v/release/nastea1/barpilot)](https://github.com/nastea1/barpilot/releases/latest) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

![Animations gallery](docs/animations.png)

> **Not affiliated.** BarPilot is an independent community project. It is not affiliated with,
> endorsed by, or sponsored by Flipper Devices Inc. "BUSY Bar" is a product of Flipper Devices;
> it is referenced here only to describe compatibility.

## Why

The official apps are limited (and there's no Windows app at all), but the device ships a
full local HTTP API with permissive CORS — which means a plain HTML file opened from disk can
drive every feature. BarPilot covers **all 53 API endpoints**, then keeps going: meeting mode,
pixel art, a 92-animation gallery, playlists, and a raw API console.

## Quick start

1. Download [`barpilot.html`](barpilot.html) (or grab it from the latest release).
2. Double-click it — it opens in your browser (Chrome, Edge, Firefox, Safari).
3. Put your bar's IP in the **Device** field (USB networking or Wi-Fi both work).
   The dot goes green when it's connected.

If your browser is picky about `file://` pages, serve the folder instead:
`python3 -m http.server` → http://localhost:8000/barpilot.html

## What's inside

![Quick Status — meetings, presets, custom messages, the ticker with its stamp picker, weekly schedule and night mode](docs/quick-status.png)

| Section | Covers |
|---|---|
| Quick Status | **ticker** (rotating message board + live crypto prices, per-message colors + stamps + animated stamps), **weekly busy schedule** (recurring auto-meeting blocks), **night mode** (dim / display-off / away-message on a timer or nightly schedule), one-click presets (ON AIR / FOCUS / DND / BACK AT…), scrolling messages, **meeting mode** (flashing red banner + live countdown + blinking LED, pickable banner text), END BUSY reset, desktop shortcut generator (`.cmd` / `.command`) |
| Dashboard | device / firmware / system / power status, log dump |
| Timer | start/pause/resume/stop sessions (simple, infinite, interval), both timer profiles, raw snapshot JSON |
| Draw | full canvas composer: text, rectangles, images, animations, countdowns; priority, LED blink, JSON mode; audio; asset upload |
| Pixel Art | paint on a 72×16 or 80×80 grid, import & auto-fit images (animated GIFs become animation frames automatically on Chrome/Edge), **159 stamps in 8 categories**, a 5×7 pixel-font text stamper, ASCII-art import/export |
| Animations | **92 built-in animations** with live-preview gallery — 64 full-bar scenes (space, aquarium, city, weather, cats, dogs, lizards, memes…) + 28 sprite loops. Play/stop, 2–8 fps, clock overlay, periodic clock breaks, **rotation playlists** with seamless switches and **skip controls** (buttons, mouse wheel on the now-playing chip, arrow keys). Worker-driven, so background tabs keep animating. **Physical-switch aware**: flip the bar's mode switch off OFF and overlays yield instantly; flip back and they resume |
| Games | Snake and Pong played live on the bar with your keyboard (priority 70), **score shown on the bar itself** (snake: top-right apple count · pong: digits flanking the net), local preview canvas |
| Claude | **Ask Claude** — questions from the app, answers scroll on the bar (claude-opus-5, your own API key). **Usage monitor** — gauges on the bar in your color (default Claude orange) from three sources: this app's own usage, **your Claude Pro/Max plan** (a tiny downloadable Python helper serves rolling 5-hour / weekly totals from Claude Code's local transcripts — and if you optionally hand it your Claude Code OAuth token, your official plan percentages; browsers can't call claude.ai cross-origin, hence the helper), or the Anthropic Admin API (org-wide) |
| Scenes | save Draw payloads as named scenes, replay/export/import, daily scheduler |
| Screen | live view of both displays, PNG snapshots, big-screen LED mirror, raw status WebSocket monitor |
| Input | virtual remote (all 10 keys) + keyboard control — entering the section auto-pauses overlays so the bar's own menus are visible |
| Storage | browse `/ext`, upload/download/rename/delete, mkdir, usage |
| Settings / Time / Wi-Fi / BLE | name, brightness, volume, API access mode, clock sync (**automatic on connect** — a drifted bar clock skews device-rendered countdowns), timezone picker, Wi-Fi scan/connect with radio-state guidance, BLE pairing |
| Smart Home | Matter pairing with scannable QR (self-contained QR encoder) + manual code — auto-retries the Matter stack's 503 warm-up, shows live commissioning status, diagnoses Wi-Fi-related blocks; emulated switch |
| Account / Updater | cloud link with PIN, MQTT backend config, firmware check/install/upload with progress |
| Console | raw request builder for every endpoint, request log, copy-as-curl |

Destructive actions always ask for confirmation first.

## Recent fixes (v1.13)

- **The bar's physical mode switch now controls BarPilot.** Flip it anywhere off OFF and
  overlays (animation, ticker, meeting banner) yield instantly so the bar's own cards and
  menus are actually visible; flip back to OFF and everything resumes where it was. The
  status WebSocket streams slider positions (enum confirmed against the official busy-lib
  schema) — BarPilot listens while it has something on screen.
- **🖐 manual hold** on the now-playing chip: one tap hands you the bar (menus and buttons
  work), a second tap — or 5 minutes — resumes. It holds every open tab at once, and a
  second BarPilot tab now warns you that two pages fight over one bar.
- **Auto-yield watchdog**: when the bar's own UI takes the screen (menus, sessions, cards),
  the firmware rejects draws — BarPilot notices the rejection storm, backs off, and quietly
  probes until the screen frees up, then restores everything (including a full meeting redraw).
- **Meeting countdowns read exactly right.** The bar renders countdowns against its own
  clock, which drifts (8 s behind when discovered — "15 min" showed 15:00:05+). BarPilot now
  measures the skew per meeting and auto-syncs the bar's clock once per page load.
- **Matter pairing** auto-retries the stack's 503 warm-up, polls live commissioning status,
  and says plainly when pairing is blocked by the bar's Wi-Fi state.
- **Wi-Fi scanning** now explains itself: the radio can only scan while cleanly
  disconnected — the button checks the radio state and guides instead of failing cryptically.
- The usage helper now fetches **official Claude plan percentages** automatically from your
  existing Claude Code sign-in (no key pasting); a **mini remote** page (big touch buttons,
  phone-friendly) can be generated from Desktop shortcuts.

## Known issues (pending)

- **The bar's Wi-Fi stack can wedge** (observed on fw 1.1.1): stuck on "connecting" even from
  a cold boot, `Command timed out` on scan/disconnect, and the Matter stack then answers 503
  (it can't bind while the radio churns). One observed wedge survived forgetting the network
  *and* multiple power cycles — investigation ongoing, upstream reports filed. There is no
  reboot API, so recovery is physical.
- Matter commissioning additionally requires the phone and the bar on the same network
  segment (mDNS discovery — VLANs block it without a reflector).
- The scroll wheel and up/down keys emit nothing observable to clients — only the mode
  switch and OK/BACK/START buttons are streamed. BarPilot offers on-page skip controls
  instead; a firmware feature request is filed.

## Straight off the bar

Real frames captured from the device over the API (`/api/screen`):

| | |
|---|---|
| ![ticker with scrolling text and two animated icons](docs/bar-ticker.png)<br>ticker — scrolling text + two animated icons, placed where you type them | ![night mode faint clock](docs/bar-night.png)<br>night mode — faint clock, every other LED off |
| ![snake with its score drawn on the bar](docs/bar-snake.png)<br>snake — apple count on the bar itself | ![the this-is-fine scene](docs/bar-fine.png)<br>"this is fine" — one of 92 built-in animations |

## Stamps

![Stamp packs — 159 stamps in 8 categories](docs/stamps.png)

## Firmware quirks worth knowing (observed on 1.1.1)

Learned the hard way, verified against a real device:

- While **any timer session runs**, the bar rejects *all* canvas drawing (every priority,
  even 100) with `Not drawn due to low priority`.
- Sessions/cards started **on the device itself** don't appear in `/api/busy/snapshot` and
  can't be stopped via the API. Open on-device menus also block drawing.
- Turning the **emulated smart-home switch ON** makes the bar start its own timer-profile
  session — which then blocks drawing (see above).
- An active canvas overlay blocks other draws at the same or lower priority — only strictly
  higher wins (the spec's "equal priority overrides" was not observed).
- Re-sending a scrolling text element **restarts its scroll** — send it once and animate
  other elements around it.
- `/api/screen` returns base64 of **raw pixels** despite its `image/bmp` content type:
  front = 72×16 RGB888 (BGR byte order!), back = 80×80 8-bit grayscale.
- The **brightness setting** (`/api/display/brightness`) is accepted and stored but **visibly does
  nothing** — dimming has to be done by drawing darker pixels (night mode owns the screen and does
  exactly that).
- Apps **don't composite**: whichever app has the highest priority owns the whole display; anything
  below it is fully hidden (not blended). A translucent overlay can never dim another app's content.
- BarPilot layers its overlays deliberately: animations 55 < quick messages 60 < meeting 95.

## Notes

- Settings persist per browser via `localStorage` (device address, API key, playlists…).
- The API key (only needed in "key" access mode) is stored in plain text — fine for a LAN
  gadget, don't reuse a secret you care about.
- Built and live-tested against firmware **1.1.1** (API 25.0.0). The Console can call
  anything a future firmware adds.

## Going further — official client libraries

BarPilot is deliberately one dependency-free HTML file: nothing to install, nothing to
supply-chain-attack. If you want to script the bar from real code, the official clients are
the right tool — **pin exact versions and verify checksums**:

| | package | pinned, hash-verified install |
|---|---|---|
| Python | [`busylib` 1.0.0](https://pypi.org/project/busylib/) ([docs](https://busylib.readthedocs.io)) — sync/async clients, pydantic element models, WS state stream | `printf 'busylib==1.0.0 --hash=sha256:7f7a4079e028d9f6280f859ec155cb724f049bf473abf14303b26b539dbb312c --hash=sha256:b0a91f7f66015a9f7f91dc180203c28056e7b354cc7b44b3598840b8b0b07a2b\n' > requirements.txt && pip install --require-hashes -r requirements.txt` |
| JS / TS | [`@busy-app/busy-lib` 0.17.0](https://www.npmjs.com/package/@busy-app/busy-lib) — typed openapi-fetch client, WS state stream, WebGL2 renderer, browser-capable ESM | `npm install --save-exact @busy-app/busy-lib@0.17.0` (lockfile integrity `sha512-N8x54N0sgrxKa0YSnA7BTBB4Hg0EXBH+TBtRgoHXJJTP+88QUw+nLwVaJL2PYRWIVxZZneKKmif+21twjskAOQ==`) |

The **Draw** section can export your composed canvas as a ready-to-run `barpilot-draw.py`
pinned to busylib 1.0.0. BarPilot itself never imports these libraries at runtime — a local
page pulling remote code would undo the zero-dependency security model.

## License & contributing

MIT — free to use, modify, and share **with attribution**. If you build something on top
of it, a credit and a link back here are appreciated, and contributions (PRs, firmware
quirk reports, new stamps and scenes) are very welcome.
