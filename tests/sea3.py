"""Measure the live forecast line in three states, on the page as it is deployed.

    python3 /downloads/sea3.py success|blocked|offline <outprefix> [W H DPR]

Serves the repo over http, drives headless chrome over CDP in REAL time (no virtual
time budget: under one, this chrome reads a deferred queue as unexecuted while a slow
image holds the load event open - see HANDOFF 09:09), waits for the fetch to settle,
reads the DOM, the resource timing and a screenshot.

States:
  success  the real endpoint, unmodified network
  blocked  the endpoint host mapped to a dead port (connection refused)
  offline  every host unresolvable except localhost (the page's whole network gone)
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


STATE = sys.argv[1]
OUT = sys.argv[2]
W = int(sys.argv[3]) if len(sys.argv) > 3 else 412
H = int(sys.argv[4]) if len(sys.argv) > 4 else 915
DPR = float(sys.argv[5]) if len(sys.argv) > 5 else 2.626
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAIT = float(os.environ.get('WAIT', '9'))

PROBE = r"""JSON.stringify((()=>{
 const el=document.querySelector('.opening .seastate');
 const r=el?el.getBoundingClientRect():null;
 const res=performance.getEntriesByType('resource')
   .filter(e=>/marine-api|open-meteo|ok\.json/.test(e.name))
   .map(e=>({url:e.name.slice(0,120),start:Math.round(e.startTime),respStart:Math.round(e.responseStart),
             dur:Math.round(e.duration),transfer:e.transferSize,encoded:e.encodedBodySize,
             proto:e.nextHopProtocol||null}));
 const cv=document.querySelector('canvas');
 const txt=document.body.innerText||'';
 const bad=[...document.querySelectorAll('.seastate,.badge,.placeholder,[data-state]')]
   .map(e=>(e.textContent||'').trim().slice(0,60));
 return {present:!!el, text:el?el.textContent:null, title:el?el.getAttribute('title'):null,
   rect:r?[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]:null,
   canvas:cv?[cv.width,cv.height]:null, stage:!!document.querySelector('.opening .stage'),
   h1:(document.querySelector('.opening h1')||{textContent:''}).textContent.replace(/\s+/g,' ').trim().slice(0,60),
   eyebrow:(document.querySelector('.opening .eyebrow')||{textContent:''}).textContent.replace(/\s+/g,' ').trim().slice(0,40),
   cue:(document.querySelector('.opening .cue,.opening-footer')||{textContent:''}).textContent.replace(/\s+/g,' ').trim().slice(0,40),
   mech:(document.querySelector('.mech')||{textContent:''}).textContent.replace(/\s+/g,' ').trim().slice(0,90),
   bodyChars:txt.length, other:bad, resources:res,
   load:Math.round(performance.timing.loadEventEnd-performance.timing.navigationStart)};
})())"""


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
cmd = ['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
       '--user-data-dir=/tmp/sea3-%d' % os.getpid(), '--hide-scrollbars',
       '--force-device-scale-factor=%s' % DPR, '--remote-debugging-port=%d' % dbg,
       '--window-size=%d,%d' % (W, H + 143), 'about:blank']
if STATE == 'blocked':
    cmd.insert(-1, '--host-resolver-rules=MAP marine-api.open-meteo.com 127.0.0.1:1')
elif STATE == 'offline':
    cmd.insert(-1, '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1')
ch = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(60):
    try:
        v = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/version' % dbg, timeout=1))
        ws_url = v['webSocketDebuggerUrl']
        break
    except Exception:
        time.sleep(0.25)
assert ws_url, 'no devtools'
ws = websocket.create_connection(ws_url, timeout=30)
n = [0]


def send(method, params=None, session=None):
    n[0] += 1
    msg = {'id': n[0], 'method': method, 'params': params or {}}
    if session:
        msg['sessionId'] = session
    ws.send(json.dumps(msg))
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
t0 = time.time()
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % srv_port}, session=sess)
time.sleep(WAIT)
if os.environ.get('PLANT') == '1':
    # Two-direction standard: a line that IS there must be caught. Planting one in a state that must
    # show none proves the assertion can fail, which is the only thing that makes its pass mean anything.
    send('Runtime.evaluate', {'expression':
         "(()=>{const p=document.createElement('p');p.className='seastate';"
         "p.textContent='PLANTED';document.querySelector('.opening .stage').appendChild(p)})()"},
         session=sess)
    time.sleep(0.4)
r = send('Runtime.evaluate', {'expression': PROBE, 'returnByValue': True,
                              'awaitPromise': False}, session=sess)
probe = json.loads(r['result']['value'])
probe['state'] = STATE
probe['wall_s'] = round(time.time() - t0, 2)
probe['viewport'] = [W, H, DPR]
shot = send('Page.captureScreenshot', {'format': 'png'}, session=sess)
png = OUT + '.png'
open(png, 'wb').write(base64.b64decode(shot['data']))
probe['screenshot'] = png
print(json.dumps(probe, indent=1))
# The verdict. Only a state where a response arrived and parsed may carry the line.
EXPECT = {'success': True, 'blocked': False, 'offline': False}[STATE]
if probe['present'] != EXPECT:
    print('REFUSED: state %s expected line=%s, found line=%s' % (STATE, EXPECT, probe['present']))
    sys.exit(7)
print('OK: state %s, line %s as expected, %d chars of body text' % (STATE, 'present' if probe['present'] else 'absent', probe['bodyChars']))
_cleanup()
