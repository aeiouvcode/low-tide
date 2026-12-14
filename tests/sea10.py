"""Is the PAUSE button operable from the keyboard: focus it, read the focus ring, press Enter, press Space."""
import base64, json, os, socket, subprocess, sys, time, urllib.request
import websocket

OUT = sys.argv[1]
W, H, DPR = (int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (412, 915, 2.626)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = r"""JSON.stringify((()=>{const b=document.querySelector('#motion');const a=document.activeElement;const cs=a?getComputedStyle(a):null;
 return {active:a?a.tagName.toLowerCase()+(a.id?'#'+a.id:''):null,outline:cs?cs.outlineWidth+' '+cs.outlineStyle+' '+cs.outlineColor:null,
 paused:window.__pauseMotion,btnText:b.textContent.trim(),pressed:b.getAttribute('aria-pressed'),
 rect:(()=>{const r=b.getBoundingClientRect();return [Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]})()}})())"""


def fp():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


sp, dbg = fp(), fp()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(sp)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
ch = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
                       '--user-data-dir=/tmp/sea10-%d' % os.getpid(), '--hide-scrollbars',
                       '--enable-unsafe-swiftshader', '--force-device-scale-factor=%s' % DPR,
                       '--remote-debugging-port=%d' % dbg, '--window-size=%d,%d' % (W, H + 143),
                       'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
send('Emulation.setDeviceMetricsOverride', {'width': W, 'height': H, 'deviceScaleFactor': DPR, 'mobile': True}, session=sess)
send('Page.navigate', {'url': 'http://127.0.0.1:%d/index.html' % sp}, session=sess)
time.sleep(9)


def st():
    return json.loads(send('Runtime.evaluate', {'expression': P, 'returnByValue': True}, session=sess)['result']['value'])


def key(k, c, vk, txt=None):
    send('Input.dispatchKeyEvent', {'type': 'rawKeyDown', 'key': k, 'code': c, 'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk}, session=sess)
    if txt:
        send('Input.dispatchKeyEvent', {'type': 'char', 'key': k, 'code': c, 'text': txt, 'windowsVirtualKeyCode': vk}, session=sess)
    send('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': k, 'code': c, 'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk}, session=sess)


out = {'start': st()}
send('Runtime.evaluate', {'expression': 'document.body.focus();window.scrollTo(0,0);'}, session=sess)
time.sleep(0.3)
key('Tab', 'Tab', 9); time.sleep(0.3)
key('Tab', 'Tab', 9); time.sleep(0.4)
out['focused_button'] = st()
key('Enter', 'Enter', 13, '\r'); time.sleep(0.8)
out['after_enter'] = st()
key(' ', 'Space', 32, ' '); time.sleep(0.8)
out['after_space'] = st()
print(json.dumps(out, indent=1))
ws.close(); ch.terminate(); srv.terminate()
