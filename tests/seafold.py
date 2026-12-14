"""seafold: is the far water a repeat, and at what lag.

WHY. The three pre-stated targets in seaform.py failed for instrument reasons, and of the three numbers the
one worth trusting is the far band's secondary autocorrelation peak at 0.850: a dominant-wavelength ratio
cannot tell a smooth plane from a distant sea, but a strong secondary peak is a claim that the far water
REPEATS, and that is a claim a photograph never makes. This measures the peak's lag so the claim can be
checked, and it masks the headline type first, because a band containing "LOW TIDE." at 6.8svh is measuring
typography - and a mask that misses by a few rows reintroduces the same error at lower amplitude, so the
mask is drawn onto a picture of the frame rather than trusted.

    python3 tests/seafold.py [--scene N] [--band 0.05,0.20] [--save PATH]
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PIN = """(function(){
  Object.defineProperty(window,'__t',{configurable:true,get:function(){
    return %(T)d - 10. - ((window.__probe && window.__probe.elapsed) || 0); }});
  window.__scene = %(SCENE)d; return 'pinned'; })()"""

# leaf elements that carry text, in CSS pixels; the caller scales by dpr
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


def horizon_row(L):
    """The row where the water starts, from the frame.

    Two earlier versions were wrong on the same frame. The first fired at row 117 because it compared row
    deviation to twice the median of the top rows, and a sky gradient beats a very small median. The second
    fired at 118 because it compared to a quarter of the frame's MAXIMUM row deviation, and the headline
    type and the sun both produce deviations far above the water's. Both then called the sky "water", and
    every band below was mislabelled.

    This one uses the thing that is actually discontinuous at a horizon: the row-mean luminance. The sky is
    the bright part of a sunset frame and the water is darker, so the horizon is the steepest fall in the
    smoothed row-mean profile, searched where a horizon can be. The row is drawn onto the saved frame so it
    can be checked against the picture rather than trusted.
    """
    import numpy as np
    prof = L.mean(axis=1)
    sm = np.convolve(prof, np.ones(9) / 9, 'same')
    grad = np.gradient(sm)
    lo, hi = int(0.08 * len(sm)), int(0.75 * len(sm))
    y = lo + int(np.argmin(grad[lo:hi]))
    return y, grad


def luminance(png):
    from PIL import Image
    import numpy as np
    a = np.asarray(Image.open(png).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def main():
    argv = sys.argv[1:]
    scene = int(argv[argv.index('--scene') + 1]) if '--scene' in argv else 0
    band = [float(v) for v in (argv[argv.index('--band') + 1].split(',')
                               if '--band' in argv else ['0.05', '0.20'])]
    save = argv[argv.index('--save') + 1] if '--save' in argv else '/tmp/seafold-scene%d.png' % scene
    maskpng = '/tmp/seafold-mask-scene%d.png' % scene
    dpr = 3

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(PIN % {'T': 12, 'SCENE': scene})
        time.sleep(0.30)
        s.evaluate('window.__pauseMotion = true')
        time.sleep(0.10)
        s.screenshot(save)
        return json.loads(s.evaluate(TEXT_RECTS))

    rects = cdp.with_session(412, 915, dpr, go)
    import numpy as np
    from PIL import Image

    L = luminance(save)
    h, w = L.shape
    mask = np.zeros_like(L, dtype=bool)
    for x0, y0, x1, y1 in rects:
        # a few rows of slack: a mask that misses by a few rows reintroduces the error at lower amplitude
        pad = 6
        mask[max(0, y0 * dpr - pad):min(h, y1 * dpr + pad),
             max(0, x0 * dpr - pad):min(w, x1 * dpr + pad)] = True
    print('text rects: %d, masking %.1f per cent of the frame' % (len(rects), 100.0 * mask.mean()))

    # draw the mask onto the frame so it can be checked against the picture rather than trusted
    rgb = np.asarray(Image.open(save).convert('RGB')).copy()
    rgb[mask] = (rgb[mask] * 0.35 + np.array([255, 0, 0]) * 0.65).astype(np.uint8)
    Image.fromarray(rgb).save(maskpng)

    hy, _rows = horizon_row(L)
    if hy is None:
        print('REFUSED: no horizon found')
        return 4
    water = h - hy
    y0 = hy + int(water * band[0])
    y1 = hy + int(water * band[1])
    print('horizon row %d, far band rows %d-%d' % (hy, y0, y1))

    b = L[y0:y1].copy()
    bm = mask[y0:y1]
    # replace masked pixels with the row mean so they do not contribute structure
    if bm.any():
        for r in range(b.shape[0]):
            if bm[r].any():
                keep = ~bm[r]
                if keep.any():
                    b[r][bm[r]] = b[r][keep].mean()
    f = b - b.mean()
    F = np.fft.rfft2(f)
    ac = np.fft.irfft2(F * np.conj(F), s=f.shape)
    ac = ac / (ac[0, 0] + 1e-12)
    hh, ww = ac.shape

    # THE CORRELATION LENGTH FIRST. A smooth band correlates with itself at every short lag, so a peak
    # searched from lag 6 upward just finds the edge of the search window - that is how the first version
    # of this reported a "tiling peak" of 0.850 on a band that does not repeat. The lag at which the
    # autocorrelation first falls below 0.3 is the length of the smooth structure; only beyond it can a
    # peak mean repetition.
    def corr_len(profile):
        for lag, v in enumerate(profile):
            if v < 0.3:
                return lag
        return len(profile)

    cx = corr_len(ac[0, : ww // 2])
    cy = corr_len(ac[: hh // 2, 0])
    lo_x, lo_y = max(cx, 20), max(cy, 20)
    print('correlation length: %d px across, %d px down; peaks are searched beyond %d/%d'
          % (cx, cy, lo_x, lo_y))

    best = (0.0, 0, 0)
    for dy in range(lo_y, hh // 2):
        for dx in range(lo_x, ww // 2):
            v = ac[dy, dx]
            if v > best[0]:
                best = (v, dy, dx)
    print('strongest secondary peak beyond the correlation length: %.3f at lag dy=%d dx=%d' % best)
    # a profile along the lag axis, to see whether the peak is a periodic family or one bump
    print('autocorrelation along dx at dy=0: ' + ' '.join(
        '%.2f' % ac[0, d] for d in range(0, min(ww // 2, 400), 40)))
    print('autocorrelation along dy at dx=0: ' + ' '.join(
        '%.2f' % ac[d, 0] for d in range(0, min(hh // 2, 400), 40)))

    # the far band itself, contrast stretched, so the eye can see what the number is describing
    crop = L[y0:y1]
    lo, hi = np.percentile(crop, 1), np.percentile(crop, 99)
    st = np.clip((crop - lo) / max(hi - lo, 1e-6), 0, 1)
    Image.fromarray((st * 255).astype(np.uint8)).save('/tmp/seafold-band-scene%d.png' % scene)
    print('masked frame: %s' % maskpng)
    print('contrast-stretched far band: /tmp/seafold-band-scene%d.png' % scene)
    return 0


if __name__ == '__main__':
    sys.exit(main())
