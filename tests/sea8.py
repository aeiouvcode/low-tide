"""Motion, measured only when the page actually has WebGL to move.

NOTE: this chrome build refuses software WebGL unless --enable-unsafe-swiftshader is passed
(NULL CONTEXT without it, so the page falls back to body.no-webgl and there is no sea at all).

    python3 tests/sea8.py <outprefix> [W H DPR]

Precondition first: the body must NOT carry `no-webgl` and the sea canvas must be larger than its 300x150 default. If the
page fell back to the CSS gradient there is no sea to pause, and every pixel reading after that
would be a reading of the fallback - so the script says so and exits 3 instead of reporting a
frame that never moves as a working pause.

Then: a pair of screenshots MOTION_GAP apart with motion running (the positive control - if this
pair does not differ, the instrument cannot see motion), a real click on #motion, and the same
pair with motion paused.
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
GAP = float(os.environ.get('MOTION_GAP', '8'))

PROBE = r"""JSON.stringify((()=>{
 const b=document.querySelector('#motion'),br=b.getBoundingClientRect();
 const cv=document.querySelector('#sea');
 return {y:Math.round(scrollY),paused:(window.__pauseMotion===undefined?null:window.__pauseMotion),
  noWebgl:document.body.classList.contains('no-webgl'),
  gl:(typeof window.__gl==='string'?window.__gl:null),
  fps:(window.__fps===undefined?null:window.__fps),scale:(window.__renderScale===undefined?null:window.__renderScale),
  canvas:cv?[cv.width,cv.height]:null,
  btnText:b.textContent.trim(),pressed:b.getAttribute('aria-pressed'),
  btnRect:[Math.round(br.left),Math.round(br.top),Math.round(br.width),Math.round(br.height)]};
})())"""


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sea8-%d' % os.getpid(), '--hide-scrollbars',
                       '--enable-unsafe-swiftshader',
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
send('Emulation.setDeviceMetricsOverride', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': True}, session=sess)
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % srv_port}, session=sess)
time.sleep(10)


def probe():
    return json.loads(send('Runtime.evaluate', {'expression': PROBE, 'returnByValue': True}, session=sess)['result']['value'])


def shot(tag):
    p = '%s-%s.png' % (OUT, tag)
    open(p, 'wb').write(base64.b64decode(send('Page.captureScreenshot', {'format': 'png'}, session=sess)['data']))
    return p


def click(x, y):
    send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 1}, session=sess)
    send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 0}, session=sess)


out = {'pre': probe()}
if out['pre']['noWebgl'] or (out['pre']['canvas'] or [0])[0] <= 300:
    out['aborted'] = 'page fell back to no-webgl: there is no sea to pause'
    print(json.dumps(out, indent=1))
    _cleanup()
    sys.exit(3)

out['run_a'] = shot('run-a'); time.sleep(GAP); out['run_b'] = shot('run-b')
out['running'] = probe()
br = out['running']['btnRect']
click(br[0] + br[2] / 2, br[1] + br[3] / 2)
time.sleep(1.0)
out['paused'] = probe()
out['pz_a'] = shot('pz-a'); time.sleep(GAP); out['pz_b'] = shot('pz-b')
out['paused_after'] = probe()
print(json.dumps(out, indent=1))
_cleanup()
