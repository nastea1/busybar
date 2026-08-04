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

Light and dark themes and two colour-blind palettes are in the top bar. BarPilot checks for new releases daily — a green **⬆** chip appears in the top bar when
one is out, and clicking it updates in place (Chrome/Edge) or downloads the new file.
Settings live in your browser and survive updates.

## What's inside

![Quick Status — meetings, presets, custom messages, the ticker with its stamp picker, weekly schedule and night mode](docs/quick-status.png)

| Section | Covers |
|---|---|
| Quick Status | **ticker** (rotating message board + live crypto prices, per-message colors + stamps + animated stamps), **weekly busy schedule** (recurring auto-meeting blocks), **night mode** (dim / display-off / away-message on a timer or nightly schedule), **fully configurable one-click presets** (text, icon, colour, flashing, LED, duration, on-bar icon — ON AIR / FOCUS / DND / AVAILABLE / COME IN / ON A CALL / BACK AT…), scrolling messages, **meeting mode** (flashing red banner + live countdown + blinking LED, pickable banner text), END BUSY reset, desktop shortcut generator (`.cmd` / `.command`) |
| Calendar | **ICS calendar feeds → automatic meeting mode**: Google, Outlook / Microsoft 365 (incl. **Teams** meetings), iCloud, Fastmail, Calendly, 8x8/Zoom-synced events — the bar goes BUSY when events start (configurable lead, event title as banner, duration cap; daily/weekly recurrence). **On-call hook**: auto-BUSY while you're actually in a call — Windows watches the OS mic/camera-in-use flags (any call app; implemented, not yet field-tested), macOS reads ControlCenter's sensor attributions (any app using mic/camera), and a local webhook (`curl 127.0.0.1:8765/hook?state=on`) wires up everything else (Stream Deck, Shortcuts, watchers). Banner text, display flash and LED blink are configurable. Feeds and call state go through the local helper — providers block direct browser fetches |
| Dashboard | device / firmware / system / power status, log dump |
| Timer | start/pause/resume/stop sessions (simple, infinite, interval), both timer profiles, raw snapshot JSON |
| Draw | full canvas composer: text, rectangles, images, animations, countdowns; priority, LED blink, JSON mode; audio; asset upload |
| Pixel Art | paint on a 72×16 or 80×80 grid, import & auto-fit images (animated GIFs become animation frames automatically on Chrome/Edge), **231 stamps in 10 packs**, a 5×7 pixel-font text stamper, ASCII-art import/export |
| Animations | **92 built-in animations** with live-preview gallery — 64 full-bar scenes (space, aquarium, city, weather, cats, dogs, lizards, memes…) + 28 sprite loops. Play/stop, 2–8 fps, clock overlay, periodic clock breaks, **rotation playlists** with seamless switches and **skip controls** (buttons, mouse wheel on the now-playing chip, arrow keys). Worker-driven, so background tabs keep animating. **Physical-switch aware**: flip the bar's mode switch off OFF and overlays yield instantly; flip back and they resume |
| Games | Snake, Pong, **Tetris, Breakout, Space Invaders, Frogger and Simon** played live on the bar with your keyboard (priority 70), **score shown on the bar itself** (snake: top-right apple count · pong: digits flanking the net), local preview canvas |
| Claude | **Ask Claude** — questions from the app, answers scroll on the bar (claude-opus-5, your own API key). **Usage monitor** — gauges on the bar in your color (default Claude orange) from three sources: this app's own usage, **your Claude Pro/Max plan** (a tiny downloadable Python helper serves rolling 5-hour / weekly totals from Claude Code's local transcripts — and if you optionally hand it your Claude Code OAuth token, your official plan percentages; browsers can't call claude.ai cross-origin, hence the helper), or the Anthropic Admin API (org-wide) |
| Scenes | save Draw payloads as named scenes, replay/export/import, daily scheduler |
| Screen | live view of both displays, PNG snapshots, big-screen LED mirror, raw status WebSocket monitor |
| Input | virtual remote (all 10 keys) + keyboard control — entering the section auto-pauses overlays so the bar's own menus are visible |
| Storage | browse `/ext`, upload/download/rename/delete, mkdir, usage |
| Settings / Time / Wi-Fi / BLE | name, brightness, volume, API access mode, clock sync (**automatic on connect** — a drifted bar clock skews device-rendered countdowns), timezone picker, Wi-Fi scan/connect with radio-state guidance (**currently broken by a firmware Wi-Fi wedge — see Known issues**), BLE pairing |
| Smart Home | Matter pairing with scannable QR (self-contained QR encoder) + manual code — auto-retries the Matter stack's 503 warm-up, shows live commissioning status, diagnoses Wi-Fi-related blocks; emulated switch (**pairing currently blocked by the firmware Wi-Fi wedge — see Known issues**) |
| Account / Updater | cloud link with PIN, MQTT backend config, firmware check/install/upload with progress — **bundles are inspected before upload** (target, security flags, radio-firmware replacement) and refused if incompatible |
| Console | raw request builder for every endpoint, request log, copy-as-curl |
| Troubleshooter | guided checks — connection, API access, power, firmware, display control, Wi-Fi, local helper — with the fix for each and buttons that apply it |

