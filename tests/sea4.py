"""Where the forecast line is, and what is behind it, as the page is scrolled to night.

    python3 tests/sea4.py <outprefix> [W H DPR]

The line lives in `.opening .stage`, and the rebuild opens on THE LAST LIGHT, so the question
is not "how does the line look at night" but "is the line ever on screen over night water, and
if so what sits behind and in front of it". Scrolls the page in steps and reports, at each
step, the line's box, whether it is in the viewport, the shader's scene value, what element
is at the line's centre and corners, and whether any night-only element overlaps the box.
Screenshots at every step so the frame can be looked at rather than inferred.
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
STEPS = [float(x) for x in os.environ.get('STEPS', '0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.0').split(',')]

PROBE = r"""JSON.stringify((()=>{
 const el=document.querySelector('.opening .seastate');
 const r=el?el.getBoundingClientRect():null;
 const vh=innerHeight;
 const inside=r?(r.top<vh&&r.bottom>0&&r.right>0&&r.left<innerWidth):false;
 const at=(x,y)=>{const e=document.elementFromPoint(x,y);return e?(e.tagName.toLowerCase()+'.'+String(e.className||'').trim().replace(/\s+/g,'.')):null};
 const hits=r?{centre:at(r.left+r.width/2,r.top+r.height/2),tl:at(r.left+2,r.top+2),
               br:at(r.right-2,r.bottom-2)}:null;
 const overlaps=[...document.querySelectorAll('body *')].filter(e=>{
   if(e===el||(el&&el.contains(e))) return false;
   const s=getComputedStyle(e);
   if(s.display==='none'||s.visibility==='hidden'||parseFloat(s.opacity)===0) return false;
   const b=e.getBoundingClientRect();
   if(b.width<1||b.height<1) return false;
   return r?!(b.right<r.left||b.left>r.right||b.bottom<r.top||b.top>r.bottom):false;
 }).map(e=>({sel:e.tagName.toLowerCase()+'.'+String(e.className||'').trim().replace(/\s+/g,'.'),z:getComputedStyle(e).zIndex}));
 return {y:Math.round(scrollY), maxY:Math.round(document.documentElement.scrollHeight-innerHeight),
   scene:(window.__scene===undefined?null:window.__scene), hourScene:(window.__hourScene===undefined?null:window.__hourScene),
   docClass:document.documentElement.className||'', bodyClass:document.body.className||'',
   present:!!el, rect:r?[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]:null,
   inside, hits, overlaps:overlaps.slice(0,12),
   openingRect:(()=>{const o=document.querySelector('#opening');if(!o)return null;const b=o.getBoundingClientRect();
     return [Math.round(b.top),Math.round(b.bottom)]})()};
})())"""


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sea4-%d' % os.getpid(), '--hide-scrollbars',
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
for f in STEPS:
    send('Runtime.evaluate', {'expression':
         "(()=>{const m=document.documentElement.scrollHeight-innerHeight;"
         "window.scrollTo(0,Math.round(%f*m));dispatchEvent(new Event('scroll'));})()" % f}, session=sess)
    time.sleep(1.4)
    r = send('Runtime.evaluate', {'expression': PROBE, 'returnByValue': True}, session=sess)
    row = json.loads(r['result']['value'])
    row['step'] = f
    png = '%s-%02d.png' % (OUT, int(round(f * 100)))
    shot = send('Page.captureScreenshot', {'format': 'png'}, session=sess)
    open(png, 'wb').write(base64.b64decode(shot['data']))
    row['shot'] = png
    rows.append(row)
print(json.dumps(rows, indent=1))
_cleanup()
