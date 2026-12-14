"""Which emulation override actually gives a 412 px phone: the widths, three ways.

    python3 tests/sea12.py <outprefix> [W H DPR]

innerWidth came back 508 while documentElement.clientWidth was 412, and the fixed mast spans the
LAYOUT viewport (508), which is why a screenshot of the visual viewport shows the PAUSE button clipped.
This tries the override shapes that can differ - mobile true, mobile false, and mobile true with an
explicit screen size - and reports innerWidth, clientWidth, the mast's width and the button's rect for
each, so the harness uses the one where the two widths agree.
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


OUT = sys.argv[1]
W = int(sys.argv[2]) if len(sys.argv) > 2 else 412
H = int(sys.argv[3]) if len(sys.argv) > 3 else 915
DPR = float(sys.argv[4]) if len(sys.argv) > 4 else 2.626
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

P = r"""JSON.stringify((()=>{const de=document.documentElement,b=document.querySelector('#motion'),r=b.getBoundingClientRect();
 const m=document.querySelector('.mast').getBoundingClientRect();
 return {innerWidth,clientWidth:de.clientWidth,scrollWidth:de.scrollWidth,
  visualWidth:(window.visualViewport?Math.round(window.visualViewport.width):null),
  mastWidth:Math.round(m.width),btnRect:[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)],
  mq:matchMedia('(max-width:700px)').matches};})())"""


def fp():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


sp, dbg = fp(), fp()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(sp)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sea12-%d' % os.getpid(), '--hide-scrollbars',
                       '--enable-unsafe-swiftshader', '--remote-debugging-port=%d' % dbg,
                       '--window-size=%d,%d' % (W, H + 143), 'about:blank'],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
u = None
for _ in range(60):
    try:
        u = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/version' % dbg, timeout=1))['webSocketDebuggerUrl']
        break
    except Exception:
        time.sleep(0.25)
ws = websocket.create_connection(u, timeout=30)
n = [0]


def send(m, p=None, session=None):
    n[0] += 1
    q = {'id': n[0], 'method': m, 'params': p or {}}
    if session:
        q['sessionId'] = session
    ws.send(json.dumps(q))
    while True:
        r = json.loads(ws.recv())
        if r.get('id') == n[0]:
            if 'error' in r:
                raise RuntimeError('%s: %s' % (m, r['error']))
            return r.get('result', {})


t = send('Target.createTarget', {'url': 'about:blank'})['targetId']
sess = send('Target.attachToTarget', {'targetId': t, 'flatten': True})['sessionId']
send('Page.enable', session=sess)
send('Runtime.enable', session=sess)
CONFIGS = [
    ('mobile-true', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': True}),
    ('mobile-false', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': False}),
    ('mobile-screen', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': True,
                       'screenWidth': W, 'screenHeight': H}),
]
out = {}
for name, cfg in CONFIGS:
    send('Emulation.setDeviceMetricsOverride', cfg, session=sess)
    send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % sp}, session=sess)
    time.sleep(5)
    out[name] = json.loads(send('Runtime.evaluate', {'expression': P, 'returnByValue': True}, session=sess)['result']['value'])
    open('%s-%s.png' % (OUT, name), 'wb').write(base64.b64decode(send('Page.captureScreenshot', {'format': 'png'}, session=sess)['data']))
print(json.dumps(out, indent=1))
_cleanup()
