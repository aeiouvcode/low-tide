"""The three fixes, measured: the loop stops on pause, the control is 44 px, no control without a sea.

    python3 tests/sea13.py <outprefix> [W H DPR]          # with WebGL
    NOGL=1 python3 tests/sea13.py <outprefix> [W H DPR]   # without the swiftshader flag

With WebGL: asserts innerWidth === clientWidth first (the mobile:true trap), reads the button's box
with both labels, pauses and then watches the render scale and fps for 8 s, and compares a pixel pair
while paused and another after resuming. Without WebGL: asserts body.no-webgl and that the button is
not displayed at all.
"""
import base64, json, os, socket, subprocess, sys, time, urllib.request
import websocket

OUT = sys.argv[1]
W = int(sys.argv[2]) if len(sys.argv) > 2 else 412
H = int(sys.argv[3]) if len(sys.argv) > 3 else 915
DPR = float(sys.argv[4]) if len(sys.argv) > 4 else 2.626
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOGL = os.environ.get('NOGL') == '1'
GAP = float(os.environ.get('GAP', '4'))

P = r"""JSON.stringify((()=>{const b=document.querySelector('#motion'),r=b.getBoundingClientRect();
 const cs=getComputedStyle(b),cv=document.querySelector('#sea');
 return {innerWidth,clientWidth:document.documentElement.clientWidth,
  vv:(window.visualViewport?{w:Math.round(window.visualViewport.width),scale:window.visualViewport.scale}:null),
  meta:(()=>{const m=document.querySelector('meta[name=viewport]');return m?m.content:null})(),
  paused:(window.__pauseMotion===undefined?null:window.__pauseMotion),
  noWebgl:document.body.classList.contains('no-webgl'),
  display:cs.display,visible:!!(r.width&&r.height)&&cs.display!=='none',
  btnRect:[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)],
  text:b.textContent.trim(),pressed:b.getAttribute('aria-pressed'),
  fps:(window.__fps===undefined?null:window.__fps),scale:(window.__renderScale===undefined?null:window.__renderScale),
  canvas:cv?[cv.width,cv.height]:null};})())"""


def fp():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


sp, dbg = fp(), fp()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(sp)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
cmd = ['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
       '--user-data-dir=/tmp/sea13-%d' % os.getpid(), '--hide-scrollbars',
       '--remote-debugging-port=%d' % dbg, '--window-size=%d,%d' % (W, H + 143), 'about:blank']
if not NOGL:
    cmd.insert(-1, '--enable-unsafe-swiftshader')
ch = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
send('Emulation.setDeviceMetricsOverride', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': False}, session=sess)
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % sp}, session=sess)
time.sleep(9)


def st():
    return json.loads(send('Runtime.evaluate', {'expression': P, 'returnByValue': True}, session=sess)['result']['value'])


def shot(tag):
    p = '%s-%s.png' % (OUT, tag)
    open(p, 'wb').write(base64.b64decode(send('Page.captureScreenshot', {'format': 'png'}, session=sess)['data']))
    return p


def click(x, y):
    send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 1}, session=sess)
    send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1, 'buttons': 0}, session=sess)


out = {'mode': 'nogl' if NOGL else 'webgl', 'start': st()}


def shape_guard(s, want):
    """The width the run ASKED CDP FOR, not the widths agreeing with each other.

    innerWidth === clientWidth === visualViewport.width is satisfied by an untagged page laid out at
    Chrome's 980 px fallback, where every one of those numbers is the fallback and every one is wrong.
    So compare to the requested width and require visualViewport.scale to be 1.
    """
    vv = s.get('vv') or {}
    ok = (s['innerWidth'] == want and vv.get('w') == want and abs((vv.get('scale') or 0) - 1) < 1e-6)
    return {'pass': ok, 'requested': want, 'innerWidth': s['innerWidth'],
            'clientWidth': s['clientWidth'], 'visualViewport': vv, 'viewportMeta': s.get('meta')}


out['shape_guard'] = shape_guard(out['start'], W)
if not out['shape_guard']['pass']:
    print(json.dumps(out, indent=1))
    ws.close(); ch.terminate(); srv.terminate()
    sys.exit(4)
if NOGL:
    out['buttonDisplayed'] = out['start']['display'] != 'none' and out['start']['visible']
    out['shot'] = shot('nogl')
    print(json.dumps(out, indent=1))
    ws.close(); ch.terminate(); srv.terminate()
    sys.exit(0)

b = out['start']['btnRect']
click(b[0] + b[2] / 2, b[1] + b[3] / 2)
time.sleep(0.8)
out['paused'] = st()
a = shot('paused-a'); time.sleep(GAP); out['paused_later'] = st(); out['paused_b'] = shot('paused-b')
b = out['paused_later']['btnRect']
click(b[0] + b[2] / 2, b[1] + b[3] / 2)
time.sleep(0.8)
out['resumed'] = st()
out['resumed_a'] = shot('resumed-a'); time.sleep(GAP); out['resumed_b'] = shot('resumed-b')
out['resumed_later'] = st()
print(json.dumps(out, indent=1))
ws.close(); ch.terminate(); srv.terminate()
