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
    python3 tests/pathpos.py --travel [--gap 2.0]
    python3 tests/pathpos.py --gaps 0.1,0.25,0.5,1,1.5,2,3,4,6

THE HIGH-PASS, AND WHY THE RAW BAND CANNOT ANSWER IT EITHER. The band's variance is dominated by the path's overall
luminance envelope, which is set by the sun's azimuth and does not move over seconds. A zero-lag cross-correlation
peak of 0.98 on the raw band can therefore mean "the envelope is still the envelope" while the fine structure inside
it has churned completely. --hp K subtracts a K-pixel box mean before anything is measured, so the estimator sees
the structure rather than the envelope. The positive control is re-run on the high-passed band, because a filter
that removes the feature being tracked would make the travel read zero for a reason that has nothing to do with
the sea.

THE PEAK THRESHOLD, AND WHY A DISPLACEMENT IS WITHHELD WITHOUT ONE. Phase correlation always returns a lag, so a band
with no self-similarity at all still produces a number. Measured on a sea-only frame, the null is: unrelated content
gives a peak of 0.011 to 0.029 (path band against sky band 0.013, path against near 0.020, sky against near 0.011),
while the same band against itself gives 1.000. PEAK_MIN = 0.10 is about four times the highest null, and below it
this file prints NO CORRESPONDENCE instead of a distance.

THE OVERLAY, AND WHY THE SCREENSHOT CAN PIN A MOVING SEA AT ZERO LAG. A page screenshot contains the sea canvas plus
.film, .curtain, #weatherfx and the type. Any static overlay inside the measured band holds the cross-correlation
peak at zero lag no matter what the water does, and the positive control cannot see this because it shifts the
overlay along with the sea. --seaonly hides every body child except the sea canvas and the timestamp strip, so the
screenshot is water and the proof and nothing else.

THE GAP SWEEP, AND WHY A SINGLE GAP CANNOT ANSWER THE QUESTION. The travel at the acceptance gap of 2.0 s is 0 px.
There are two very different worlds that both produce that number: the band does not change at all, or the band
recurs with a period that divides the gap. One gap cannot tell them apart, and the second world would make the
acceptance look impossible when the sea is in fact moving. The sweep measures the same displacement at a series of
gaps and reports the correlation at each, so a frozen band shows a flat high curve and a recurrence shows a dip.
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


PEAK_MIN = 0.10


def travel_of(b, b2):
    """Displacement and peak, with the peak's own threshold. Returns (dx, dy, distance, peak, reportable)."""
    dx, dy, pk = est_xcorr(b, b2)
    return dx, dy, (dx * dx + dy * dy) ** 0.5, pk, pk >= PEAK_MIN


def highpass(b, k):
    """Subtract a k-pixel box mean, so the band's own envelope stops dominating the correlation."""
    import numpy as np
    if not k:
        return b
    r = k // 2
    p = np.pad(b, r, mode='edge')
    ii = np.cumsum(np.cumsum(p, axis=0), axis=1)
    ii = np.pad(ii, ((1, 0), (1, 0)))
    h, w = b.shape
    box = (ii[k:k + h, k:k + w] - ii[0:h, k:k + w] - ii[k:k + h, 0:w] + ii[0:h, 0:w]) / float(k * k)
    return b - box


SEA_ONLY = """(function(){
  var st=document.getElementById('__sea_only');
  if(!st){st=document.createElement('style');st.id='__sea_only';
    st.textContent='body > *:not(#sea):not(#__capture_strip){visibility:hidden !important}';
    document.head.appendChild(st);}
  return 'sea only';})()"""


def main():
    argv = sys.argv[1:]
    hp = int(argv[argv.index('--hp') + 1]) if '--hp' in argv else 0
    seaonly = '--seaonly' in argv
    rows = slice(*[int(v) for v in (argv[argv.index('--band') + 1].split(',')
                                    if '--band' in argv else ['1100', '1400'])])

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        if seaonly:
            s.evaluate(SEA_ONLY)
        capture.grab(s, 12.0, 0, '/tmp/pathpos-a.png')
        return True

    if '--gaps' in argv:
        gaps = [float(v) for v in argv[argv.index('--gaps') + 1].split(',')]
        # capture's timestamp strip encodes t*1000-10000 in 12 bits, so it can only prove a frame between 10.0
        # and 14.095 s. The whole sweep has to fit inside that window or the frames cannot prove their own stamps.
        base = 14.0 - max(gaps) - 0.05
        assert base >= 10.0, 'sweep does not fit the strip window; shorten the gaps'

        def go3(s):
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
            s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                           'BITS': json.dumps([0] * capture.NCELL)})
            if seaonly:
                s.evaluate(SEA_ONLY)
            capture.grab(s, base, 0, '/tmp/pathpos-g0.png', band=(rows.start, rows.stop))
            for g in gaps:
                capture.grab(s, base + g, 0, '/tmp/pathpos-g%g.png' % g, band=(rows.start, rows.stop))
            return True

        cdp.with_session(412, 915, 3, go3)
        b = highpass(band_of(capture.lum('/tmp/pathpos-g0.png'), rows), hp)
        w = width(b)
        print('band rows %d-%d, high-pass %d px, width %.1f px, baseline t = %.2f s'
              % (rows.start, rows.stop, hp, w, base))
        print()
        print('  gap (s)   xcorr dx,dy     distance   fraction of width   xcorr peak')
        for g in gaps:
            bg = highpass(band_of(capture.lum('/tmp/pathpos-g%g.png' % g), rows), hp)
            dx, dy, d, pk, ok = travel_of(b, bg)
            if ok:
                print('  %-8g  (%4d,%4d)      %6.1f px      %6.2f            %.3f'
                      % (g, dx, dy, d, d / w if w else float('nan'), pk))
            else:
                print('  %-8g  NO CORRESPONDENCE (peak %.3f, below %.2f) - no displacement reported'
                      % (g, pk, PEAK_MIN))
        print()
        print('  A frozen band reads a flat curve near 1.0 at every gap; a recurrence dips and comes back.')
        return 0

    travel = '--travel' in argv
    gap = float(argv[argv.index('--gap') + 1]) if '--gap' in argv else 2.0

    def go2(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        if seaonly:
            s.evaluate(SEA_ONLY)
        capture.grab(s, 12.0, 0, '/tmp/pathpos-a.png')
        if travel:
            capture.grab(s, 12.0 + gap, 0, '/tmp/pathpos-b.png')
        return True

    cdp.with_session(412, 915, 3, go2)
    b = highpass(band_of(capture.lum('/tmp/pathpos-a.png'), rows), hp)
    print('band rows %d-%d, high-pass %d px, sea only %s, width %.1f px'
          % (rows.start, rows.stop, hp, seaonly, width(b)))
    if travel:
        b2 = highpass(band_of(capture.lum('/tmp/pathpos-b.png'), rows), hp)
        dx, dy, d, pk, ok = travel_of(b, b2)
        w = width(b)
        if not ok:
            print('  TRAVEL over %.1f s: NO CORRESPONDENCE (peak %.3f, below %.2f). The band has no self-similarity '
                  'at this gap, so it has no trackable position and no distance is reported.'
                  % (gap, pk, PEAK_MIN))
            print('  ACCEPTANCE (a third of the width, %.0f px): NOT MEASURABLE at this gap' % (w / 3.0 if w else 0))
            return 0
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
