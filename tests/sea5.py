"""The handover: ink in the opening headline's box and in the masthead's box, step by step.

    python3 tests/sea5.py <outprefix> [W H DPR]

The question is whether there is a scroll band where the opening type has gone and the masthead has
not yet arrived - a band where the top of the frame carries neither. Sweeps explicit scroll offsets,
records the rect of `.opening h1` (the headline), `.mast .brand` (the masthead) and the forecast line,
and screenshots each step. Ink is measured from the screenshots by the caller, per box, so the reading
is of painted pixels rather than of layout.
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
STEPS = [int(x) for x in os.environ.get(
    'YS', '0,50,100,150,200,250,300,350,400,450,500,550,600,650,700,750,800,850,900,1200,1500,2000,2500,3000').split(',')]

PROBE = r"""JSON.stringify((()=>{
 const box=sel=>{const e=document.querySelector(sel);if(!e)return null;const b=e.getBoundingClientRect();
   const s=getComputedStyle(e);
   return [Math.round(b.left),Math.round(b.top),Math.round(b.width),Math.round(b.height),
           s.display,s.visibility,s.opacity,s.position];};
 return {y:Math.round(scrollY), scene:(window.__scene===undefined?null:window.__scene),
   chapter:document.body.getAttribute('data-chapter'),
   h1:box('.opening h1'), stage:box('.opening .stage'), brand:box('.mast .brand'),
   mast:box('.mast'), line:box('.opening .seastate'), vh:innerHeight};
})())"""


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sea5-%d' % os.getpid(), '--hide-scrollbars',
                       '--force-device-scale-factor=%s' % DPR, '--remote-debugging-port=%d' % dbg,
                       '--window-size=%d,%d' % (W, H + 143), 'about:blank'],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
ws_url = None
for _ in range(60):
    try:
        ws_url = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/version' % dbg, timeout=1))['webSocketDebuggerUrl']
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


t = send('Target.createTarget', {'url': 'about:blank'})['targetId']
sess = send('Target.attachToTarget', {'targetId': t, 'flatten': True})['sessionId']
send('Page.enable', session=sess)
send('Runtime.enable', session=sess)
send('Emulation.setDeviceMetricsOverride',
     {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': True}, session=sess)
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % srv_port}, session=sess)
time.sleep(8)
rows = []
for y in STEPS:
    send('Runtime.evaluate', {'expression':
         "window.scrollTo(0,%d);dispatchEvent(new Event('scroll'));" % y}, session=sess)
    time.sleep(float(os.environ.get('SETTLE','1.1')))
    r = send('Runtime.evaluate', {'expression': PROBE, 'returnByValue': True}, session=sess)
    row = json.loads(r['result']['value'])
    png = '%s-y%04d.png' % (OUT, y)
    shot = send('Page.captureScreenshot', {'format': 'png'}, session=sess)
    open(png, 'wb').write(base64.b64decode(shot['data']))
    row['shot'] = png
    rows.append(row)
print(json.dumps(rows, indent=1))
_cleanup()
