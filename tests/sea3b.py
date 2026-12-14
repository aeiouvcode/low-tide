"""Condition 3 on the deployed shape: a response that arrives but is not a measurement.

    python3 /downloads/sea3b.py <body-json> <outprefix> [W H DPR]

Intercepts the page's own request to the marine endpoint with CDP Fetch and fulfils it
with the given body, so the module under test is the shipped one and nothing about the
page is edited. Checks that no line is drawn when the payload does not carry a usable
sea state: absent, not a placeholder and not an "unavailable" badge.
"""
import base64, json, os, socket, subprocess, sys, time, urllib.request
import websocket

# ---- cleanup on EVERY exit path ------------------------------------------------------------
# A harness that leaves its browser profile behind costs the shared box about 0.1-0.2 GB per run,
# and a harness that leaves the browser alive costs it a core. Both are removed here, on normal
# exit, on sys.exit() from an early-refusal path, and on SIGTERM/SIGINT (which is how `timeout`
# ends a run), because the refusal paths are exactly the ones that used to leak.
import atexit, shutil, signal, sys as _sys


def _profile_of(proc):
    for a in (getattr(proc, 'args', []) or []):
        if isinstance(a, str) and a.startswith('--user-data-dir='):
            return a.split('=', 1)[1]
    return None


def _cleanup(*_a):
    for name in ('ws', 'ch', 'srv'):
        o = globals().get(name)
        if o is None:
            continue
        try:
            if name == 'ch' and hasattr(o, 'terminate'):
                # SIGTERM and wait: a SIGKILLed chrome orphans its renderers, and this
                # container's PID 1 does not reap them, so they pile up as zombies until
                # forks start failing.
                o.terminate()
                try:
                    o.wait(timeout=10)
                except Exception:
                    import signal as _sig
                    os.killpg(os.getpgid(o.pid), _sig.SIGKILL)
            elif hasattr(o, 'kill'):
                o.kill()
            elif hasattr(o, 'close'):
                o.close()
        except Exception:
            pass
    ch = globals().get('ch')
    try:
        if ch is not None:
            ch.wait(timeout=5)          # let it die before the directory is removed
    except Exception:
        pass
    p = _profile_of(ch)
    if p:
        for _ in range(4):              # a dying chrome can recreate a skeleton directory
            shutil.rmtree(p, ignore_errors=True)
            if not os.path.exists(p):
                break
            time.sleep(0.25)


atexit.register(_cleanup)


def _on_signal(*_a):
    _cleanup()
    _sys.exit(1)


signal.signal(signal.SIGTERM, _on_signal)
signal.signal(signal.SIGINT, _on_signal)
# ---------------------------------------------------------------------------------------------


BODY = sys.argv[1]
OUT = sys.argv[2]
W = int(sys.argv[3]) if len(sys.argv) > 3 else 412
H = int(sys.argv[4]) if len(sys.argv) > 4 else 915
DPR = float(sys.argv[5]) if len(sys.argv) > 5 else 2.626
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROBE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sea3.py')).read()\
    .split('PROBE = r"""')[1].split('"""')[0]


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox',
                       '--disable-dev-shm-usage', '--user-data-dir=/tmp/sea3b-%d' % os.getpid(),
                       '--hide-scrollbars', '--force-device-scale-factor=%s' % DPR,
                       '--remote-debugging-port=%d' % dbg,
                       '--window-size=%d,%d' % (W, H + 143), 'about:blank'],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
ws_url = None
for _ in range(60):
    try:
        ws_url = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/version' % dbg,
                                                  timeout=1))['webSocketDebuggerUrl']
        break
    except Exception:
        time.sleep(0.25)
ws = websocket.create_connection(ws_url, timeout=30)
n = [0]


def send(method, params=None, session=None):
    n[0] += 1
    m = {'id': n[0], 'method': method, 'params': params or {}}
    if session:
        m['sessionId'] = session
    ws.send(json.dumps(m))
    while True:
        r = json.loads(ws.recv())
        if r.get('id') == n[0]:
            if 'error' in r:
                raise RuntimeError('%s: %s' % (method, r['error']))
            return r.get('result', {})
        if r.get('method') == 'Fetch.requestPaused':
            send('Fetch.fulfillRequest', {'requestId': r['params']['requestId'], 'responseCode': 200,
                                          'responseHeaders': [{'name': 'Content-Type',
                                                               'value': 'application/json; charset=utf-8'},
                                                              {'name': 'Access-Control-Allow-Origin',
                                                               'value': '*'}],
                                          'body': base64.b64encode(BODY.encode()).decode()},
                 session=r['params'].get('sessionId') or session)


t = send('Target.createTarget', {'url': 'about:blank'})['targetId']
sess = send('Target.attachToTarget', {'targetId': t, 'flatten': True})['sessionId']
send('Page.enable', session=sess)
send('Runtime.enable', session=sess)
send('Emulation.setDeviceMetricsOverride',
     {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': True}, session=sess)
send('Fetch.enable', {'patterns': [{'urlPattern': '*open-meteo*'}]}, session=sess)
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % srv_port}, session=sess)
# Serve paused requests for 8 s of real time; the pause arrives after navigate returns.
end = time.time() + 8
ws.settimeout(0.5)
while time.time() < end:
    try:
        r = json.loads(ws.recv())
    except Exception:
        continue
    if r.get('method') == 'Fetch.requestPaused':
        p = r['params']
        print('intercepted', p['request']['url'][:80], file=sys.stderr)
        send('Fetch.fulfillRequest', {'requestId': p['requestId'], 'responseCode': 200,
                                      'responseHeaders': [{'name': 'Content-Type',
                                                           'value': 'application/json; charset=utf-8'},
                                                          {'name': 'Access-Control-Allow-Origin',
                                                           'value': '*'}],
                                      'body': base64.b64encode(BODY.encode()).decode()},
             session=p.get('sessionId') or sess)
ws.settimeout(30)
r = send('Runtime.evaluate', {'expression': PROBE, 'returnByValue': True}, session=sess)
probe = json.loads(r['result']['value'])
probe['served_body'] = BODY
shot = send('Page.captureScreenshot', {'format': 'png'}, session=sess)
png = OUT + '.png'
open(png, 'wb').write(base64.b64decode(shot['data']))
probe['screenshot'] = png
print(json.dumps(probe, indent=1))
_cleanup()