Destructive actions always ask for confirmation first.

## Recent fixes (v1.18)

- **Status presets are fully configurable.** Each preset has its own text, icon, colour,
  **flash display**, **blink LED**, duration and an optional **icon drawn on the bar** —
  edited in place under *⚙ customise*. Add your own, remove ones you don't use, reset to
  defaults. Bar text is centred (and centred in the space beside an icon). New defaults:
  **AVAILABLE**, **COME IN** (waving hand on the bar) and **ON A CALL** (headset, flashing).
- **Five more retro games**: Tetris, Breakout, Space Invaders, Frogger and Simon, all
  written for the 72×16 layout with the score drawn on the bar — seven games total.
- **231 stamps in 10 packs** (was 159): new emoticon, gesture/symbol and work/status packs,
  available in Pixel Art, the ticker and the preset icon picker.
- **Troubleshooter** (new section): eight ordered checks — address, reachability, API
  access, power, firmware, display control, Wi-Fi and the local helper — each with a plain
  explanation of what to do next and a button that does it where possible.
- **Light and dark themes**, plus two **colour-blind palettes** (deuteran/protan and
  tritan) that stop status colours relying on red-versus-green. Every status keeps its
  text label, so colour is never the only signal.
- **BarMetal features are shown, not hidden, on stock firmware** — greyed out with a note
  explaining what the firmware adds and how to install it.
- Night mode's "display off" always draws black rather than setting the panel brightness
  to zero: a stored zero survives reboots and hides the device's own menus, which makes a
  bar look bricked.

Earlier releases: see the [release notes](https://github.com/nastea1/barpilot/releases).
## Known issues (pending)

- **The bar's Wi-Fi stack can wedge** (stock fw 1.1.1): stuck on "connecting" even from a cold
  boot, `Command timed out` on scan/disconnect, and the Matter stack then answers 503 (it can't
  bind while the radio churns). One observed wedge survived forgetting the network, multiple
  power cycles, a full Wi-Fi clear and a bootloader recovery. Root-caused to an unbounded wait
  in the firmware's Wi-Fi service — **fixed in [BarMetal](https://github.com/nastea1/barmetal)**,
  which also adds the software reboot the stock firmware lacks. On stock firmware there is no
  reboot API, so recovery is physical (see the unbricking cheatsheet).
- Even on BarMetal, a radio that has failed may still not scan: that fix lives in the Wi-Fi
  co-processor firmware, which requires vendor signing. BarMetal keeps the device responsive
  and self-healing rather than bricked.
- Matter commissioning additionally requires the phone and the bar on the same network
  segment (mDNS discovery — VLANs block it without a reflector).
- The scroll wheel and up/down keys emit nothing observable to clients — only the mode
  switch and OK/BACK/START buttons are streamed. BarPilot offers on-page skip controls
  instead; a firmware feature request is filed.

## Unbricking cheatsheet (undocumented, discovered the hard way)

The bar is battery-backed, so **unplugging it never resets it** — a crashed or
bootloader-stuck bar just sits there. The physical controls that actually matter:

| Action | How |
|---|---|
| Power **off** | hold the OK / spin-dial button ~15 s |
| Power **on** | hold BACK ~5 s |
| Enter the bootloader (STM32 DFU) | hold OK + BACK together |
| **Exit** the bootloader without flashing | hold OK for 10–15 s — or, from a computer: `dfu-util -d 0483:df11 -a 0 -s 0x08000000:leave` (it may print a `get_status` error — the bar still boots seconds later) |

If the screen says "System error — restart device": power off (OK 15 s), then power
on (BACK 5 s). There is no reboot API.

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
