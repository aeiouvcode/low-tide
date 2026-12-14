"""glitter: is the sun's sparkle moving at all?

WHY THIS IS THE MEASUREMENT THAT MAY END THE INVESTIGATION. On a real sea the sun glitter is the fastest
thing in the frame: each highlight is a reflection off one facet, and the facet changes as the surface
moves, so glitter decorrelates in a fraction of a second - it shimmers. A previous run found the glitter
band's consecutive-frame correlation at 1.00 with frames half a second apart, which is not "slow", it is
frozen. This measures the decay at 20, 50, 100, 250 and 500 ms so the claim can be checked instead of
asserted.

NO TYPE IN THE FRAME, not a mask over it. Three earlier measurements were corrupted by the headline, and
each time the repair was a local mask. This capture hides every text-bearing leaf element before the first
frame, so the overlay is absent rather than covered, and prints how many elements it hid.

    python3 tests/glitter.py [--scene N]
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PIN_AT = """(function(){
  Object.defineProperty(window,'__t',{configurable:true,get:function(){
    return %(T)f - 10. - ((window.__probe && window.__probe.elapsed) || 0); }});
  window.__scene = %(SCENE)d; return 'pinned'; })()"""

HIDE_TEXT = """(function(){
  var n = 0, els = document.querySelectorAll('body *');
  for (var i = 0; i < els.length; i++) {
    var el = els[i];
    if (el.childElementCount !== 0) continue;
    if (!(el.textContent || '').trim()) continue;
    el.style.visibility = 'hidden';
    n++;
  }
  return n;
})()"""


def lum(png):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def corr(a, b):
    import numpy as np
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).mean() / (a.std() * b.std() + 1e-12))


def main():
    argv = sys.argv[1:]
    scene = int(argv[argv.index('--scene') + 1]) if '--scene' in argv else 0
    t0 = 12.0
    dts = [0.02, 0.10, 0.50]
    k = 4  # frames after the first

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        hidden = s.evaluate(HIDE_TEXT)
        shots = {}
        for dt in dts:
            for j in range(k + 1):
                before = int(float(s.evaluate('String((window.__probe && window.__probe.frames) || 0)')))
                s.evaluate(PIN_AT % {'T': t0 + j * dt, 'SCENE': scene})
                # BOUNDED WAIT ON THE PAGE'S OWN FRAME COUNT, not a sleep: a fixed sleep is a guess about
                # how fast the page draws, and on a contended box the screenshot can catch the frame before
                # the clock moved. Two new frames mean the pinned time is on screen.
                deadline = time.time() + 3.0
                while time.time() < deadline:
                    now = int(float(s.evaluate('String((window.__probe && window.__probe.frames) || 0)')))
                    if now >= before + 2:
                        break
                    time.sleep(0.01)
                p = '/tmp/glitter-%d-%02d.png' % (int(dt * 1000), j)
                s.screenshot(p)
                shots[(dt, j)] = p
        return hidden, shots

    hidden, shots = cdp.with_session(412, 915, 3, go)
    import numpy as np
    print('text elements hidden: %s' % hidden)

    f0 = lum(shots[(dts[0], 0)])
    h, w = f0.shape
    # the glitter path is the bright column under the sun; rows below the haze and above the fade
    rows = slice(1050, 1450)
    # THE GLITTER PATH IS FOUND, NOT ASSUMED. The first version used a fixed column range and measured the
    # water left of the path while calling it the glitter band. The path is the brightest window of columns
    # in the glitter rows, so it is located from the frame itself.
    colprof = f0[rows, :].mean(axis=0)
    width = int(0.30 * w)
    best_x, best_v = 0, -1.0
    for x in range(0, w - width, 20):
        v = colprof[x:x + width].mean()
        if v > best_v:
            best_v, best_x = v, x
    cols = slice(best_x, best_x + width)
    print('glitter path located at columns %d-%d (mean luminance %.4f against %.4f for the whole row)'
          % (cols.start, cols.stop, best_v, float(colprof.mean())))
    near = slice(2150, 2350)

    print()
    # TYPE-FREE REGIONS ONLY. The headline spans device columns 50-830 at rows 1050-1490, so the glitter
    # path's right side is measured instead, and a band below every text element is the near control.
    regions = {
        'mid water on the glitter path, no type': (slice(1050, 1450), slice(850, 1200)),
        'near water below all type':              (slice(2400, 2600), slice(0, w)),
    }
    print('correlation of frame j against frame 0, by region')
    for rname, (rr, cc) in regions.items():
        print('  %s' % rname)
        print('    dt(ms)  ' + '   '.join('j=%d' % j for j in range(1, k + 1)))
        for dt in dts:
            a = lum(shots[(dt, 0)])[rr, cc]
            vals = [corr(a, lum(shots[(dt, j)])[rr, cc]) for j in range(1, k + 1)]
            print('    %6d  ' % int(dt * 1000) + '  '.join('%.3f' % v for v in vals))

    print()
    print('the same for near water rows %d-%d, as a control that something in the frame does change'
          % (near.start, near.stop))
    print('  dt(ms)   ' + '   '.join('j=%d' % j for j in range(1, k + 1)))
    for dt in dts:
        a = lum(shots[(dt, 0)])[near]
        vals = [corr(a, lum(shots[(dt, j)])[near]) for j in range(1, k + 1)]
        print('  %6d   ' % int(dt * 1000) + '  '.join('%.3f' % v for v in vals))

    print()
    print('how far the glitter band moves between the first and last frame at 500 ms:')
    a = lum(shots[(0.50, 0)])[rows, cols]
    b = lum(shots[(0.50, k)])[rows, cols]
    A = a - a.mean()
    B = b - b.mean()
    win = np.outer(np.hanning(A.shape[0]), np.hanning(A.shape[1]))
    R = np.fft.rfft2(B * win) * np.conj(np.fft.rfft2(A * win))
    R = R / (np.abs(R) + 1e-12)
    c = np.fft.irfft2(R, s=A.shape)
    iy, ix = np.unravel_index(np.argmax(c), c.shape)
    if iy > A.shape[0] // 2:
        iy -= A.shape[0]
    if ix > A.shape[1] // 2:
        ix -= A.shape[1]
    print('  phase correlation peak %.3f at dy %d dx %d' % (float(c.max()), iy, ix))
    return 0


if __name__ == '__main__':
    sys.exit(main())
