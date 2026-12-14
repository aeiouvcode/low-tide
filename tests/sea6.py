"""The interaction, measured: PAUSE, keyboard, the return link, and what scroll does to the light.

    python3 tests/sea6.py interact <outprefix> [W H DPR]
    python3 tests/sea6.py light    <outprefix> [W H DPR]

INTERACT drives real input through CDP (mouse press/release on the button's own centre, Tab and
Enter and Space through the key pipeline) and screenshots pairs 1.3 s apart in each state, so the
caller can measure motion from pixels instead of trusting a flag. LIGHT walks scroll offsets and
screenshots each, so frame luminance against scroll can be measured from pixels too.

Every state read includes the button's own text, aria-label and aria-pressed, what element is at
its centre, and the window flags the page exposes, so a state that says "paused" and a frame that
does not move can be compared rather than assumed equal.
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


MODE = sys.argv[1]
OUT = sys.argv[2]
W = int(sys.argv[3]) if len(sys.argv) > 3 else 412
H = int(sys.argv[4]) if len(sys.argv) > 4 else 915
DPR = float(sys.argv[5]) if len(sys.argv) > 5 else 2.626
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RM = os.environ.get('RM') == '1'
GAP = float(os.environ.get('GAP', '1.3'))

STATE = r"""JSON.stringify((()=>{
 const b=document.querySelector('#motion');const r=b?b.getBoundingClientRect():null;
 const cs=b?getComputedStyle(b):null;
 const at=r?document.elementFromPoint(r.left+r.width/2,r.top+r.height/2):null;
 const link=document.querySelector('.return-link');const lr=link?link.getBoundingClientRect():null;
 return {y:Math.round(scrollY), scene:(window.__scene===undefined?null:window.__scene),
  paused:(window.__pauseMotion===undefined?null:window.__pauseMotion),
  btn:b?{text:b.textContent.trim(),label:b.getAttribute('aria-label'),pressed:b.getAttribute('aria-pressed'),
         rect:[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)],
         font:cs.fontSize, outline:cs.outlineWidth+' '+cs.outlineStyle, cursor:cs.cursor}:null,
  atCentre:at?(at.tagName.toLowerCase()+(at.id?'#'+at.id:'')+'.'+String(at.className||'').trim().replace(/\s+/g,'.')):null,
  active:document.activeElement?document.activeElement.tagName.toLowerCase()+(document.activeElement.id?'#'+document.activeElement.id:''):null,
  rm:matchMedia('(prefers-reduced-motion:reduce)').matches,
  fps:(window.__fps===undefined?null:window.__fps), scale:(window.__renderScale===undefined?null:window.__renderScale),
  stageOpacity:(()=>{const s=document.querySelector('.opening .stage');return s?getComputedStyle(s).opacity:null})(),
  link:lr?[Math.round(lr.left),Math.round(lr.top),Math.round(lr.width),Math.round(lr.height)]:null};
})())"""


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


srv_port, dbg = free_port(), free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(srv_port)], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
time.sleep(0.8)
cmd = ['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
       '--user-data-dir=/tmp/sea6-%d' % os.getpid(), '--hide-scrollbars',
       '--force-device-scale-factor=%s' % DPR, '--remote-debugging-port=%d' % dbg,
       '--window-size=%d,%d' % (W, H + 143), 'about:blank']
if RM:
    cmd.insert(-1, '--force-prefers-reduced-motion')
ch = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

log = []


def state(tag):
    r = send('Runtime.evaluate', {'expression': STATE, 'returnByValue': True}, session=sess)
    s = json.loads(r['result']['value'])
    s['tag'] = tag
    log.append(s)
    return s


def shot(tag):
    p = '%s-%s.png' % (OUT, tag)
    r = send('Page.captureScreenshot', {'format': 'png'}, session=sess)
    open(p, 'wb').write(base64.b64decode(r['data']))
    return p


def pair(tag):
    a = shot(tag + '-a')
    time.sleep(GAP)
    b = shot(tag + '-b')
    return [a, b]


def click(x, y):
    send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left',
                                      'clickCount': 1, 'buttons': 1}, session=sess)
    send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left',
                                      'clickCount': 1, 'buttons': 0}, session=sess)


def key(k, code, vk, text=None):
    send('Input.dispatchKeyEvent', {'type': 'rawKeyDown', 'key': k, 'code': code,
                                    'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk}, session=sess)
    if text:
        send('Input.dispatchKeyEvent', {'type': 'char', 'key': k, 'code': code, 'text': text,
                                        'windowsVirtualKeyCode': vk}, session=sess)
    send('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': k, 'code': code,
                                    'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk}, session=sess)


if MODE == 'interact':
    s0 = state('running')
    s0['pairs'] = pair('running')
    bx, by = s0['btn']['rect'][0] + s0['btn']['rect'][2] / 2, s0['btn']['rect'][1] + s0['btn']['rect'][3] / 2
    click(bx, by)
    time.sleep(0.6)
    s1 = state('after-click-1')
    s1['pairs'] = pair('paused')
    click(bx, by)
    time.sleep(0.6)
    s2 = state('after-click-2')
    s2['pairs'] = pair('resumed')
    # keyboard: Tab to the first focusable, then Enter
    send('Runtime.evaluate', {'expression': 'document.body.focus();window.scrollTo(0,0);'}, session=sess)
    time.sleep(0.3)
    key('Tab', 'Tab', 9)
    time.sleep(0.3)
    key('Tab', 'Tab', 9)
    time.sleep(0.4)
    s3 = state('after-tab2')
    s3['pairs'] = pair('after-tab')
    key('Enter', 'Enter', 13, '\r')
    time.sleep(0.6)
    s4 = state('after-enter')
    s4['pairs'] = pair('after-enter')
    key(' ', 'Space', 32, ' ')
    time.sleep(0.6)
    s5 = state('after-space')
    # the return link: to the bottom, click it, read where the page ends up
    send('Runtime.evaluate', {'expression': 'window.scrollTo(0,document.documentElement.scrollHeight-innerHeight);'}, session=sess)
    time.sleep(1.5)
    s6 = state('at-bottom')
    s6['linkAtCentre']=json.loads(send('Runtime.evaluate',{'expression':"JSON.stringify((()=>{const l=document.querySelector('.return-link').getBoundingClientRect();const e=document.elementFromPoint(l.left+l.width/2,l.top+l.height/2);return e?(e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+'.'+String(e.className||'').trim()):null})())",'returnByValue':True},session=sess)['result']['value'])
    if s6['link']:
        lx, ly = s6['link'][0] + s6['link'][2] / 2, s6['link'][1] + s6['link'][3] / 2
        click(lx, ly)
        time.sleep(float(os.environ.get('LINKWAIT','5')))
        s7 = state('after-return-link')
        s7['shot'] = shot('after-return-link')
else:
    for y in [0, 300, 750, 1200, 1800, 2400, 3000]:
        send('Runtime.evaluate', {'expression': 'window.scrollTo(0,%d);dispatchEvent(new Event("scroll"));' % y}, session=sess)
        time.sleep(1.2)
        s = state('y%d' % y)
        s['shot'] = shot('y%04d' % y)

print(json.dumps(log, indent=1))
_cleanup()
