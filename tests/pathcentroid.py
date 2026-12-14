"""pathcentroid: how far the sun's path actually moves per degree of effective elevation.

WHY. The path-motion arm raised the effective elevation by 1.6 degrees peak to peak and the plateau did not
budge. The reading was that a band which shifts by less than its own width stays correlated with itself - but
that is a reading, and the number it needs is px per degree. This measures it directly, and it also measures
the band's own width, which is the distance the path has to travel before it stops correlating with where it
was.

HOW. The elevation in `Lr` is a stand-in for the MEAN SURFACE SLOPE at which the specular condition is met,
not for the sun's height, so animating it is the physically correct lever and its amplitude is limited by
plausible swell slope rather than by how far the sun could move. Variants are built from shader.js with a
constant offset on that elevation, and each is captured at the same pinned clock, so any difference in the
centroid is the offset and nothing else. The strip from capture.py proves each frame is the frame asked for.

    python3 tests/pathcentroid.py
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

ELEV = 'vec3 Lr=normalize(vec3(sunDir.x,.17,sunDir.z));'
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>P</title>
<link rel="stylesheet" href="../style.css"></head>
<body><canvas id="sea" aria-label="sea"></canvas><div class="film" aria-hidden="true"></div>
<script src="%(shader)s" defer></script></body></html>
"""
OFFSETS_DEG = [0.0, 2.0, 4.0, 6.0]


def build(deg):
    src = open(os.path.join(ROOT, 'shader.js')).read()
    assert src.count(ELEV) == 1, 'the elevation term moved; this instrument needs updating'
    rad = 0.0174532925 * deg
    js = 'shader-path-%d.js' % int(deg * 10)
    html = 'path-%d.html' % int(deg * 10)
    open(os.path.join(HERE, js), 'w').write(
        src.replace(ELEV, 'vec3 Lr=normalize(vec3(sunDir.x,.17+%.6f,sunDir.z));' % rad))
    open(os.path.join(HERE, html), 'w').write(PAGE % {'shader': js})
    return js, html


def drop(js, html):
    for p in (os.path.join(HERE, js), os.path.join(HERE, html)):
        if os.path.exists(p):
            os.unlink(p)


def centroid(L, rows):
    """Horizontal centroid and width of the bright path, from the column profile above the row median."""
    import numpy as np
    band = L[rows, :]
    prof = band.mean(axis=0)
    w = prof - np.median(prof)
    w = np.clip(w, 0, None)
    if w.sum() <= 0:
        return None, None
    x = np.arange(len(w), dtype=np.float64)
    c = float((x * w).sum() / w.sum())
    var = float(((x - c) ** 2 * w).sum() / w.sum())
    return c, 2.0 * var ** 0.5


def main():
    made, rows = [], []
    shots = {}
    try:
        def go(s):
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
            s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                           'BITS': json.dumps([0] * capture.NCELL)})
            out = {}
            for deg in OFFSETS_DEG:
                js, html = build(deg)
                made.append((js, html))
                s.goto('file://' + os.path.join(HERE, html), 2.4)
                p = '/tmp/path-%d.png' % int(deg * 10)
                capture.grab(s, 12.0, 0, p)
                out[deg] = p
            return out
        shots = cdp.with_session(412, 915, 3, go)
    finally:
        for js, html in made:
            drop(js, html)

    print('  offset    centroid x (px)   width (px)')
    res = []
    for deg in OFFSETS_DEG:
        L = capture.lum(shots[deg])
        c, wd = centroid(L, slice(1100, 1400))
        res.append((deg, c, wd))
        print('  %5.1f deg  %12s   %8s' % (deg,
                                           ('%.1f' % c) if c is not None else 'none',
                                           ('%.1f' % wd) if wd is not None else 'none'))

    base = res[0]
    if base[1] is None:
        print('REFUSED: no path found at zero offset, so nothing here is calibrated')
        return 4
    per_deg = (res[-1][1] - base[1]) / (res[-1][0] - base[0])
    print()
    print('  %.2f px per degree of effective elevation, over %.0f degrees' % (per_deg, res[-1][0]))
    print('  the path is %.0f px wide, so it must travel that far to stop correlating with where it was'
          % base[2])
    print('  elevation amplitude needed: %.1f degrees peak to peak'
          % (2.0 * base[2] / abs(per_deg) if per_deg else float('nan')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
