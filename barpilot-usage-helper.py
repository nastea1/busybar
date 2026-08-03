#!/usr/bin/env python3
# BarPilot helper - one small local server, three jobs:
#   /        Claude usage: transcript token totals + OFFICIAL plan percentages
#            via your existing Claude Code sign-in (see discovery order below)
#   /ics     fetches calendar ICS feeds for the page (providers send no CORS)
#            GET /ics?url=https://...   - the URL is only ever sent to the provider
#   /hook    on-call webhook: GET/POST /hook?state=on|off[&label=..][&minutes=N]
#   /state   {hook, oncall} - oncall auto-detection: Windows = OS mic/camera
#            in-use flags (any call app); macOS = ControlCenter sensor
#            attributions from the system log (any app using mic/camera) + Zoom
# Token discovery for plan percentages:
#   1. BARPILOT_TOKEN env var  2. file path as first argument
#   3. macOS Keychain "Claude Code-credentials"  4. ~/.claude/.credentials.json
# Serves http://127.0.0.1:8765 - leave it running; Ctrl-C stops it.
import json, os, sys, time, glob, calendar, subprocess, urllib.request, urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
CLAUDE = os.path.expanduser(os.path.join('~', '.claude', 'projects'))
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
        _macmic['seeded'] = True
    except Exception: pass
    return list(_macmic['srcs']) if _macmic['active'] else []
def oncall_detect():
    srcs = []
    try:
        if sys.platform == 'win32':
            import winreg
            SEP = chr(92)
            base = SEP.join(['SOFTWARE', 'Microsoft', 'Windows', 'CurrentVersion', 'CapabilityAccessManager', 'ConsentStore'])
            def scan(path, hits):
                try: root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
                except OSError: return
                k = 0
                while True:
                    try: sub = winreg.EnumKey(root, k); k += 1
                    except OSError: break
                    if sub == 'NonPackaged': continue
                    try:
                        with winreg.OpenKey(root, sub) as sk:
                            stop, _ = winreg.QueryValueEx(sk, 'LastUsedTimeStop')
                            if stop == 0: hits.append(sub)
                    except OSError: pass
            for dev in ('microphone', 'webcam'):
                hits = []
                scan(base + SEP + dev, hits)
                scan(base + SEP + dev + SEP + 'NonPackaged', hits)
                if hits: srcs.append(dev)
        elif sys.platform == 'darwin':
            srcs.extend(mac_mic_detect())
            for proc in ('caphost', 'CptHost'):
                if subprocess.run(['pgrep', '-x', proc], capture_output=True).returncode == 0:
                    srcs.append('zoom'); break
        else:
            for proc in ('caphost', 'CptHost'):
                if subprocess.run(['pgrep', '-x', proc], capture_output=True).returncode == 0:
                    srcs.append('zoom'); break
    except Exception: pass
    return sorted(set(srcs))
def fetch_ics(url):
    u = urllib.parse.urlparse(url)
    if u.scheme not in ('https', 'http'): raise ValueError('https only')
    if u.scheme == 'http' and u.hostname not in ('127.0.0.1', 'localhost'): raise ValueError('plain http only for localhost')
    req = urllib.request.Request(url.replace('webcal://', 'https://'), headers={'User-Agent': 'BarPilot-helper/1.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read(2*1024*1024).decode('utf-8', 'replace')
class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype='application/json'):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)
    def _route(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == '/ics':
            url = (q.get('url') or [''])[0]
            if not url: return self._send(400, '{"error":"missing url"}')
            try: return self._send(200, fetch_ics(url), 'text/calendar; charset=utf-8')
            except Exception as e: return self._send(502, json.dumps({'error': str(e)}))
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
            return self._send(200, json.dumps({
                'hook': {'active': active, 'label': HOOK['label']},
                'oncall': {'active': bool(srcs), 'sources': srcs}}))
        return self._send(200, json.dumps(compute()))
    def do_GET(self): self._route()
    def do_POST(self): self._route()
    def log_message(self, *a): pass
print('BarPilot helper on http://127.0.0.1:8765 - usage /  calendars /ics  webhook /hook  on-call /state')
print('plan percentages: ' + ('ON (Claude Code sign-in found)' if user_token() else 'no sign-in found - transcript totals only'))
HTTPServer(('127.0.0.1', 8765), H).serve_forever()
