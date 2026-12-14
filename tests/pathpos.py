"""pathpos: a position metric for the sun's path that has been shown to recover a known displacement.

WHY THIS FILE EXISTS RATHER THAN ANOTHER ARM. The centroid moved 0.6 px between two frames whose azimuth
differed by an amount that should be about 90 px at this frame's scale, and the measured width doubled to
395 px against the shipped build's 182. A metric that reports a tenth of a known displacement, and whose
feature width changes between the frames it compares, is measuring the profile rather than the position.

TWO CANDIDATES, both tested against a KNOWN displacement before either is trusted:

  peak    the brightest point of the band, refined by a parabola in each axis. The rake term is a smooth
          single-humped profile, so a peak is well defined on it.
  xcorr   the lag of the peak of the two-dimensional cross-correlation between two bands. More robust to a
          change of shape, but only meaningful if the support is stable.

THE POSITIVE CONTROL, which is the whole point: take one captured band, shift it by a known amount in both
axes at two magnitudes, and require the estimator to return that amount. A broken estimator and a still sea
look identical, and only this separates them.

THE WIDTH IS REPORTED BESIDE EVERY DISPLACEMENT, because a metric whose feature width changes between frames
is comparing two different objects.

    python3 tests/pathpos.py [--band 1100,1400]
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def band_of(L, rows):
    b = L[rows, :].copy()
    return b - b.min()


def est_peak(b):
    """Brightest point, refined by a parabola in each axis. Returns (x, y)."""
    import numpy as np
    y, x = np.unravel_index(np.argmax(b), b.shape)

    def refine(i, line):
        if 0 < i < len(line) - 1:
            a, c, d = line[i - 1], line[i], line[i + 1]
            den = (a - 2 * c + d)
            if abs(den) > 1e-12:
                return i + 0.5 * (a - d) / den
        return float(i)

    return refine(x, b[y, :]), refine(y, b[:, x])


def est_xcorr(a, b):
    """Lag of the peak cross-correlation of b against a, plus the peak height."""
    import numpy as np
    A = a - a.mean()
    B = b - b.mean()
    F = np.fft.rfft2(B) * np.conj(np.fft.rfft2(A))
    R = F / (np.abs(F) + 1e-12)
    c = np.fft.irfft2(R, s=A.shape)
    iy, ix = np.unravel_index(np.argmax(c), c.shape)
    if iy > A.shape[0] // 2:
        iy -= A.shape[0]
    if ix > A.shape[1] // 2:
        ix -= A.shape[1]
    return ix, iy, float(c.max())


def width(b):
    """Width of the bright feature across the band, in pixels, from its own column profile."""
    import numpy as np
    prof = b.mean(axis=0)
    w = np.clip(prof - np.median(prof), 0, None)
    if w.sum() <= 0:
        return None
    x = np.arange(len(w), dtype=np.float64)
    c = (x * w).sum() / w.sum()
    return 2.0 * float(((x - c) ** 2 * w).sum() / w.sum()) ** 0.5


def shift(b, dx, dy):
    """Shift a band by a known amount, cropping rather than wrapping so no edge content is invented."""
    import numpy as np
    h, w = b.shape
    out = np.zeros_like(b)
    ys_src = slice(max(0, -dy), min(h, h - dy))
    ys_dst = slice(max(0, dy), min(h, h + dy))
    xs_src = slice(max(0, -dx), min(w, w - dx))
    xs_dst = slice(max(0, dx), min(w, w + dx))
    out[ys_dst, xs_dst] = b[ys_src, xs_src]
    return out


def main():
    argv = sys.argv[1:]
    rows = slice(*[int(v) for v in (argv[argv.index('--band') + 1].split(',')
                                    if '--band' in argv else ['1100', '1400'])])

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        capture.grab(s, 12.0, 0, '/tmp/pathpos-a.png')
        return True

    travel = '--travel' in argv
    gap = float(argv[argv.index('--gap') + 1]) if '--gap' in argv else 2.0

    def go2(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        capture.grab(s, 12.0, 0, '/tmp/pathpos-a.png')
        if travel:
            capture.grab(s, 12.0 + gap, 0, '/tmp/pathpos-b.png')
        return True

    cdp.with_session(412, 915, 3, go2)
    b = band_of(capture.lum('/tmp/pathpos-a.png'), rows)
    print('band rows %d-%d, width %.1f px' % (rows.start, rows.stop, width(b)))
    if travel:
        b2 = band_of(capture.lum('/tmp/pathpos-b.png'), rows)
        dx, dy, pk = est_xcorr(b, b2)
        d = (dx * dx + dy * dy) ** 0.5
        w = width(b)
        print('  TRAVEL over %.1f s: dx %d, dy %d, distance %.1f px = %.2f of the band width '
              '(xcorr peak %.3f)' % (gap, dx, dy, d, d / w if w else float('nan'), pk))
        print('  ACCEPTANCE (a third of the width, %.0f px): %s'
              % (w / 3.0 if w else 0, 'PASS' if w and d >= w / 3.0 else 'FAIL'))
        return 0

    print()
    print('POSITIVE CONTROL - known displacement, must be recovered')
    print('  applied        peak dx,dy        peak error      xcorr dx,dy     xcorr error')
    ok = {'peak': True, 'xcorr': True}
    for dx, dy in ((20, 0), (60, 6), (0, 40), (-45, -12)):
        moved = shift(b, dx, dy)
        p0 = est_peak(b)
        p1 = est_peak(moved)
        pe = (p1[0] - p0[0] - dx, p1[1] - p0[1] - dy)
        xc = est_xcorr(b, moved)
        xe = (xc[0] - dx, xc[1] - dy)
        print('  (%4d,%4d)   (%6.1f,%6.1f)   (%5.1f,%5.1f)     (%4d,%4d)     (%4d,%4d)'
              % (dx, dy, p1[0] - p0[0], p1[1] - p0[1], pe[0], pe[1], xc[0], xc[1], xe[0], xe[1]))
        if max(abs(pe[0]), abs(pe[1])) > 2.0:
            ok['peak'] = False
        if max(abs(xe[0]), abs(xe[1])) > 2:
            ok['xcorr'] = False

    print()
    print('  peak  recovers every displacement within 2 px: %s' % ok['peak'])
    print('  xcorr recovers every displacement within 2 px: %s' % ok['xcorr'])
    keep = ('both' if ok['peak'] and ok['xcorr'] else
            'peak' if ok['peak'] else 'xcorr' if ok['xcorr'] else 'neither')
    print('  KEPT: %s' % keep)
    return 0


if __name__ == '__main__':
    sys.exit(main())
