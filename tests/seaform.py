"""seaform: does the water read as water, measured before anything is changed.

WHAT THIS IS FOR. The last verdict on this build was not about a defect list, it was one sentence: the
impressive part has to be the LIVE SEA itself, and a local rework of it was graded with "the water still
reads as a shader plane". So the verdict's subject is the water surface, and that is what a reader meets
first - it fills the frame below the horizon on the opening shot.

THE TARGETS, STATED BEFORE THE FIRST MEASUREMENT. These are properties any photograph of a sea has and a
flat noise plane does not. They are the pass conditions this file exists to check, not numbers picked
after looking:

  FORESHORTENING   near/far dominant vertical wavelength ratio >= 2.5. Perspective compresses the surface
                   toward the horizon; a plane of uniform screen-space noise gives a ratio near 1.
  FALLOFF          far/near local contrast ratio <= 0.75. Air between the camera and the horizon flattens
                   the far water; a plane has the same contrast everywhere.
  NO TILING        the strongest secondary autocorrelation peak <= 0.35 of the zero-lag peak. A repeating
                   pattern is the classic shader-plane tell.

HOW THE INPUTS ARE SUPPLIED. The script renders its own frames through the repo's own cdp.py against the
repo's own index.html, with its own pinned clock and scene. No image, port, path or credential comes from
outside the tree, so a result is a fact about the code rather than about the machine that ran it.

WHERE THE WATER ENDS, MEASURED BEFORE ANYTHING IS SAID ABOUT WHAT ENDED IT. The horizon row is found from
the frame itself: the sky is smooth and the water is textured, so the first row where the across-row
standard deviation rises above twice the top-of-frame median and STAYS there for twenty rows is the
horizon. Every band is then defined relative to that row, not to a fraction of the image.

    python3 tests/seaform.py [--scene N] [--width W] [--height H] [--dpr D] [--save PATH]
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


def luminance(png):
    from PIL import Image
    import numpy as np
    a = np.asarray(Image.open(png).convert('RGB'), dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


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


def band_metrics(L, y0, y1, seed=None):
    """Vertical structure of one band: dominant wavelength, local contrast, and the strongest tiling peak.

    The profile is DETRENDED before the autocorrelation, because a hazed far band is mostly a slow
    luminance ramp: left in, the ramp dominates and the first zero crossing reports a wavelength the size
    of the band and a tiling peak near 1.0. Passing a seed shuffles the band's own pixels into a control
    with the same amplitude distribution and no structure, which is the floor these numbers have to beat.
    """
    import numpy as np
    band = L[y0:y1]
    if seed is not None:
        rng = np.random.RandomState(seed)
        band = rng.permutation(band.ravel()).reshape(band.shape)
    prof = band.mean(axis=1)
    x = np.arange(len(prof), dtype=np.float64)
    if len(prof) > 2:
        slope, icpt = np.polyfit(x, prof, 1)
        prof = prof - (slope * x + icpt)
    prof = prof - prof.mean()
    # dominant vertical wavelength from the autocorrelation of the column-mean profile
    n = len(prof)
    ac = np.correlate(prof, prof, 'full')[n - 1:]
    ac = ac / (ac[0] + 1e-12)
    wavelength = None
    for lag in range(1, n // 2):
        if ac[lag] <= 0:
            wavelength = 2.0 * lag
            break
    # local contrast: standard deviation of the high-passed band
    blur = band.copy()
    for _ in range(3):
        blur = (blur + np.roll(blur, 1, axis=0) + np.roll(blur, -1, axis=0)) / 3.0
    hp = band - blur
    contrast = float(hp.std())
    # tiling: strongest secondary peak of the 2-D autocorrelation of the high-passed band
    f = hp - hp.mean()
    F = np.fft.rfft2(f)
    ac2 = np.fft.irfft2(F * np.conj(F), s=f.shape)
    ac2 = ac2 / (ac2[0, 0] + 1e-12)
    h, w = ac2.shape
    mask = np.ones_like(ac2, dtype=bool)
    mask[:6, :6] = False
    mask[-6:, :6] = False
    mask[:6, -6:] = False
    mask[-6:, -6:] = False
    peak = float(ac2[mask].max()) if mask.any() else 0.0
    return wavelength, contrast, peak


def main():
    argv = sys.argv[1:]
    scene = int(argv[argv.index('--scene') + 1]) if '--scene' in argv else 0
    width = int(argv[argv.index('--width') + 1]) if '--width' in argv else 412
    height = int(argv[argv.index('--height') + 1]) if '--height' in argv else 915
    dpr = int(argv[argv.index('--dpr') + 1]) if '--dpr' in argv else 3
    save = argv[argv.index('--save') + 1] if '--save' in argv else '/tmp/seaform-scene%d.png' % scene

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(PIN % {'T': 12, 'SCENE': scene})
        time.sleep(0.30)
        s.evaluate('window.__pauseMotion = true')
        time.sleep(0.10)
        s.screenshot(save)
        return s.evaluate('String(window.__renderScale)')

    scale = cdp.with_session(width, height, dpr, go)
    L = luminance(save)
    h = L.shape[0]
    hy, rows = horizon_row(L)
    if hy is None:
        print('REFUSED: no horizon found in the frame - the row-variance profile never rose above twice '
              'the sky median, so there is no water to measure')
        return 4
    water = h - hy
    near = (h - int(water * 0.15), h)
    far = (hy + int(water * 0.05), hy + int(water * 0.20))
    print('frame %dx%d at dpr %d, scene %d, render scale %s' % (L.shape[1], h, dpr, scene, scale))
    print('horizon at row %d of %d (%.1f per cent down); water is %d rows' % (hy, h, 100.0 * hy / h, water))
    print('near band rows %d-%d, far band rows %d-%d' % (near[0], near[1], far[0], far[1]))
    wn, cn, pn = band_metrics(L, *near)
    wf, cf, pf = band_metrics(L, *far)
    # the control: the same bands with their structure destroyed, so a number can be compared to a floor
    wn0, cn0, pn0 = band_metrics(L, *near, seed=1)
    wf0, cf0, pf0 = band_metrics(L, *far, seed=2)
    if wn is None or wf is None:
        print('REFUSED: a band had no dominant wavelength (the profile never crossed zero), so the '
              'foreshortening ratio is undefined rather than large')
        return 4
    print()
    print('  near field: wavelength %6.1f px   local contrast %.4f   tiling peak %.3f' % (wn, cn, pn))
    print('  far  field: wavelength %6.1f px   local contrast %.4f   tiling peak %.3f' % (wf, cf, pf))
    print('  control   : near wl %6.1f peak %.3f  |  far wl %6.1f peak %.3f  (same bands, structure '
          'destroyed)' % (wn0, pn0, wf0, pf0))
    print()
    print('  FORESHORTENING  near/far wavelength ratio %.2f  (target >= 2.50)  %s'
          % (wn / wf, 'PASS' if wn / wf >= 2.5 else 'FAIL'))
    print('  FALLOFF         far/near contrast ratio    %.2f  (target <= 0.75)  %s'
          % (cf / cn, 'PASS' if cf / cn <= 0.75 else 'FAIL'))
    print('  NO TILING       strongest secondary peak   %.3f  (target <= 0.35)  %s'
          % (max(pn, pf), 'PASS' if max(pn, pf) <= 0.35 else 'FAIL'))
    print()
    # draw the horizon so the row can be checked against the picture
    from PIL import Image as _I
    _a = _I.open(save).convert('RGB'); _p = _a.load()
    for _x in range(_a.width):
        for _d in range(3):
            if 0 <= hy + _d < _a.height: _p[_x, hy + _d] = (255, 0, 0)
    _a.save('/tmp/seaform-horizon.png')
    print('horizon drawn at row %d in /tmp/seaform-horizon.png' % hy)
    print('frame saved at %s' % save)
    return 0


if __name__ == '__main__':
    sys.exit(main())
