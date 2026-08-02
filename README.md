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
pixel art, a 73-animation gallery, playlists, and a raw API console.

## Quick start

1. Download [`barpilot.html`](barpilot.html) (or grab it from the latest release).
2. Double-click it — it opens in your browser (Chrome, Edge, Firefox, Safari).
3. Put your bar's IP in the **Device** field (USB networking or Wi-Fi both work).
   The dot goes green when it's connected.

If your browser is picky about `file://` pages, serve the folder instead:
`python3 -m http.server` → http://localhost:8000/barpilot.html

## What's inside

![Quick Status](docs/quick-status.png)

| Section | Covers |
|---|---|
| Quick Status | one-click presets (ON AIR / FOCUS / DND / BACK AT…), scrolling messages, **meeting mode** (flashing red banner + live countdown + blinking LED, pickable banner text), END BUSY reset, desktop shortcut generator (`.cmd` / `.command`) |
| Dashboard | device / firmware / system / power status, log dump |
| Timer | start/pause/resume/stop sessions (simple, infinite, interval), both timer profiles, raw snapshot JSON |
| Draw | full canvas composer: text, rectangles, images, animations, countdowns; priority, LED blink, JSON mode; audio; asset upload |
| Pixel Art | paint on a 72×16 or 80×80 grid, import & auto-fit images, **159 stamps in 8 categories**, a 5×7 pixel-font text stamper, ASCII-art import/export |
| Animations | **73 built-in animations** with live-preview gallery — 45 full-bar scenes + 28 sprite loops. Play/stop, 2–8 fps, clock overlay, periodic clock breaks, **rotation playlists** with seamless switches. Worker-driven, so background tabs keep animating |
| Scenes | save Draw payloads as named scenes, replay/export/import, daily scheduler |
| Screen | live view of both displays, PNG snapshots, big-screen LED mirror, raw status WebSocket monitor |
| Input | virtual remote (all 10 keys) + keyboard control |
| Storage | browse `/ext`, upload/download/rename/delete, mkdir, usage |
| Settings / Time / Wi-Fi / BLE | name, brightness, volume, API access mode, clock sync, timezone picker, Wi-Fi scan/connect, BLE pairing |
| Smart Home | Matter pairing with scannable QR (self-contained QR encoder) + manual code, emulated switch |
| Account / Updater | cloud link with PIN, MQTT backend config, firmware check/install/upload with progress |
| Console | raw request builder for every endpoint, request log, copy-as-curl |

Destructive actions always ask for confirmation first.

## Stamps

![Stamp packs](docs/stamps.png)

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
- BarPilot layers its overlays deliberately: animations 55 < quick messages 60 < meeting 95.

## Notes

- Settings persist per browser via `localStorage` (device address, API key, playlists…).
- The API key (only needed in "key" access mode) is stored in plain text — fine for a LAN
  gadget, don't reuse a secret you care about.
- Built and live-tested against firmware **1.1.1** (API 25.0.0). The Console can call
  anything a future firmware adds.

## License & contributing

MIT — free to use, modify, and share **with attribution**. If you build something on top
of it, a credit and a link back here are appreciated, and contributions (PRs, firmware
quirk reports, new stamps and scenes) are very welcome.
