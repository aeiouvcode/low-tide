"""Water capture: the delivered 1280x800 frame, type hidden, clock frozen, scene pinned.

    python3 tests/wcap.py <outdir> <scene:label,...> <t...> [--shader PATH]

Builds the page into a temp dir (the product files are never overwritten), appends the pin the
rest of tests/ uses, hides every text node the way S-*-nt.html does, and renders at 1280x800.

Two harness facts, both measured here rather than assumed:
  * this chrome's viewport is 143 px shorter than --window-size, so the window is 1280x943 for an
    800 px viewport, and the screenshot comes back 1280x943 with the page in the top 800 rows.
  * under --virtual-time-budget chrome services only a handful of rAF callbacks, all of them
    early, so a hook that waits for the load event lands after the last frame ever drawn. The
    pin is installed before shader.js instead. Without that, four different scenes returned
    byte-identical frames.

Prints the sha256 of the shader it rendered, because a measurement that does not name the file
it measured cannot be checked.
"""
import sys, os, shutil, subprocess, hashlib, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 800
WIN = '%d,%d' % (W, H + 143)

NOTEXT = ('<style>.panel .stage h1,.panel .stage h2,.panel .stage p,.eyebrow,.period,.mast,'
          '.rail,.vertical,.opening-footer,footer,.seastate,.scrim,.plate{visibility:hidden!important}'
          '</style>')

PIN = """<script>
(function(){window.clockfreeze=1;const raf=window.requestAnimationFrame.bind(window);
window.requestAnimationFrame=function(cb){return raf(function(){cb(1000)})};
const p=new URLSearchParams(location.search);
const sc=parseFloat(p.get('scene')||'0');
window.__t=parseFloat(p.get('t')||'0');
window.__pinScene=sc;
Object.defineProperty(window,'__scene',{get:function(){return sc},set:function(){},configurable:false});
})();
</script>"""


def build(shader, css=''):
    idx = open(os.path.join(ROOT, 'index.html')).read()
    # seastate.js is dropped: it fetches a forecast that is not served here and it rewrites the
    # hour-driven scene. Nothing else about the page changes.
    idx = idx.replace('<script src="seastate.js" defer></script>', '')
    idx = idx.replace('<script src="shader.js" defer></script>', PIN + '<script src="shader.js" defer></script>')
    out = idx.replace('<head>', '<head>' + NOTEXT + ('<style>' + css + '</style>' if css else ''), 1)
    d = tempfile.mkdtemp(prefix='wpage')
    open(os.path.join(d, 'W.html'), 'w').write(out)
    for f in ('style.css', 'site.js'):
        shutil.copy(os.path.join(ROOT, f), os.path.join(d, f))
    shutil.copy(shader, os.path.join(d, 'shader.js'))
    return d


DPR = 1


def chrome(url, out):
    a = ['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
         '--user-data-dir=/tmp/wc%d' % os.getpid(), '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=%g' % DPR,
         '--window-size=' + WIN, '--virtual-time-budget=4000', '--screenshot=' + out]
    subprocess.run(a + [url], capture_output=True, text=True, timeout=180)


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    specs = []
    for s in sys.argv[2].split(','):
        scene, label = s.split(':')
        specs.append((float(scene), label))
    rest = sys.argv[3:]
    shader = os.path.join(ROOT, 'shader.js')
    css = ''
    global W, H, WIN
    if '--viewport' in rest:
        i = rest.index('--viewport')
        W, H = [int(v) for v in rest[i + 1].split('x')]
        WIN = '%d,%d' % (W, H + 143)
        rest = rest[:i] + rest[i + 2:]
    dpr = 1
    if '--dpr' in rest:
        i = rest.index('--dpr')
        dpr = float(rest[i + 1])
        rest = rest[:i] + rest[i + 2:]
    if '--css' in rest:
        i = rest.index('--css')
        css = rest[i + 1]
        rest = rest[:i] + rest[i + 2:]
    if '--shader' in rest:
        i = rest.index('--shader')
        shader = os.path.abspath(rest[i + 1])
        rest = rest[:i] + rest[i + 2:]
    ts = [float(x) for x in rest] or [12.0]
    globals()['DPR'] = dpr
    d = build(shader, css)
    sha = hashlib.sha256(open(shader, 'rb').read()).hexdigest()
    print('shader %s sha256 %s' % (os.path.relpath(shader, ROOT) if shader.startswith(ROOT) else shader, sha), flush=True)
    port = int(os.environ.get('PORT', '8911'))
    srv = subprocess.Popen(['python3', '-m', 'http.server', str(port)], cwd=d,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    try:
        for scene, label in specs:
            for t in ts:
                p = os.path.join(outdir, '%s-s%.2f-t%g.png' % (label, scene, t))
                chrome('http://localhost:%d/W.html?scene=%.4f&t=%g' % (port, scene, t), p)
                print('wrote %s %d bytes' % (p, os.path.getsize(p) if os.path.exists(p) else -1), flush=True)
    finally:
        srv.terminate()
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    main()
