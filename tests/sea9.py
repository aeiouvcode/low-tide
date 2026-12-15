"""PAUSE, measured on pairs whose canvas size did not change inside the pair.

    python3 tests/sea9.py <outprefix> [W H DPR]

The first attempt at this was void: the shader's adaptive render scale shrinks the canvas while the
sea is paused (the loop keeps drawing, so fps keeps being sampled), and a resized canvas changes the
picture. A pair that spans a resize measures the resize, not the motion. So every pair here records
the canvas size with each shot and is discarded and retaken if the size changed between them.

Sequence: running pair (the positive control), click #motion, paused pair, click again, resumed pair.
Each state also reports the exposed fps and render scale, so cost can be compared across states.
"""
import base64, json, os, socket, subprocess, sys, time, urllib.request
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
import websocket

OUT = sys.argv[1]
W = int(sys.argv[2]) if len(sys.argv) > 2 else 412
H = int(sys.argv[3]) if len(sys.argv) > 3 else 915
DPR = float(sys.argv[4]) if len(sys.argv) > 4 else 2.626
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAP = float(os.environ.get('MOTION_GAP', '4'))

PROBE = r"""JSON.stringify((()=>{
 const b=document.querySelector('#motion'),br=b.getBoundingClientRect(),cv=document.querySelector('#sea');
 return {paused:(window.__pauseMotion===undefined?null:window.__pauseMotion),
  noWebgl:document.body.classList.contains('no-webgl'),
  canvas:cv?[cv.width,cv.height]:null,
  fps:(window.__fps===undefined?null:window.__fps),scale:(window.__renderScale===undefined?null:window.__renderScale),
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
                       '--user-data-dir=/tmp/sea9-%d' % os.getpid(), '--hide-scrollbars',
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
send('Emulation.setDeviceMetricsOverride', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': False}, session=sess)
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % srv_port}, session=sess)
def wait_for_scale(interval=15, deadline=300, poll=1.0, floor=0.35):
    """Wait until __renderScale is at its FLOOR or has held still across `interval` seconds.

    RETURNS (series, ok). ok is False when the deadline passes and the caller then REFUSES - the
    earlier version returned the series either way, so its promise to refuse rather than measure a
    moving canvas was never implemented.

    WHY HOLDING STILL BEFORE THE PAIR IS NOT ENOUGH, measured 2026-12-16 on 5a832ed: the series read
    fifteen samples of 0.85 and was declared settled, then the running pair spanned scale 0.5952 ->
    0.4762 (canvas 245x544 -> 196x435) and the check refused at exit 8 after 172 s. On a box drawing
    near 1 fps the scale sits at its ceiling while nothing is drawn and starts falling as soon as the
    pair is taken, because the falling is driven by the frame rate the measurement itself creates. So
    the floor counts as settled too: there the scale cannot fall further, and the canvas is stable.
    """
    t0 = time.time()
    series = []
    while time.time() - t0 < deadline:
        time.sleep(poll)
        r = json.loads(send('Runtime.evaluate', {'expression':
            "JSON.stringify({s:(window.__renderScale===undefined?null:window.__renderScale)})",
            'returnByValue': True}, session=sess)['result']['value'])
        series.append(r['s'])
        if r['s'] is not None and r['s'] <= floor + 1e-6:
            return series, True
        if len(series) >= interval and len(set(series[-int(interval):])) == 1:
            return series, True
    return series, False


SCALE_SERIES, SCALE_OK = wait_for_scale()


def probe():
    return json.loads(send('Runtime.evaluate', {'expression': PROBE, 'returnByValue': True}, session=sess)['result']['value'])


def shot(tag):
    p = '%s-%s.png' % (OUT, tag)
    open(p, 'wb').write(base64.b64decode(send('Page.captureScreenshot', {'format': 'png'}, session=sess)['data']))
    return p


def click(x, y):
    send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 1}, session=sess)
    send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 0}, session=sess)


# FIELD ANNOTATION, because a field that looks like a verdict and is not one is the most expensive kind
# of output: `scale_settled` means only that the scale was still BEFORE the pairs were taken. It is a
# WEAK SIGNAL and must never be read as "the canvas was stable": in the run that proved this check
# green on 2026-12-16 it was True on fifteen samples of 0.85, and the scale then fell to 0.3787 while
# the pairs were being taken. The stable-canvas evidence is the per-pair `canvas` and `tries` below.
out = {'pre': probe(), 'scale_series': SCALE_SERIES, 'scale_settled': SCALE_OK}
if not SCALE_OK:
    print('REFUSED: the render scale never settled within the deadline (%d samples, last %r) - measuring a moving canvas'
          % (len(SCALE_SERIES), SCALE_SERIES[-1] if SCALE_SERIES else None))
    print(json.dumps(out, indent=1)); _cleanup(); sys.exit(9)
# The shader sets __renderScale and nothing else does, so it is the honest test of whether there is a
# sea. Canvas WIDTH is not: the adaptive scale legitimately settles at 0.35, which makes the canvas
# 144 px wide, and a width test called that 'no sea' three times.
if out['pre']['noWebgl'] or out['pre']['scale'] is None:
    out['aborted'] = 'no sea to pause'
    print(json.dumps(out, indent=1)); _cleanup(); sys.exit(3)


def clean_pair(tag, deadline=120):
    # A count of tries is a guess about how long a box takes to settle; a deadline is a statement about
    # how long this check is allowed to wait. Three tries were exhausted on a box drawing near 1 fps
    # while the adaptive scale was still falling, and the pair was refused with the scale mid-change.
    t0 = time.time(); k = 0
    while time.time() - t0 < deadline:
        s0 = probe(); a = shot('%s%d-a' % (tag, k)); time.sleep(GAP)
        b = shot('%s%d-b' % (tag, k)); s1 = probe()
        if s0['canvas'] == s1['canvas']:
            return {'a': a, 'b': b, 'canvas': s0['canvas'], 'fps': s0['fps'], 'tries': k + 1}
        k += 1
    # A pair that never found a stable canvas is a pair that measured a RESIZE. It used to be returned
    # and used anyway, which is how a check passes by luck: the numbers are real, they are just not about
    # the thing under test. Refuse instead.
    return {'a': a, 'b': b, 'canvas': [s0['canvas'], s1['canvas']], 'fps': s0['fps'], 'tries': k, 'dirty': True}


out['running'] = clean_pair('run')
br = probe()['btnRect']
click(br[0] + br[2] / 2, br[1] + br[3] / 2)
time.sleep(1.2)
out['paused_state'] = probe()
out['paused'] = clean_pair('pz')
br = probe()['btnRect']
click(br[0] + br[2] / 2, br[1] + br[3] / 2)
time.sleep(1.2)
out['resumed_state'] = probe()
out['resumed'] = clean_pair('rs')
_cleanup()

# A check that only prints cannot fail, so it is not a gate. Measure the pairs here and refuse:
# the paused pair must move less than a tenth of the resumed pair, and the resumed pair must move at
# all. Linear-light mean |dL| over the water band, the same metric the record quotes.
import numpy as np
from PIL import Image





def lin(a):
    a = a / 255.0
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def motion(pair):
    a = np.asarray(Image.open(pair['a']).convert('RGB'), dtype=np.float64)
    b = np.asarray(Image.open(pair['b']).convert('RGB'), dtype=np.float64)
    la = 0.2126 * lin(a[:, :, 0]) + 0.7152 * lin(a[:, :, 1]) + 0.0722 * lin(a[:, :, 2])
    lb = 0.2126 * lin(b[:, :, 0]) + 0.7152 * lin(b[:, :, 1]) + 0.0722 * lin(b[:, :, 2])
    h = la.shape[0]
    return float(np.abs(la[int(h * .45):int(h * .95), :] - lb[int(h * .45):int(h * .95), :]).mean())


m_paused, m_resumed = motion(out['paused']), motion(out['resumed'])
out['motion'] = {'paused': m_paused, 'resumed': m_resumed,
                 'ratio': (m_paused / m_resumed) if m_resumed else None}
print(json.dumps(out, indent=1))
for name in ('running', 'paused', 'resumed'):
    if out[name].get('dirty'):
        print('REFUSED: the %s pair never had a stable canvas in %d tries (%s) - it measured a resize'
              % (name, out[name]['tries'], out[name]['canvas']))
        sys.exit(8)
if m_resumed < 0.002:
    print('REFUSED: the resumed pair does not move (%.6f), so the paused reading means nothing' % m_resumed)
    sys.exit(5)
if m_paused > 0.10 * m_resumed:
    print('REFUSED: paused moves %.6f against resumed %.6f - more than a tenth of it' % (m_paused, m_resumed))
    sys.exit(6)
print('OK: paused %.6f is %.1f per cent of resumed %.6f' % (m_paused, 100 * m_paused / m_resumed, m_resumed))
