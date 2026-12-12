"""Assert the headless viewport is the one the flags ask for, before any number is read off a frame.

The harness asks for `--window-size=W,H --force-device-scale-factor=D` and assumes the page lays out at W
CSS px with D device px per CSS px. It does not: headless Chrome clamps the window to a minimum width
(500 CSS px here), so a 390-wide request laid out at 500 and the image came back 1170 px wide - an
effective scale of 2.34, not 3. Every box in covmask.BOX is a coordinate in a frame whose scale was never
verified.

    python3 tests/viewport.py <width> <height> <dpr>

Prints the measured innerWidth / innerHeight / devicePixelRatio and the image size, and exits 1 when the
viewport is not the one requested.
"""
import sys, os, subprocess, re

PROBE = """<!doctype html><html><head><meta charset="utf-8"></head><body>
<script>
window.addEventListener('load', function(){ setTimeout(function(){
  var d = document.createElement('div'); d.id = 'vp';
  d.textContent = 'iw=' + innerWidth + ' ih=' + innerHeight + ' dpr=' + devicePixelRatio;
  document.body.appendChild(d);
}, 800); });
</script></body></html>"""


def probe(width, height, dpr, url=None):
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, '_viewport_probe.html')
    open(path, 'w').write(PROBE)
    target = url or 'file://' + path
    out = subprocess.run(
        ['google-chrome', '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
         '--user-data-dir=/tmp/vp%d' % os.getpid(), '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars',
         '--force-device-scale-factor=%d' % dpr, '--window-size=%d,%d' % (width, height),
         '--virtual-time-budget=3000', '--dump-dom', target],
        capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<div id="vp">([^<]*)</div>', out)
    if not m:
        raise SystemExit('viewport probe did not report - refusing to measure')
    vals = dict(kv.split('=') for kv in m.group(1).split())
    return int(vals['iw']), int(vals['ih']), float(vals['dpr'])


def main():
    width, height, dpr = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    iw, ih, got = probe(width, height, dpr)
    print('asked %dx%d dpr %d -> innerWidth %d innerHeight %d devicePixelRatio %.2f'
          % (width, height, dpr, iw, ih, got))
    bad = []
    if iw != width:
        bad.append('innerWidth %d != %d' % (iw, width))
    if abs(got - dpr) > 0.01:
        bad.append('devicePixelRatio %.2f != %d' % (got, dpr))
    if bad:
        print('VIEWPORT ASSERT FAILED: ' + '; '.join(bad))
        return 1
    print('viewport assert passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
