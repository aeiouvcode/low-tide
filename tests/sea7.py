"""Three focused interaction measurements the first pass could not settle.

    python3 tests/sea7.py <outprefix> [W H DPR]

1. TAB ORDER: presses Tab eight times and records what gains focus and where the page scrolls to,
   so "is the PAUSE button keyboard-reachable" is answered by the order rather than by a guess.
2. THE RETURN LINK: installs a capture-phase click listener, dispatches a real mouse click on the
   link's centre, then reads whether a click event reached it and where the page ended up; a JS
   .click() follows as a control, so a dead link and a dead input pipeline are told apart.
3. MOTION: pairs of screenshots MOTION_GAP seconds apart in the running state and in the paused
   state. The running pair is the positive control - if it does not differ, the instrument cannot
   see motion and the paused reading means nothing.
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
GAP = float(os.environ.get('MOTION_GAP', '10'))

PROBE = r"""JSON.stringify((()=>{
 const b=document.querySelector('#motion'),br=b.getBoundingClientRect();
 const a=document.activeElement;
 return {y:Math.round(scrollY),active:a?a.tagName.toLowerCase()+(a.id?'#'+a.id:'')+(a.className?'.'+String(a.className).trim():''):null,
  activeText:a?(a.textContent||'').trim().slice(0,28):null, activeHref:a&&a.getAttribute?a.getAttribute('href'):null,
  outline:a?getComputedStyle(a).outlineWidth+' '+getComputedStyle(a).outlineStyle+' '+getComputedStyle(a).outlineColor:null,
  paused:(window.__pauseMotion===undefined?null:window.__pauseMotion),
  btnText:b.textContent.trim(), pressed:b.getAttribute('aria-pressed'),
  btnRect:[Math.round(br.left),Math.round(br.top),Math.round(br.width),Math.round(br.height)],
  fps:(window.__fps===undefined?null:window.__fps), scale:(window.__renderScale===undefined?null:window.__renderScale),
  gl:(typeof window.__gl==='string'?window.__gl:null), lastClick:(window.__lastClick===undefined?null:window.__lastClick)};
})())"""


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sea7-%d' % os.getpid(), '--hide-scrollbars',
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
time.sleep(10)
out = {}


def ev(expr):
    r = send('Runtime.evaluate', {'expression': expr, 'returnByValue': True}, session=sess)
    return r['result'].get('value')


def probe(tag):
    s = json.loads(ev(PROBE)); s['tag'] = tag
    return s


def shot(tag):
    p = '%s-%s.png' % (OUT, tag)
    open(p, 'wb').write(base64.b64decode(send('Page.captureScreenshot', {'format': 'png'}, session=sess)['data']))
    return p


def click(x, y):
    send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 1}, session=sess)
    send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 0}, session=sess)


def key(k, code, vk, text=None):
    send('Input.dispatchKeyEvent', {'type': 'rawKeyDown', 'key': k, 'code': code, 'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk}, session=sess)
    if text:
        send('Input.dispatchKeyEvent', {'type': 'char', 'key': k, 'code': code, 'text': text, 'windowsVirtualKeyCode': vk}, session=sess)
    send('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': k, 'code': code, 'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk}, session=sess)


out['start'] = probe('start')
# 1. tab order
ev('document.body.focus();window.scrollTo(0,0);')
time.sleep(0.3)
tabs = []
for i in range(8):
    key('Tab', 'Tab', 9)
    time.sleep(0.35)
    tabs.append(probe('tab%d' % (i + 1)))
out['tabs'] = tabs

# 2. the return link
ev('window.scrollTo(0,document.documentElement.scrollHeight-innerHeight);')
time.sleep(1.6)
ev("window.__lastClick=null;document.addEventListener('click',e=>{window.__lastClick=(e.target.tagName+'.'+String(e.target.className||'').trim()+' href='+(e.target.getAttribute&&e.target.getAttribute('href')))},true);")
lr = json.loads(ev("JSON.stringify((()=>{const l=document.querySelector('.return-link').getBoundingClientRect();return [l.left,l.top,l.width,l.height]})())"))
out['link_rect'] = lr
before = probe('before-link-click')
click(lr[0] + lr[2] / 2, lr[1] + lr[3] / 2)
time.sleep(4.0)
out['after_mouse_click'] = probe('after-mouse-click')
ev("document.querySelector('.return-link').click();")
time.sleep(4.0)
out['after_js_click'] = probe('after-js-click')

# 3. motion, running then paused
ev('window.scrollTo(0,0);')
time.sleep(1.5)
out['run_a'] = shot('run-a'); time.sleep(GAP); out['run_b'] = shot('run-b')
out['running'] = probe('running')
br = out['running']['btnRect']
click(br[0] + br[2] / 2, br[1] + br[3] / 2)
time.sleep(0.8)
out['paused_state'] = probe('paused')
out['pz_a'] = shot('paused-a'); time.sleep(GAP); out['pz_b'] = shot('paused-b')
out['paused_after'] = probe('paused-after')
print(json.dumps(out, indent=1))
_cleanup()
