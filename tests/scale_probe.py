"""Is the adaptive render scale converging or oscillating? Sample it and find out.

    python3 tests/scale_probe.py <outjson> [W H DPR] [SECONDS]

sea9's pairs kept landing on a canvas that changed between the two shots, and three retries was a guess
about how long convergence takes. This samples __renderScale and the canvas size once a second for the
given duration and prints the series, so the fix can be a bounded wait on a condition rather than a
count, and so a scale that never settles can be told apart from one that settles slowly.
"""
import json, os, socket, subprocess, sys, time, urllib.request
import websocket

OUT = sys.argv[1]
W = int(sys.argv[2]) if len(sys.argv) > 2 else 412
H = int(sys.argv[3]) if len(sys.argv) > 3 else 915
DPR = float(sys.argv[4]) if len(sys.argv) > 4 else 2.626
SECS = float(sys.argv[5]) if len(sys.argv) > 5 else 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

P = ("JSON.stringify({t:Math.round(performance.now()/100)/10,"
     "scale:(window.__renderScale===undefined?null:window.__renderScale),"
     "fps:(window.__fps===undefined?null:window.__fps),"
     "canvas:(()=>{const c=document.querySelector('#sea');return c?[c.width,c.height]:null})()})")


def fp():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


sp, dbg = fp(), fp()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(sp)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sp-%d' % os.getpid(), '--hide-scrollbars',
                       '--enable-unsafe-swiftshader', '--remote-debugging-port=%d' % dbg,
                       '--window-size=%d,%d' % (W, H + 143), 'about:blank'],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
send('Emulation.setDeviceMetricsOverride',
     {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': False}, session=sess)
t0 = time.time()
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % sp}, session=sess)
series = []
while time.time() - t0 < SECS:
    time.sleep(1.0)
    r = send('Runtime.evaluate', {'expression': P, 'returnByValue': True}, session=sess)
    row = json.loads(r['result']['value'])
    row['wall'] = round(time.time() - t0, 1)
    series.append(row)
    print(row, flush=True)
json.dump(series, open(OUT, 'w'))
scales = [r['scale'] for r in series if r['scale'] is not None]
print('SCALES', scales)
# the two facts that decide the fix
if len(scales) >= 3:
    last = scales[-3:]
    print('TAIL_STABLE' if len(set(last)) == 1 else 'TAIL_STILL_MOVING', last)
ws.close()
try:
    ch.terminate(); ch.wait(timeout=10)
except Exception:
    try:
        os.killpg(os.getpgid(ch.pid), 9)
    except Exception:
        pass
srv.terminate()
import shutil
for _ in range(12):
    shutil.rmtree('/tmp/sp-%d' % os.getpid(), ignore_errors=True)
    if not os.path.exists('/tmp/sp-%d' % os.getpid()):
        break
    time.sleep(0.3)
