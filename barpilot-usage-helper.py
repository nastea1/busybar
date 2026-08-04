#!/usr/bin/env python3
# BarPilot helper - one small local server, three jobs:
#   /        Claude usage: transcript token totals + OFFICIAL plan percentages
#            via your existing Claude Code sign-in (see discovery order below)
#   /ics     fetches calendar ICS feeds for the page (providers send no CORS)
#            GET /ics?url=https://...   - the URL is only ever sent to the provider
#   /app     serves barpilot.html over http://127.0.0.1:8765/app. Browsers treat
#            localhost as a secure origin, which some builds do not do for file://
#            pages, and Web Bluetooth needs a secure origin.
#   /hook    on-call webhook: GET/POST /hook?state=on|off[&label=..][&minutes=N]
#   /state   {hook, oncall} - oncall auto-detection: Windows = OS mic/camera
#            in-use flags (any call app); macOS = ControlCenter sensor
#            attributions from the system log (any app using mic/camera) + Zoom
# Token discovery for plan percentages:
#   1. BARPILOT_TOKEN env var  2. file path as first argument
#   3. macOS Keychain "Claude Code-credentials"  4. ~/.claude/.credentials.json
# Serves http://127.0.0.1:8765 - leave it running; Ctrl-C stops it.
import json, os, sys, time, glob, calendar, threading, subprocess, urllib.request, urllib.parse
from http.server import HTTPServer, ThreadingHTTPServer, BaseHTTPRequestHandler

# Bumped whenever a route is added. BarPilot compares this against the version it
# needs and tells you to re-download the helper instead of failing silently.
HELPER_VERSION = 29

# Where a downloaded barpilot.html might be sitting. The newest one wins, so grabbing
# an update into Downloads is enough - no need to overwrite the copy by the helper.
APP_ROOTS = [os.path.dirname(os.path.abspath(__file__)), os.getcwd(),
             os.path.expanduser('~/Downloads'), os.path.expanduser('~/Desktop')]

def find_app_files():
    out = []
    seen = set()
    for root in APP_ROOTS:
        f = os.path.realpath(os.path.join(root, 'barpilot.html'))
        if f in seen: continue
        seen.add(f)
        if os.path.isfile(f):
            try: out.append((os.path.getmtime(f), f))
            except OSError: pass
    out.sort(reverse=True)
    return out
CLAUDE = os.path.expanduser(os.path.join('~', '.claude', 'projects'))
# Home directory, not next to the script. Sitting beside the helper meant that
# downloading a new copy to a different folder silently orphaned every setting - the
# calendars, the custom sounds, all of it - and looked exactly like settings never
# transferring at all.
SETTINGS_PATH = os.path.join(os.path.expanduser('~'), '.barpilot-settings.json')
_SETTINGS_OLD = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'barpilot-settings.json')
if not os.path.exists(SETTINGS_PATH) and os.path.exists(_SETTINGS_OLD):
    try:
        with open(_SETTINGS_OLD, encoding='utf-8', errors='replace') as _f_in:
            _migrated = _f_in.read()
        with open(SETTINGS_PATH, 'w', encoding='utf-8') as _f_out:
            _f_out.write(_migrated)
        print('moved your saved settings to ' + SETTINGS_PATH)
    except Exception:
        pass                     # never let a legacy file stop the helper from starting
_cache = {'t': 0, 'data': None}
HOOK = {'active': False, 'label': '', 'until': 0}
def _from_json(raw):
    try: return (json.loads(raw).get('claudeAiOauth') or {}).get('accessToken') or None
    except ValueError: return raw.strip() or None
def user_token():
    tok = os.environ.get('BARPILOT_TOKEN', '').strip()
    if tok: return tok
    if len(sys.argv) > 1:
        try: return _from_json(open(sys.argv[1]).read())
        except OSError: pass
    if sys.platform == 'darwin':
        try:
            raw = subprocess.run(['security', 'find-generic-password', '-s', 'Claude Code-credentials', '-w'],
                                 capture_output=True, text=True, timeout=15).stdout.strip()
            if raw: return _from_json(raw)
        except Exception: pass
    try: return _from_json(open(os.path.expanduser(os.path.join('~', '.claude', '.credentials.json'))).read())
    except OSError: return None
def fetch_plan():
    tok = user_token()
    if not tok: return None
    try:
        req = urllib.request.Request('https://api.anthropic.com/api/oauth/usage',
            headers={'Authorization': 'Bearer ' + tok, 'anthropic-beta': 'oauth-2025-04-20'})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None
def compute():
    now = time.time()
    if _cache['data'] and now - _cache['t'] < 60: return _cache['data']
    s5, d1, w7 = now - 5*3600, now - 86400, now - 7*86400
    out = {'session_tokens':0,'today_tokens':0,'week_tokens':0,'session_reqs':0,'today_reqs':0,'week_reqs':0,'source':'claude-code-transcripts'}
    for f in glob.glob(os.path.join(CLAUDE, '**', '*.jsonl'), recursive=True):
        try:
            if os.path.getmtime(f) < w7: continue
            with open(f, errors='ignore') as fh:
                for line in fh:
                    if '"usage"' not in line: continue
                    try: j = json.loads(line)
                    except Exception: continue
                    ts = j.get('timestamp'); u = (j.get('message') or {}).get('usage')
                    if not ts or not u: continue
                    try: t = calendar.timegm(time.strptime(ts[:19], '%Y-%m-%dT%H:%M:%S'))
                    except Exception: continue
                    tok = (u.get('input_tokens') or 0) + (u.get('output_tokens') or 0)
                    if t > w7: out['week_tokens'] += tok; out['week_reqs'] += 1
                    if t > d1: out['today_tokens'] += tok; out['today_reqs'] += 1
                    if t > s5: out['session_tokens'] += tok; out['session_reqs'] += 1
        except OSError: pass
    out['plan'] = fetch_plan()
    if out['plan']: out['source'] = 'anthropic-oauth-usage + transcripts'
    _cache.update(t=now, data=out)
    return out
