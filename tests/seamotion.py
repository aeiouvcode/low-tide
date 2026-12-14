"""seamotion: the water's MOTION, which is what "reads as a shader plane" is a judgement about.

WHY THIS REPLACES THE STILL-FRAME STATISTICS. Every spatial statistic this lane built returned a plausible
number from the wrong thing, and three horizon detectors in a row landed in the sky. A still of water is
easy to get right; a shader plane gives itself away in how it MOVES - a pattern that cross-fades instead of
translating, glitter that pops at the shader's own noise rate instead of shimmering, anything that repeats
with the frame period. None of that is visible in one frame.

THE THREE THINGS THIS MEASURES, each a property real water has:

  1. COHERENCE   between consecutive frames the pattern should translate with ONE velocity field, so the
                 displacement measured in the near, middle and far water should agree. A cross-fade reads
                 as a small displacement everywhere with no dominant peak; a texture that scrolls at a
                 fixed screen rate reads as the SAME displacement in every band regardless of distance,
                 which no perspective projection can produce.
  2. GLITTER     the sparkle's texture should change on the timescale set by how fast the surface moves
                 through it, not on the renderer's noise clock. Measured as the temporal decorrelation of
                 the glitter band against its spatial correlation length and the measured velocity.
  3. NO LOOP     no pair of frames a fixed distance apart should match much better than its neighbours,
                 which is what a repeating animation looks like.

HOW THE FRAMES ARE MADE. One session, one page, the clock pinned by a property getter to t0 + k*dt for each
capture, so every frame is exactly the state at that time and not whenever the screenshot landed. Inputs
are the repo's own page and the repo's own cdp.py.

WHERE THE WATER STARTS is settled by the sun's glitter path, which only exists on water: the topmost row
where bright pixels also carry high-frequency sparkle. A statistical threshold on row variance is what put
three earlier detectors in the sky; this is a physical marker instead.

    python3 tests/seamotion.py [--scene N] [--frames 12] [--dt 0.05]
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TEXT_RECTS = """
(function(){
  var out = [], els = document.querySelectorAll('body *');
  for (var i = 0; i < els.length; i++) {
    var el = els[i];
    if (el.childElementCount !== 0) continue;
    var txt = (el.textContent || '').trim();
    if (!txt) continue;
    var r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    out.push([Math.floor(r.left), Math.floor(r.top), Math.ceil(r.right), Math.ceil(r.bottom)]);
  }
  return JSON.stringify(out);
})()
"""

PIN_AT = """(function(){
  Object.defineProperty(window,'__t',{configurable:true,get:function(){
    return %(T)f - 10. - ((window.__probe && window.__probe.elapsed) || 0); }});
  window.__scene = %(SCENE)d; return 'pinned'; })()"""


def lum(png):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def glitter_top(L):
    """The topmost row carrying the sun's sparkle: water, not sky.

    A row is water when its high-frequency energy is more than three times the sky's median and stays
    there for ten rows. Brightness alone is useless here - the sun disc and the white headline are the
    brightest things in the frame and neither is water - so the marker is sparkle, which only a rough
    surface produces. The bands are then cut well below the detected row, so a few rows of error cannot
    put a band in the sky.
    """
    import numpy as np
    h, w = L.shape
    hp = np.abs(L - np.roll(L, 1, axis=1)).mean(axis=1)
    sky = float(np.median(hp[: int(0.15 * h)]))
    thresh = 3.0 * sky
    run = 0
    for y in range(int(0.15 * h), h):
        run = run + 1 if hp[y] > thresh else 0
        if run >= 10:
            return y - 9
    return None


def shift(a, b, y0, y1):
    """Vertical and horizontal displacement from a to b by phase correlation on one band."""
    import numpy as np
    A = a[y0:y1]
    B = b[y0:y1]
    A = A - A.mean()
    B = B - B.mean()
    win = np.outer(np.hanning(A.shape[0]), np.hanning(A.shape[1]))
    FA = np.fft.rfft2(A * win)
    FB = np.fft.rfft2(B * win)
    R = FB * np.conj(FA)
    R = R / (np.abs(R) + 1e-12)
    c = np.fft.irfft2(R, s=A.shape)
    iy, ix = np.unravel_index(np.argmax(c), c.shape)
    if iy > A.shape[0] // 2:
        iy -= A.shape[0]
    if ix > A.shape[1] // 2:
        ix -= A.shape[1]
    return iy, ix, float(c.max())


def main():
    argv = sys.argv[1:]
    scene = int(argv[argv.index('--scene') + 1]) if '--scene' in argv else 0
    n = int(argv[argv.index('--frames') + 1]) if '--frames' in argv else 12
    dt = float(argv[argv.index('--dt') + 1]) if '--dt' in argv else 0.05
    t0 = 12.0

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        outs = []
        for k in range(n):
            s.evaluate(PIN_AT % {'T': t0 + k * dt, 'SCENE': scene})
            time.sleep(0.10)
            p = '/tmp/motion-%02d.png' % k
            s.screenshot(p)
            outs.append(p)
        return outs, json.loads(s.evaluate(TEXT_RECTS))

    paths, rects = cdp.with_session(412, 915, 3, go)
    import numpy as np

    frames = [lum(p) for p in paths]
    h, w = frames[0].shape
    # mask the type: a band containing "LOW TIDE." at 6.8svh measures typography, and masked pixels are
    # replaced by their row mean so they contribute no structure to a displacement estimate
    mask = np.zeros((h, w), dtype=bool)
    for x0, y0, x1, y1 in rects:
        mask[max(0, y0 * 3 - 6):min(h, y1 * 3 + 6), max(0, x0 * 3 - 6):min(w, x1 * 3 + 6)] = True
    for f in frames:
        for r in range(h):
            if mask[r].any():
                keep = ~mask[r]
                if keep.any():
                    f[r][mask[r]] = f[r][keep].mean()
    print('masked %d text rects, %.1f per cent of the frame' % (len(rects), 100.0 * mask.mean()))
    gt = glitter_top(frames[0])
    if gt is None:
        print('REFUSED: no glitter path found, so there is no physical marker for where the water starts')
        return 4
    print('frames: %d at dt %.3f s, %dx%d' % (n, dt, w, h))
    print('water starts at row %d (%.1f per cent down), from the top of the sun glitter path'
          % (gt, 100.0 * gt / h))

    water = h - gt
    # the bands start well below the detected line and stop above the bottom fade; a band containing
    # "LOW TIDE." at 6.8svh would be measuring typography
    bands = {
        'far  rows %d-%d' % (gt + 600, gt + 800): (gt + 600, gt + 800),
        'mid  rows %d-%d' % (gt + 1100, gt + 1300): (gt + 1100, gt + 1300),
        'near rows %d-%d' % (gt + 1500, gt + 1700): (gt + 1500, gt + 1700),
    }

    print()
    print('1. COHERENCE - displacement between consecutive frames, per band (px, peak of phase corr)')
    per_band = {}
    for name, (y0, y1) in bands.items():
        ds = [shift(frames[k], frames[k + 1], y0, y1) for k in range(n - 1)]
        dys = [d[0] for d in ds]
        dxs = [d[1] for d in ds]
        pk = [d[2] for d in ds]
        per_band[name] = (dys, dxs, pk)
        print('  %-42s dy %6.2f +- %5.2f   dx %6.2f +- %5.2f   peak %.3f'
              % (name, float(np.mean(dys)), float(np.std(dys)),
                 float(np.mean(dxs)), float(np.std(dxs)), float(np.mean(pk))))

    print()
    print('2. GLITTER - temporal decorrelation inside the glitter band against its spatial scale')
    g0, g1 = gt + int(water * 0.05), gt + int(water * 0.25)
    band = [f[g0:g1] for f in frames]
    def corr(a, b):
        a = a - a.mean(); b = b - b.mean()
        return float((a * b).mean() / (a.std() * b.std() + 1e-12))
    tc = [corr(band[k], band[k + 1]) for k in range(n - 1)]
    print('  consecutive-frame correlation in the glitter band: ' +
          ' '.join('%.2f' % v for v in tc))
    # how far apart in time until the glitter texture is uncorrelated
    half = None
    for k in range(n):
        if corr(band[0], band[k]) < 0.5:
            half = k * dt
            break
    print('  decorrelates to 0.5 after %s s' % ('%.2f' % half if half is not None else 'more than the sequence'))

    print()
    print('3. NO LOOP - frame 0 against every later frame (mean absolute luminance difference)')
    diffs = [float(np.abs(frames[k] - frames[0]).mean()) for k in range(n)]
    print('  ' + ' '.join('%.5f' % d for d in diffs))
    if n > 4:
        best = int(np.argmin(diffs[2:])) + 2
        print('  closest later frame is %d at %.5f; a loop would show a clear dip there' % (best, diffs[best]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
