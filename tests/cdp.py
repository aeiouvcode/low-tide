"""A dependency-free CDP screenshot: a true CSS width, which --window-size cannot give.

    import cdp
    cdp.shot(url, out_png, width=412, height=915, dpr=3)
    cdp.evaluate(url, 'expression', width=412, height=915, dpr=3)

WHY THIS EXISTS: headless chrome clamps --window-size to a 500 px minimum width, so a 390 or 412 px
request lays out at 500 and every box coordinate calibrated against it is a coordinate in a composition
nobody sees. CDP's Emulation.setDeviceMetricsOverride is the only way to a true narrow layout, and it
needs no third-party package - the WebSocket client below is 40 lines of stdlib.

`mobile` is False on purpose: mobile=True makes this chrome lay out at a further 1.23x the visual width
(innerWidth 508 against clientWidth 412 at a 412 request), which is a second, silent inflation.
"""
import atexit, base64, json, os, signal, socket, subprocess, sys, time, urllib.request

CHROME = 'google-chrome'


def _ws_connect(url):
    """Minimal WebSocket client: handshake, masked send, unmasked receive. Text frames only."""
    assert url.startswith('ws://')
    rest = url[5:]
    hostport, path = rest.split('/', 1)
    host, port = hostport.split(':')
    s = socket.create_connection((host, int(port)), timeout=30)
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall(('GET /%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
               'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n'
               % (path, hostport, key)).encode())
    buf = b''
    while b'\r\n\r\n' not in buf:
        buf += s.recv(4096)
    assert b'101' in buf.split(b'\r\n')[0], buf[:200]
    return s


def _send(s, obj):
    data = json.dumps(obj).encode()
    mask = os.urandom(4)
    n = len(data)
    if n < 126:
        head = bytes([0x81, 0x80 | n])
    elif n < 65536:
        head = bytes([0x81, 0x80 | 126]) + n.to_bytes(2, 'big')
    else:
        head = bytes([0x81, 0x80 | 127]) + n.to_bytes(8, 'big')
    s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))


def _recv(s):
    def rd(n):
        b = b''
        while len(b) < n:
            c = s.recv(n - len(b))
            if not c:
                raise IOError('closed')
            b += c
        return b
    h = rd(2)
    ln = h[1] & 0x7f
    if ln == 126:
        ln = int.from_bytes(rd(2), 'big')
    elif ln == 127:
        ln = int.from_bytes(rd(8), 'big')
    payload = rd(ln)
    return json.loads(payload.decode())


_SESSIONS = []


class Session:
    def __init__(self, width, height, dpr, mobile=False):
        self.profile = '/tmp/cdp-%d-%d' % (os.getpid(), int(time.time() * 1000) % 100000)
        self.port = 9300 + (os.getpid() % 500)
        self.proc = subprocess.Popen(
            [CHROME, '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
             '--user-data-dir=' + self.profile, '--enable-unsafe-swiftshader', '--hide-scrollbars',
             '--remote-debugging-port=%d' % self.port, 'about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        ws_url = None
        for _ in range(80):
            try:
                tabs = json.load(urllib.request.urlopen(
                    'http://127.0.0.1:%d/json/list' % self.port, timeout=1))
                pages = [t for t in tabs if t.get('type') == 'page']
                if pages:
                    ws_url = pages[0]['webSocketDebuggerUrl']
                    break
            except Exception:
                time.sleep(0.25)
        assert ws_url, 'no devtools page target'
        _SESSIONS.append(self)
        self.s = _ws_connect(ws_url)
        self.n = 0
        self.cmd('Page.enable')
        self.cmd('Runtime.enable')
        self.cmd('Emulation.setDeviceMetricsOverride',
                 {'width': width, 'height': height, 'deviceScaleFactor': dpr, 'mobile': mobile})
        self.cmd('Page.navigate', {'url': 'about:blank'})

    def cmd(self, method, params=None):
        self.n += 1
        _send(self.s, {'id': self.n, 'method': method, 'params': params or {}})
        while True:
            r = _recv(self.s)
            if r.get('id') == self.n:
                if 'error' in r:
                    raise RuntimeError('%s: %s' % (method, r['error']))
                return r.get('result', {})

    def goto(self, url, settle=2.6):
        self.cmd('Page.navigate', {'url': url})
        time.sleep(settle)

    def evaluate(self, expr):
        r = self.cmd('Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return r['result'].get('value')

    def shape(self):
        return self.evaluate("JSON.stringify({iw:innerWidth,ih:innerHeight,dpr:devicePixelRatio,"
                             "cw:document.documentElement.clientWidth,"
                             "vv:window.visualViewport?Math.round(window.visualViewport.width):null,"
                             "vs:window.visualViewport?window.visualViewport.scale:null,"
                             "meta:(document.querySelector('meta[name=viewport]')||{}).content})")

    def screenshot(self, path):
        d = self.cmd('Page.captureScreenshot', {'format': 'png'})
        open(path, 'wb').write(base64.b64decode(d['data']))

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass
        # SIGTERM first and wait: chrome must reap its own children. A SIGKILLed chrome leaves every
        # renderer, zygote and crashpad orphaned, and this container's PID 1 does not reap them - 723
        # zombies accumulated in one session and new browsers then failed to start a GPU process.
        # killpg is only the fallback, and it is safe because the browser owns its own session.
        try:
            self.proc.terminate()
            self.proc.wait(timeout=10)
        except Exception:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
            except Exception:
                pass
            try:
                self.proc.wait(timeout=5)
            except Exception:
                pass
        _rm(self.profile)


def _rm(path):
    import shutil
    for _ in range(12):            # a dying chrome recreates a skeleton directory for a while
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path):
            return
        time.sleep(0.3)


def _cleanup_all(*_a):
    for s in list(_SESSIONS):
        try:
            s.close()
        except Exception:
            pass
        _rm(s.profile)


atexit.register(_cleanup_all)
for _sig in (signal.SIGTERM, signal.SIGINT):
    signal.signal(_sig, lambda *a: (_cleanup_all(), sys.exit(1)))


def with_session(width, height, dpr, fn, mobile=False):
    s = Session(width, height, dpr, mobile=mobile)
    try:
        return fn(s)
    finally:
        s.close()


def shot(url, out, width=412, height=915, dpr=3, settle=2.6):
    def go(s):
        s.goto(url, settle)
        shape = json.loads(s.shape())
        s.screenshot(out)
        return shape
    return with_session(width, height, dpr, go)


def evaluate(url, expr, width=412, height=915, dpr=3, settle=2.6):
    def go(s):
        s.goto(url, settle)
        return s.evaluate(expr)
    return with_session(width, height, dpr, go)