_macmic = {'t': 0.0, 'active': False, 'srcs': [], 'seeded': False}
def mac_mic_detect():
    now = time.time()
    if now - _macmic['t'] < 4:
        return list(_macmic['srcs']) if _macmic['active'] else []
    _macmic['t'] = now
    # ControlCenter logs "Sorted active attributions" ONLY when the set of apps using
    # the microphone CHANGES - it is an edge-triggered event, not a heartbeat. So the
    # right model is: a short window to catch new events, and STICKY state in between.
    # A quiet window means "nothing changed", never "nothing is recording" - treating
    # quiet as idle cleared the banner minutes into every long call, which is the bug
    # that broke Zoom and Teams detection on the Mac in 1.25.
    look = '25s' if _macmic['seeded'] else '10m'
    try:
        out = subprocess.run(['log', 'show', '--last', look, '--style', 'compact', '--predicate',
            'subsystem == "com.apple.controlcenter" AND eventMessage CONTAINS "Sorted active attributions"'],
            capture_output=True, text=True, timeout=25).stdout
        lines = [l for l in out.splitlines() if 'Sorted active attributions' in l]
        if lines:
            last = lines[-1]
            mics = []
            for tag in ('[mic] ', '[cam] '):
                idx = 0
                while True:
                    k = last.find(tag, idx)
                    if k < 0: break
                    end = last.find(' (', k)
                    if end > k: mics.append(last[k + len(tag):end].strip())
                    idx = k + len(tag)
            _macmic['active'] = bool(mics)
            _macmic['srcs'] = sorted(set(mics))
        # no lines = no CHANGE in the window; the previous state stands. The end of a
        # call always logs its own attribution line (with the app gone), and the
        # if-branch above clears from that.
        _macmic['seeded'] = True
    except Exception: pass
    return list(_macmic['srcs']) if _macmic['active'] else []
# Windows: an app can leave the microphone flagged in use after a call. Report how long
# the flag has been set so the page can show it, rather than silently pretending.
_win_since = {'t': 0.0, 'on': False}
# raw ConsentStore rows from the last scan, per device - served by /state?debug=1 so a
# missed call can be diagnosed from what Windows actually recorded, not from guesses
ONCALL_DEBUG = {}

# ---- second channel: the audio stack itself ----
# On managed machines, policy can turn off the per-app usage records entirely - the
# ConsentStore keys open and are simply empty while a call is live. The audio engine
# cannot be blinded the same way: any app recording holds an ACTIVE capture session on
# the microphone endpoint. Needs pip install pycaw (pulled in automatically on Windows).

def _pycaw_missing():
    try:
        import pycaw  # noqa: F401
        return None
    except Exception as e:
        return str(e) or 'pycaw is not installed'

def _pycaw_install_bg():
    if sys.platform != 'win32' or _pycaw_missing() is None:
        return
    def run():
        try:
            subprocess.run([sys.executable, '-m', 'pip', 'install', 'pycaw'],
                           capture_output=True, text=True, timeout=300)
            if _pycaw_missing() is not None:
                subprocess.run([sys.executable, '-m', 'pip', 'install', '--user', 'pycaw'],
                               capture_output=True, text=True, timeout=300)
            import importlib, site
            importlib.invalidate_caches()
            try:
                us = site.getusersitepackages()
                if isinstance(us, str) and os.path.isdir(us) and us not in sys.path:
                    sys.path.append(us)
            except Exception:
                pass
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()

def win_audio_detect(raw=None):
    """Names of apps holding an active capture session on the default microphone."""
    out = []
    if sys.platform != 'win32':
        return out
    try:
        import comtypes
        try:
            comtypes.CoInitialize()      # each HTTP thread needs its own COM apartment
        except Exception:
            pass
        from pycaw.pycaw import AudioUtilities, IAudioSessionManager2
        from pycaw.constants import CLSID_MMDeviceEnumerator
        mic = AudioUtilities.GetMicrophone()
        if mic is None:
            if raw is not None: raw.append({'audio_error': 'no default microphone endpoint'})
            return out
        mgr = mic.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
        mgr = mgr.QueryInterface(IAudioSessionManager2)
        enum = mgr.GetSessionEnumerator()
        for i in range(enum.GetCount()):
            ctl = enum.GetSession(i)
            state = ctl.GetState()       # 0 inactive, 1 active, 2 expired
            name = ''
            try:
                from pycaw.pycaw import IAudioSessionControl2
                c2 = ctl.QueryInterface(IAudioSessionControl2)
                pid = c2.GetProcessId()
                if pid:
                    import psutil  # optional; fall back to pid alone
                    name = psutil.Process(pid).name()
            except Exception:
                name = name or ('pid ' + str(pid) if 'pid' in dir() and pid else 'unknown')
            if raw is not None:
                raw.append({'audio_app': name or 'unknown', 'state': state})
            if state == 1:
                out.append((name or 'call').replace('.exe', ''))
    except Exception as e:
        if raw is not None:
            raw.append({'audio_error': type(e).__name__ + ': ' + str(e)})
    return out

def oncall_detect():
    srcs = []
    try:
        if sys.platform == 'win32':
            import winreg
            SEP = chr(92)
            base = SEP.join(['SOFTWARE', 'Microsoft', 'Windows', 'CurrentVersion', 'CapabilityAccessManager', 'ConsentStore'])
            def pretty(name):
                # packaged ids look like Microsoft.Teams_8wekyb3d8bbwe, non-packaged
                # ones are a path with # standing in for the path separator. NOTE: this
                # file lives inside a JS template literal - a line may never end in a
                # backslash, or the template eats the newline and the next line of CODE
                # becomes part of the comment. That shipped as UnboundLocalError once.
                n = name.split('_')[0]
                if '#' in n: n = n.split('#')[-1]
                return n.replace('.exe', '')
            def scan(hive, hive_name, path, hits, raw=None):
                try:
                    # KEY_WOW64_64KEY: a 32-bit Python on 64-bit Windows is otherwise
                    # silently redirected to a WOW6432Node view where these keys are
                    # empty - which reads as "no records" while a call is live
                    root = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
                except OSError as e:
                    if raw is not None: raw.append({'hive': hive_name, 'path': path, 'error': str(e)})
                    return
                try:
                    k = 0
                    found_subkeys = 0
                    while True:
                        try: sub = winreg.EnumKey(root, k); k += 1
                        except OSError: break
                        found_subkeys += 1
                        if sub == 'NonPackaged': continue
                        try:
                            with winreg.OpenKey(root, sub) as sk:
                                # In use is signalled by LastUsedTimeStop == 0 on most
                                # builds, but some create the Stop value only when the
                                # app RELEASES the microphone - while it is live there
                                # is a Start value and no Stop value at all. Treating
                                # a missing Stop as "skip" missed live calls entirely.
                                stop = None
                                try:
                                    stop, _ = winreg.QueryValueEx(sk, 'LastUsedTimeStop')
                                except OSError: pass
                                started = 0
                                has_start = False
                                try:
                                    ft, _ = winreg.QueryValueEx(sk, 'LastUsedTimeStart')
                                    if ft:
                                        has_start = True
                                        started = ft / 10000000.0 - 11644473600.0
                                except OSError: pass
                                if raw is not None:
                                    raw.append({'hive': hive_name, 'app': pretty(sub), 'start': started or None,
                                                'stop': stop, 'live': stop == 0 or (stop is None and has_start)})
                                if stop == 0 or (stop is None and has_start):
                                    hits.append((pretty(sub), started))
                        except OSError: pass
                    if raw is not None:
                        raw.append({'hive': hive_name, 'path': path.split(SEP)[-1] or path,
                                    'subkeys': found_subkeys})
                finally:
                    winreg.CloseKey(root)
            # Each channel guarded on its own: one failing must not silently kill the
            # other, and a failure must be VISIBLE in the debug view, not swallowed.
            # Rows build in a local list and swap in atomically - the 2-second poll
            # runs on another thread, and clearing shared lists in place let it blank
            # the very rows a debug request had just collected.
            for dev in ('microphone', 'webcam'):
                hits = []
                rows = []
                try:
                    for hive, hive_name in ((winreg.HKEY_CURRENT_USER, 'HKCU'),
                                            (winreg.HKEY_LOCAL_MACHINE, 'HKLM')):
                        scan(hive, hive_name, base + SEP + dev, hits, rows)
                        scan(hive, hive_name, base + SEP + dev + SEP + 'NonPackaged', hits, rows)
                    for app, started in hits:
                        held = int(time.time() - started) if started > 0 else 0
                        srcs.append(app if held <= 0 else app + ':' + str(held))
                except Exception as e:
                    rows.append({'error': 'registry scan crashed: ' + type(e).__name__ + ': ' + str(e)})
                ONCALL_DEBUG[dev] = rows
            audio_rows = []
            try:
                srcs.extend(win_audio_detect(audio_rows))
            except Exception as e:
                audio_rows.append({'audio_error': 'crashed: ' + type(e).__name__ + ': ' + str(e)})
            ONCALL_DEBUG['audio'] = audio_rows
        elif sys.platform == 'darwin':
            srcs.extend(mac_mic_detect())
            for proc in ('caphost', 'CptHost'):
                if subprocess.run(['pgrep', '-x', proc], capture_output=True).returncode == 0:
                    srcs.append('zoom'); break
        else:
            for proc in ('caphost', 'CptHost'):
                if subprocess.run(['pgrep', '-x', proc], capture_output=True).returncode == 0:
                    srcs.append('zoom'); break
    except Exception as e:
        # a crash anywhere above used to vanish here, which read as a healthy scan
        # that found nothing - the most misleading possible outcome
        import traceback
        tb = traceback.extract_tb(sys.exc_info()[2])
        where = (tb[-1].name + ':' + str(tb[-1].lineno)) if tb else '?'
        ONCALL_DEBUG['fatal'] = [{'error': type(e).__name__ + ': ' + str(e) + ' at ' + where}]
    srcs = sorted(set(srcs))
    if sys.platform == 'win32':
        if srcs and not _win_since['on']:
            _win_since.update(t=time.time(), on=True)
        elif not srcs:
            _win_since.update(t=0.0, on=False)
    return srcs
def fetch_ics(url):
    u = urllib.parse.urlparse(url)
    if u.scheme not in ('https', 'http'): raise ValueError('https only')
    if u.scheme == 'http' and u.hostname not in ('127.0.0.1', 'localhost'): raise ValueError('plain http only for localhost')
    req = urllib.request.Request(url.replace('webcal://', 'https://'), headers={'User-Agent': 'BarPilot-helper/1.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read(2*1024*1024).decode('utf-8', 'replace')

# ---------------- Bluetooth bridge ----------------
# Chrome and Edge only offer Web Bluetooth on some machines: a file:// page never gets
# it, and a managed device can have it switched off by policy with no way back. The
# browser is not actually needed though - this helper can drive the adapter itself and
# expose the bar's HTTP API over plain localhost, which no policy touches.
#
# The bar bridges its Nordic UART characteristics into its own web server, so a request
# is literally an HTTP/1.1 message written to RX with the reply arriving on TX.
# Needs "pip install bleak"; without it every route here answers politely instead of
# breaking the rest of the helper.

NUS_RX = '6e400002-b5a3-f393-e0a9-e50e24dcca9e'
NUS_TX = '6e400003-b5a3-f393-e0a9-e50e24dcca9e'
NUS_SESSION = '6e400004-b5a3-f393-e0a9-e50e24dcca9e'

# Taken from the firmware's characteristic table, not guessed:
#   RX      is WRITE only - there is no write-without-response property, so every write
#           has to be a write request and wait for its acknowledgement. Writing without
#           a response gets silently dropped and the bar answers nothing at all.
#   TX      is READ | INDICATE, so the subscription is an indication, which the operating
#           system acknowledges for us. The firmware waits up to 4 seconds for that
#           acknowledgement and resets the session if it never comes.
#   SESSION is READ | WRITE, one uint32. Writing 0 makes the firmware drop a
#           half-finished exchange, which is the only way to clear one from this side.
# Attribute payloads are 237 bytes, so chunks are capped there and further reduced to
# whatever the negotiated MTU actually allows.
BLE_MTU_CHUNK = 180
CRLF = chr(13) + chr(10)          # written this way on purpose: see the note about
                                  # escape layers in the project notes

def bleak_missing():
    try:
        import bleak            # noqa: F401
        return None
    except Exception as e:
        return str(e) or 'bleak is not installed'

def pip_install(args):
    try:
        out = subprocess.run([sys.executable, '-m', 'pip', 'install'] + args,
                             capture_output=True, text=True, timeout=420)
        return out.returncode, (out.stdout or '') + (out.stderr or '')
    except Exception as e:
        return 1, str(e)

class BleBridge:
    def __init__(self):
        self.loop = None
        self.client = None
        self.addr = None
        self.name = None
        self.win_id = None
        self.notes = []
        self.buf = bytearray()
        self.gate = threading.Lock()

    _loop_lock = threading.Lock()

    def _ensure_loop(self):
        with BleBridge._loop_lock:            # two first-requests must not build two loops
            if self.loop:
                return
            import asyncio
            self.loop = asyncio.new_event_loop()
            threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def call(self, coro, timeout=40):
        import asyncio, concurrent.futures
        self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return fut.result(timeout)
        except concurrent.futures.TimeoutError:
            # Abandoning the future leaves the coroutine running on the loop, still
            # driving the radio and free to corrupt the next request's reply buffer.
            fut.cancel()
            raise RuntimeError('bluetooth operation timed out')

    def connected(self):
        try:
            return bool(self.client and self.client.is_connected)
        except Exception:
            return False

    async def _scan(self, seconds):
        from bleak import BleakScanner
        found = await BleakScanner.discover(timeout=seconds, return_adv=True)
        out = []
        for addr, pair in found.items():
            dev, adv = pair
            nm = adv.local_name or dev.name or ''
            uuids = [str(u).lower() for u in (adv.service_uuids or [])]
            is_bar = ('busy' in nm.lower()) or any(u.startswith('0000308a') for u in uuids)
            out.append({'address': addr, 'name': nm, 'rssi': adv.rssi, 'bar': is_bar})
        out.sort(key=lambda r: (not r['bar'], -(r['rssi'] if r['rssi'] is not None else 999)))
        return out

    def _on_tx(self, _handle, data):
        self.buf.extend(data)

    @staticmethod
    def _needs_bond(err):
        """The bar registers every attribute at security mode 1 level 4 (authenticated
        LE Secure Connections with encryption), so an unbonded link is refused with
        GATT error 5 before a single byte moves."""
        t = str(err).lower()
        return ('insufficient authentication' in t or 'insufficient encryption' in t
                or 'not permitted' in t or 'access denied' in t or 'error: 5' in t)

    async def _win_bond(self, cli, force):
        """Pair on Windows, handling every ceremony the bar might ask for.

        bleak only ever offers ConfirmOnly, which is the "just works" ceremony. The bar
        demands authenticated LE Secure Connections and it has a screen, so Windows can
        be asked for numeric comparison instead. When the ceremony on offer is not the
        one the device wants, Windows abandons it and reports it as cancelled by the
        user, which is what "Operation canceled by user" actually means here - nobody
        cancelled anything.
        """
        from winrt.windows.devices.enumeration import (
            DeviceInformation, DevicePairingKinds, DevicePairingProtectionLevel)

        # The public client is a thin wrapper; the WinRT handle lives on the backend.
        backend = getattr(cli, '_backend', cli)
        requester = getattr(backend, '_requester', None) or getattr(cli, '_requester', None)
        if requester is None:
            raise RuntimeError('no WinRT device handle on this bleak build')
        dev_id = requester.device_information.id
        self.win_id = dev_id                 # the ONE identifier that never rotates
        info = await DeviceInformation.create_from_id_async(dev_id)
        notes = []

        if force and info.pairing.is_paired:
            await info.pairing.unpair_async()
            notes.append('removed the old pairing')
            info = await DeviceInformation.create_from_id_async(dev_id)

        if info.pairing.is_paired:
            return notes + ['already paired']

        asked = []

        def handler(sender, args):
            kind = args.pairing_kind
            asked.append(int(kind))
            if kind == DevicePairingKinds.PROVIDE_PIN:
                args.accept('000000')
            else:
                # confirm only, display pin and confirm pin match are all just accepted;
                # for the pin ones the bar shows the same number on its own screen
                args.accept()

        custom = info.pairing.custom
        token = custom.add_pairing_requested(handler)
        try:
            kinds = (DevicePairingKinds.CONFIRM_ONLY
                     | DevicePairingKinds.DISPLAY_PIN
                     | DevicePairingKinds.PROVIDE_PIN
                     | DevicePairingKinds.CONFIRM_PIN_MATCH)
            result = None
            for level in (DevicePairingProtectionLevel.ENCRYPTION_AND_AUTHENTICATION,
                          DevicePairingProtectionLevel.ENCRYPTION):
                result = await custom.pair_with_protection_level_async(kinds, level)
                if str(result.status) != 'DevicePairingResultStatus.PROTECTION_LEVEL_COULD_NOT_BE_MET':
                    break
            notes.append('pairing result: ' + str(result.status).split('.')[-1])
            if asked:
                notes.append('ceremony asked for: ' + ','.join(str(a) for a in asked))
        finally:
            custom.remove_pairing_requested(token)
        return notes

    @staticmethod
    def _why(e):
        """Some of these exceptions carry an empty message, which makes for notes that
        say "pairing failed:" and nothing else."""
        text = str(e).strip()
        return type(e).__name__ + (': ' + text if text else ' (no detail given)')

    async def _bond(self, cli, force):
        """Bond with the bar. macOS has no pairing API and raises, but CoreBluetooth
        starts the ceremony by itself the moment a protected attribute is touched, so
        failing here is not fatal there.

        Unpairing disconnects on Windows, by bleak's own documentation, so the caller
        has to expect the link to be gone afterwards."""
        notes = []
        if sys.platform == 'win32':
            try:
                return await self._win_bond(cli, force)
            except Exception as e:
                notes.append('own pairing attempt failed (' + self._why(e) + '), falling back')
        if force:
            try:
                await cli.unpair()
                notes.append('removed the old pairing')
            except Exception as e:
                notes.append('could not remove the old pairing: ' + self._why(e))
        try:
            await cli.pair()
            notes.append('paired')
        except NotImplementedError:
            notes.append('this system pairs by itself when asked')
        except Exception as e:
            notes.append('pairing failed: ' + self._why(e))
        return notes

    @staticmethod
    def _win_device(addr_str, addr_int, name):
        """A BLEDevice whose details already carry the integer address. Handed one of
        these, bleak's Windows backend connects straight through the bond table and
        never scans. Handed a bare string, it scans the air for that address first -
        and a bonded bar advertises under a rotating private address, so the scan can
        never match. This object is why reconnects work."""
        from bleak.backends.device import BLEDevice

        class _Args:
            def __init__(self, a): self.bluetooth_address = a

        class _Raw:
            def __init__(self, a): self.adv = _Args(a); self.scan = None

        return BLEDevice(addr_str, name or None, _Raw(addr_int))

    async def _win_resolve(self, addr):
        """The integer address Windows currently holds for the bar, via the saved
        DeviceInformation id - the only identifier that survives address rotation.
        Falls back to parsing the stored string address."""
        saved = ble_last_read()
        win_id = self.win_id or saved.get('win_id')
        if win_id:
            try:
                from winrt.windows.devices.bluetooth import BluetoothLEDevice
                dev = await BluetoothLEDevice.from_id_async(win_id)
                if dev:
                    out = dev.bluetooth_address
                    dev.close()
                    return out
            except Exception as e:
                self.notes.append('bond lookup by saved id failed: ' + self._why(e))
        try:
            return int(addr.replace(':', '').replace('-', ''), 16)
        except Exception:
            return None

    async def _win_find_bonded(self):
        """Walk the operating system's list of paired LE devices looking for the bar,
        for when even the saved id has gone stale (re-paired under a new identity)."""
        try:
            from winrt.windows.devices.bluetooth import BluetoothLEDevice
            from winrt.windows.devices.enumeration import DeviceInformation
            want = (ble_last_read().get('name') or 'busy').lower()
            sel = BluetoothLEDevice.get_device_selector_from_pairing_state(True)
            found = await DeviceInformation.find_all_async(sel)
            for info in found:
                nm = (info.name or '').lower()
                if 'busy' in nm or (want and want in nm):
                    dev = await BluetoothLEDevice.from_id_async(info.id)
                    if dev:
                        out = (info.id, dev.bluetooth_address, info.name)
                        dev.close()
                        return out
        except Exception as e:
            self.notes.append('bond table walk failed: ' + self._why(e))
        return None

    async def _fresh_link(self, addr, quick=False):
        """A connected client, replacing whatever was there. Pairing and unpairing both
        end the connection on Windows, so this gets called again after either.

        quick: one short attempt only - used by the mid-request heal, which holds the
        request gate and must fail fast rather than blockade every other request for a
        minute of retries."""
        from bleak import BleakClient
        await self._drop()
        target = addr
        if sys.platform == 'win32':
            addr_int = await self._win_resolve(addr)
            if addr_int is not None:
                target = self._win_device(addr, addr_int, ble_last_read().get('name'))
        cli = BleakClient(target)
        # Establishing the session can hang or fail transiently right after pairing or
        # a radio drop; three shorter attempts beat one two-minute wait.
        last_err = None
        for attempt in range(1 if quick else 3):
            try:
                await asyncio_wait(cli.connect(), 25)
                last_err = None
                break
            except Exception as e:
                last_err = e
                try:
                    await cli.disconnect()
                except Exception:
                    pass
                from bleak import BleakClient as _BC
                cli = _BC(target)
        if last_err is not None:
            try:
                raise last_err
            except Exception:
                if sys.platform != 'win32':
                    raise
            # The saved identity may be gone entirely (the bar re-paired as a new
            # device). Ask the bond table who is paired now instead of giving up.
            hit = await self._win_find_bonded()
            if not hit:
                raise
            new_id, new_int, new_name = hit
            self.win_id = new_id
            self.notes.append('found the bar in the bond table as ' + str(new_name))
            cli = BleakClient(self._win_device(addr, new_int, new_name))
            await cli.connect()
        self.client = cli
        self.addr = addr
        return cli

    async def _subscribe(self, cli):
        await cli.start_notify(NUS_TX, self._on_tx)
        await self._reset_session(cli)

    async def _connect(self, addr, repair=False, quick=False):
        self.notes = []
        cli = await self._fresh_link(addr, quick=quick)

        if repair:
            self.notes += await self._bond(cli, True)
            cli = await self._fresh_link(addr)     # unpairing dropped the link

        try:
            await self._subscribe(cli)
            return True
        except Exception as first:
            if not self._needs_bond(first) and not repair:
                raise
            # Bond, but do not tear down an existing pairing to do it. Unpairing ends
            # the connection, and pairing needs a connection, so forcing it here breaks
            # the very thing it is trying to fix. Removing a stale pairing is what the
            # explicit repair path is for.
            self.notes += await self._bond(cli, False)
            if not self.connected():
                cli = await self._fresh_link(addr)  # pairing ended the link as well
            try:
                await self._subscribe(cli)
                return True
            except Exception as second:
                raise RuntimeError(self._why(second) + ' (after ' + ', '.join(self.notes) + ')')

    async def _reset_session(self, cli):
        """Clear any exchange the bar thinks is still in progress. Harmless when there is
        none, and the difference between working and a silent timeout when an earlier
        connection died half way through a reply."""
        try:
            await cli.write_gatt_char(NUS_SESSION, (0).to_bytes(4, 'little'), response=True)
        except Exception as e:
            self.notes.append('session reset skipped: ' + str(e))

    def mtu(self):
        """bleak's mtu_size asserts there is a session rather than returning nothing, and
        an assert is not an AttributeError, so getattr with a default does not catch it.
        Every read of it has to be wrapped."""
        try:
            return self.client.mtu_size if self.client else None
        except Exception:
            return None

    def _chunk_size(self):
        """237 is the attribute payload the firmware advertises, but a write bigger than
        the negotiated MTU becomes a queued long write, which this stack does not do.
        Stay under both."""
        size = BLE_MTU_CHUNK
        mtu = self.mtu()
        if mtu:
            size = min(size, max(20, mtu - 3))
        return size

    async def _drop(self):
        if self.client:
            try:
                await self.client.disconnect()
            except Exception:
                pass
        self.client = None

    async def _request(self, method, path, body, timeout):
        import asyncio
        if not self.connected():
            raise RuntimeError('not connected over bluetooth')
        payload = b'' if not body else (body.encode() if isinstance(body, str) else body)
        head = method + ' ' + path + ' HTTP/1.1' + CRLF + 'Host: bar' + CRLF
        head += 'Connection: keep-alive' + CRLF
        if payload:
            head += 'Content-Type: application/json' + CRLF
            head += 'Content-Length: ' + str(len(payload)) + CRLF
        head += CRLF
        req = head.encode() + payload
        self.buf = bytearray()
        step = self._chunk_size()
        for i in range(0, len(req), step):
            # response=True is required: RX carries no write-without-response property,
            # so a write command is dropped and the bar answers nothing at all
            await self.client.write_gatt_char(NUS_RX, req[i:i + step], response=True)
        sep = (CRLF + CRLF).encode()
        deadline = time.time() + timeout
        while time.time() < deadline:
            raw = bytes(self.buf)
            cut = raw.find(sep)
            if cut >= 0:
                lines = raw[:cut].decode('latin-1').split(CRLF)
                bits = lines[0].split(' ')
                status = int(bits[1]) if len(bits) > 1 and bits[1].isdigit() else 0
                clen = None
                for line in lines[1:]:
                    key, _, val = line.partition(':')
                    if key.strip().lower() == 'content-length':
                        try:
                            clen = int(val.strip())
                        except ValueError:
                            clen = None
                start = cut + len(sep)
                if clen is None or (len(raw) - start) >= clen:
                    chunk = raw[start:start + clen] if clen is not None else raw[start:]
                    return {'status': status, 'body': chunk.decode('utf-8', 'replace')}
            await asyncio.sleep(0.05)
        raise RuntimeError('the bar did not answer over bluetooth in time')

async def asyncio_wait(coro, seconds):
    import asyncio
    return await asyncio.wait_for(coro, timeout=seconds)

BLE = BleBridge()

# A bonded bar advertises with a resolvable private address and often without its name,
# so after the first pairing it shows up as an unnamed entry that nobody would pick out
# of a list of thirty. Remembering it means the name can be put back, and a reconnect
# needs no scan at all.
BLE_LAST_PATH = os.path.join(os.path.expanduser('~'), '.barpilot-ble.json')

def ble_last_read():
    try:
        with open(BLE_LAST_PATH) as fh:
            return json.load(fh)
    except Exception:
        return {}

def ble_last_write(address, name, win_id=None):
    try:
        keep = ble_last_read()
        with open(BLE_LAST_PATH, 'w') as fh:
            json.dump({'address': address, 'name': name,
                       'win_id': win_id or keep.get('win_id')}, fh)
    except OSError:
        pass

def ble_install():
    """Install bleak on demand, so nobody has to open a terminal.

    Two things make this fiddlier than one pip call. Plenty of Pythons cannot write to
    their own site-packages (Microsoft Store builds, system Pythons), so a plain install
    fails and only --user works. And once it lands, this already-running process has to
    notice it: the import system caches what each directory contained at startup, so
    without invalidating that cache the new package stays invisible until a restart, and
    telling somebody to restart the helper is exactly the step they will not do.
    """
    if bleak_missing() is None:
        return {'ok': True, 'log': 'already installed'}

    log = []
    for args in (['bleak'], ['--user', 'bleak']):
        code, out = pip_install(args)
        log.append('pip install ' + ' '.join(args) + ' -> exit ' + str(code))
        log.extend([ln for ln in out.strip().split(chr(10))[-3:] if ln.strip()])

        import importlib, site
        importlib.invalidate_caches()
        # a --user install lands somewhere this process may not have on sys.path yet
        try:
            user_site = site.getusersitepackages()
            if isinstance(user_site, str) and os.path.isdir(user_site) and user_site not in sys.path:
                sys.path.append(user_site)
                log.append('added to path: ' + user_site)
        except Exception:
            pass

        if bleak_missing() is None:
            log.append('ready, no restart needed')
            return {'ok': True, 'log': chr(10).join(log)}
        if code == 0:
            # pip succeeded but the import still fails: a second attempt will not help
            break

    return {'ok': False, 'log': chr(10).join(log) or 'pip could not install bleak'}

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype='application/json', extra=None):
        # Pages abort requests all the time (timeouts, navigating away, a scan the user
        # gave up on). Writing to a socket the browser already closed raises, and left
        # alone it prints a page of traceback that looks like the helper broke.
        try:
            return self._send_inner(code, body, ctype, extra)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return None

    def _send_inner(self, code, body, ctype='application/json', extra=None):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Expose-Headers', 'X-BarPilot-File, X-BarPilot-Helper')
        self.send_header('X-BarPilot-Helper', HELPER_VERSION)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)
    def _route(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == '/ble/last':
            return self._send(200, json.dumps(ble_last_read()))

        if u.path == '/ble/status':
            why = bleak_missing()
            return self._send(200, json.dumps({
                'available': why is None,
                'reason': why,
                'connected': BLE.connected(),
                'address': BLE.addr,
                'name': BLE.name,
                'last': ble_last_read(),
                'mtu': BLE.mtu(),
                'chunk': BLE._chunk_size() if BLE.client else None,
                'notes': BLE.notes,
                'python': sys.executable}))

        if u.path == '/ble/scan':
            if bleak_missing():
                res = ble_install()          # fetch what we need rather than refuse
                if not res['ok']:
                    return self._send(503, json.dumps(
                        {'error': 'bluetooth support could not be installed', 'needs': 'bleak',
                         'log': res['log']}))
            try:
                secs = float((q.get('seconds') or ['8'])[0])
            except ValueError:
                secs = 8.0
            secs = max(2.0, min(20.0, secs))
            try:
                devices = BLE.call(BLE._scan(secs), timeout=secs + 15)
                last = ble_last_read()
                for d in devices:
                    # The stored address is a snapshot of a rotating private address, so
                    # matching on it misses exactly the bonded bar it was meant to find.
                    # The service id in the advertisement does not rotate.
                    if d.get('bar') or (last.get('address') and d['address'] == last['address']):
                        d['known'] = True
                        d['bar'] = True
                        if not d['name']:
                            d['name'] = last.get('name') or 'BUSY Bar'
                            d['name_remembered'] = True
                devices.sort(key=lambda r: (not r.get('known'), not r['bar'],
                                            -(r['rssi'] if r['rssi'] is not None else 999)))
                return self._send(200, json.dumps({'devices': devices, 'last': last}))
            except Exception as e:
                return self._send(502, json.dumps({'error': str(e)}))

        if u.path == '/version':
            files = find_app_files()
            return self._send(200, json.dumps({
                'helper': HELPER_VERSION,
                'routes': ['/', '/ics', '/state', '/hook', '/app', '/settings', '/version',
                       '/ble/status', '/ble/scan', '/ble/connect', '/ble/http'],
            'ble': bleak_missing() is None,
                'python': sys.version.split()[0],
                'app_file': files[0][1] if files else None,
                'app_modified': time.strftime('%Y-%m-%d %H:%M', time.localtime(files[0][0])) if files else None,
                'app_copies': [f for _, f in files]}))

        if u.path == '/ics':
            url = (q.get('url') or [''])[0]
            if not url: return self._send(400, '{"error":"missing url"}')
            try: return self._send(200, fetch_ics(url), 'text/calendar; charset=utf-8')
            except Exception as e: return self._send(502, json.dumps({'error': str(e)}))
        if u.path == '/settings':
            # file:// and http://127.0.0.1 are different origins with separate browser
            # storage, so the helper holds one copy that either can read
            try:
                # utf-8 explicitly: the Windows default codepage cannot read what the
                # utf-8 writer below produced, and a decode error looked like no settings
                with open(SETTINGS_PATH, encoding='utf-8', errors='replace') as fh:
                    return self._send(200, fh.read())
            except OSError:
                return self._send(200, '{}')
        if u.path in ('/app', '/app/', '/barpilot.html'):
            # Serve the NEWEST copy found, not the first: people download an update to
            # Downloads and would otherwise keep being served the old one sitting next
            # to the helper, with no clue why their fixes are missing.
            found = find_app_files()
            roots = APP_ROOTS
            if found:
                try:
                    with open(found[0][1], 'rb') as fh:
                        return self._send(200, fh.read(), 'text/html; charset=utf-8',
                                          extra={'X-BarPilot-File': found[0][1]})
                except OSError:
                    pass
            return self._send(404, json.dumps({
                'error': 'barpilot.html not found',
                'looked_in': roots,
                'hint': 'put barpilot.html next to this helper, or in Downloads, then reload'}))
        if u.path == '/hook':
            st = (q.get('state') or [''])[0].lower()
            if st not in ('on', 'off'): return self._send(400, '{"error":"state must be on or off"}')
            HOOK['active'] = st == 'on'
            HOOK['label'] = (q.get('label') or [''])[0][:40]
            mins = (q.get('minutes') or ['0'])[0]
            HOOK['until'] = time.time() + int(mins)*60 if mins.isdigit() and int(mins) > 0 else 0
            return self._send(200, json.dumps({'ok': True, 'hook': HOOK}))
        if u.path == '/state':
            active = HOOK['active'] and (HOOK['until'] == 0 or time.time() < HOOK['until'])
            srcs = oncall_detect()
            held = int(time.time() - _win_since['t']) if _win_since['on'] else 0
            out = {
                'hook': {'active': active, 'label': HOOK['label']},
                'oncall': {'active': bool(srcs), 'sources': srcs, 'held_seconds': held}}
            if (q.get('debug') or ['0'])[0] == '1':
                out['debug'] = {'platform': sys.platform, 'helper': HELPER_VERSION,
                                'audio_channel': 'ready' if _pycaw_missing() is None else ('unavailable: ' + str(_pycaw_missing())),
                                'consent_store': ONCALL_DEBUG}
            return self._send(200, json.dumps(out))
        return self._send(200, json.dumps(compute()))
    def do_GET(self): self._guarded(self._route)

    def do_OPTIONS(self):
        # without this, any request the browser decides to preflight gets a bare
        # stdlib 501 with no CORS headers and the page sees only "failed to fetch"
        try:
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', '*')
            self.end_headers()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def _guarded(self, fn):
        """A route that raises used to print a page of traceback and answer nothing at
        all, which reads as the helper having died. Answer with the error instead."""
        try:
            return fn()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return None
        except Exception as e:
            try:
                return self._send(500, json.dumps({
                    'error': type(e).__name__ + ': ' + str(e),
                    'where': self.path}))
            except Exception:
                return None
    def do_POST(self): self._guarded(self._post)

    def _post(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)

        if u.path == '/ble/install':
            return self._send(200, json.dumps(ble_install()))

        if u.path == '/ble/connect':
            if bleak_missing():
                res = ble_install()
                if not res['ok']:
                    return self._send(503, json.dumps(
                        {'error': 'bluetooth support could not be installed', 'needs': 'bleak',
                         'log': res['log']}))
            addr = (q.get('address') or [''])[0]
            if not addr:
                return self._send(400, '{"error":"missing address"}')
            repair = (q.get('repair') or ['0'])[0] == '1'
            try:
                with BLE.gate:               # never tear the client out from under a request
                    BLE.call(BLE._connect(addr, repair), timeout=120)
                BLE.name = (q.get('name') or [''])[0] or BLE.name or ble_last_read().get('name')
                ble_last_write(addr, BLE.name, BLE.win_id)
                return self._send(200, json.dumps({'ok': True, 'address': addr, 'name': BLE.name,
                                                   'notes': BLE.notes}))
            except Exception as e:
                return self._send(502, json.dumps({'error': str(e), 'notes': BLE.notes,
                                                   'bond': BleBridge._needs_bond(e)}))

        if u.path == '/ble/disconnect':
            try:
                with BLE.gate:
                    BLE.call(BLE._drop(), timeout=20)
            except Exception:
                pass
            BLE.addr = None
            BLE.name = None
            return self._send(200, '{"ok":true}')

        if u.path == '/ble/http':
            why = bleak_missing()
            if why:
                return self._send(503, json.dumps({'error': why, 'needs': 'bleak'}))
            method = ((q.get('method') or ['GET'])[0]).upper()
            path = (q.get('path') or ['/'])[0]
            try:
                timeout = float((q.get('timeout') or ['15'])[0])
            except ValueError:
                timeout = 15.0
            timeout = max(2.0, min(120.0, timeout))   # the gate is held for the duration
            # clamped: a negative length would turn read() into read-until-EOF, which
            # blocks the thread until the client goes away
            n = max(0, int(self.headers.get('Content-Length') or 0))
            raw = self.rfile.read(n) if n else b''
            if (q.get('b64') or ['0'])[0] == '1':
                import base64
                body = base64.b64decode(raw)          # binary upload, keep the bytes intact
            else:
                body = raw.decode('utf-8', 'replace')
            # one request at a time: the bar has a single UART pipe and interleaving
            # two replies would corrupt both
            with BLE.gate:
                try:
                    out = BLE.call(BLE._request(method, path, body, timeout), timeout=timeout + 15)
                except Exception as e:
                    # Radio links drop; that is normal, not fatal. One quiet reconnect
                    # to the same bar and one retry before anyone is told anything.
                    # Reconnect on ANY failure: Windows can hold a session object that
                    # still claims to be connected while every operation on it comes
                    # back "The operation was canceled by the user" - is_connected is
                    # not to be trusted after an error.
                    if BLE.addr:
                        try:
                            BLE.call(BLE._drop(), timeout=15)
                        except Exception:
                            pass
                        try:
                            BLE.call(BLE._connect(BLE.addr, False, quick=True), timeout=30)
                            out = BLE.call(BLE._request(method, path, body, timeout), timeout=timeout + 15)
                        except Exception as e2:
                            return self._send(502, json.dumps(
                                {'error': BleBridge._why(e2), 'after': BleBridge._why(e), 'reconnected': False}))
                    else:
                        return self._send(502, json.dumps({'error': BleBridge._why(e)}))
            ctype = 'application/json' if out['body'][:1] in ('{', '[') else 'text/plain; charset=utf-8'
            return self._send(out['status'] or 502, out['body'], ctype)

        if u.path == '/settings':
            try:
                n = max(0, int(self.headers.get('Content-Length') or 0))
                body = self.rfile.read(n).decode('utf-8', 'replace')
                json.loads(body)                       # refuse anything that is not JSON
                # write-then-rename: truncating in place means a failure mid-write (a
                # Windows codepage error, a full disk) destroys every saved setting
                tmp = SETTINGS_PATH + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as fh:
                    fh.write(body)
                os.replace(tmp, SETTINGS_PATH)
                return self._send(200, '{"ok":true}')
            except Exception as e:
                return self._send(400, json.dumps({'error': str(e)}))
        self._route()
    def log_message(self, *a): pass

    def handle_one_request(self):
        try:
            return BaseHTTPRequestHandler.handle_one_request(self)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def handle_error(self, *a):
        pass
print('BarPilot helper on http://127.0.0.1:8765')
print('open the app at http://127.0.0.1:8765/app   (or just open barpilot.html directly)')
print('bluetooth: ' + ('ready' if bleak_missing() is None else 'add-on installs itself on first use'))
_pycaw_install_bg()
if sys.platform == 'win32':
    print('call detection: registry' + (' + audio sessions' if _pycaw_missing() is None else ' (audio add-on installing in the background)'))
print('plan percentages: ' + ('ON (Claude Code sign-in found)' if user_token() else 'no sign-in found - transcript totals only'))
# threading matters now: a Bluetooth scan takes seconds and must not stall the rest
class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows lets a second process share the port when reuse is on; fail loudly instead
    allow_reuse_address = (sys.platform != 'win32')
    def handle_error(self, request, client_address):
        # this is where the page-of-traceback prints came from: the SERVER logs request
        # exceptions, not the handler class, so overriding it there did nothing
        import traceback
        e = sys.exc_info()[1]
        if isinstance(e, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        print('request error on ' + str(client_address) + ': ' + type(e).__name__ + ': ' + str(e))

_Server(('127.0.0.1', 8765), H).serve_forever()
