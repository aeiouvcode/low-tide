"""frameclock: does ANYTHING in the frame change with time, band by band?

WHY THIS EXISTS. pathpos reports the sun's path travelling 0.0 px at every gap from 0.1 s to 3.5 s, with a
cross-correlation peak of 0.98 to 0.99 that barely decays, and it reports the same after a 31 px high-pass, so the
result is not the path's static luminance envelope hiding moving structure. A band that is 99 per cent correlated
with itself after a tenth of a second is not a slow sea - it is more likely a frame whose clock is not advancing.
Both readings are consistent with the number, and the difference decides whether the path result is a fact about
the sea or an artifact of the capture.

So this asks the smaller question first: over a gap in which the near water is known to move, which row bands of the
frame change at all, and by how much. A frame whose every band is static is a broken clock pin, and no travel
measurement from it means anything. A frame whose near water moves while the path band does not is the finding.

    python3 tests/frameclock.py [--gap 2.0] [--bands ...] [--ratio R0,R1] [--seaonly]
    python3 tests/frameclock.py --sweep 0.05,0.1,0.2,0.5,1,2 --bands 1200-1400,2300-2600 --seaonly

THE SWEEP IS THE DECORRELATION CURVE, and it is the acceptance's first half. Pearson correlation of a band against
itself after a gap is scale-free, needs no correspondence to exist, and does not care how the band moved - which is
exactly right for a path whose position cannot change. The half-time (where the curve crosses 0.5) is the number.
"""
import json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, pathpos

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT = '200-500,700-1000,1100-1400,1500-1800,1900-2200,2300-2600'


def corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).mean() / (a.std() * b.std() + 1e-12))


def main():
    argv = sys.argv[1:]
    gap = float(argv[argv.index('--gap') + 1]) if '--gap' in argv else 2.0
    spec = argv[argv.index('--bands') + 1] if '--bands' in argv else DEFAULT
    bands = [tuple(int(v) for v in s.split('-')) for s in spec.split(',')]
    seaonly = '--seaonly' in argv
    sweep = [float(v) for v in argv[argv.index('--sweep') + 1].split(',')] if '--sweep' in argv else None
    hp = int(argv[argv.index('--hp') + 1]) if '--hp' in argv else 0
    scene = int(argv[argv.index('--scene') + 1]) if '--scene' in argv else 0
    gaps = sweep if sweep else [gap]
    # the timestamp strip can only prove 10.000 to 18.191 s (13 bits at ms resolution), so the sweep must fit there
    base = capture.BASE_MS / 1000.0 + (1 << capture.NBITS) / 1000.0 - max(gaps) - 0.05
    assert base >= 10.0, 'sweep does not fit the strip window' 

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        if seaonly:
            s.evaluate(pathpos.SEA_ONLY)
        capture.grab(s, base, scene, '/tmp/fc-a.png', band=bands[0])
        for g in gaps:
            capture.grab(s, base + g, scene, '/tmp/fc-%g.png' % g, band=bands[0])
        return True

    cdp.with_session(412, 915, 3, go)
    A = capture.lum('/tmp/fc-a.png')
    if sweep:
        print('DECORRELATION CURVE, scene %d, sea only %s, high-pass %d px, baseline t = %.2f s, Pearson correlation '
              'of each band with itself' % (scene, seaonly, hp, base))
        print()
        print('  rows          ' + ''.join('  %6gs' % g for g in gaps))
        for r0, r1 in bands:
            a = pathpos.highpass(A[r0:r1], hp)
            print('  %-12s  ' % ('%d-%d' % (r0, r1))
                  + ''.join('  %6.3f ' % corr(a, pathpos.highpass(capture.lum('/tmp/fc-%g.png' % g)[r0:r1], hp))
                            for g in gaps))
        print()
        print('  A curve that does not fall is a static band; one that crosses 0.5 has a decorrelation time.')
        return 0
    B = capture.lum('/tmp/fc-%g.png' % gap)
    print('frame %dx%d (device px), t = %.2f s against %.2f s, gap %.2f s' % (A.shape[1], A.shape[0], base, base + gap, gap))
    print()
    print('  rows          mean lum A   mean lum B   corr      mean |diff|   max |diff|')
    print('  WHOLE FRAME   %-11.4f  %-11.4f  %-8.3f  %-12.4f  %.4f'
          % (A.mean(), B.mean(), corr(A, B), np.abs(A - B).mean(), np.abs(A - B).max()))
    for r0, r1 in bands:
        a, b = A[r0:r1], B[r0:r1]
        print('  %-12s  %-11.4f  %-11.4f  %-8.3f  %-12.4f  %.4f'
              % ('%d-%d' % (r0, r1), a.mean(), b.mean(), corr(a, b),
                 np.abs(a - b).mean(), np.abs(a - b).max()))
    print()
    print('  A band whose mean |diff| is 0.0000 and whose correlation is 1.000 is not slow, it is not rendering.')
    if len(bands) >= 2:
        near, far = bands[-1], bands[0] if len(bands) == 2 else None
        # the two ratios that could be called "near-to-far", computed on the LAST band and the band named by --ratio
        if '--ratio' in argv:
            r0, r1 = [int(v) for v in argv[argv.index('--ratio') + 1].split(',')]
            a0, b0 = A[r0:r1], B[r0:r1]
            a1, b1 = A[bands[0][0]:bands[0][1]], B[bands[0][0]:bands[0][1]]
            d0, d1 = np.abs(a0 - b0).mean(), np.abs(a1 - b1).mean()
            c0, c1 = corr(a0, b0), corr(a1, b1)
            print()
            print('  NEAR-TO-FAR RATIO, near %d-%d against far %d-%d' % (r0, r1, bands[0][0], bands[0][1]))
            print('    mean |diff|  near %.4f  far %.4f  ratio %.2f   (absolute, scales with brightness)'
                  % (d0, d1, d0 / d1 if d1 else float('nan')))
            print('    1 - corr     near %.4f  far %.4f  ratio %.2f   (scale-free, but blows up as far approaches 1)'
                  % (1 - c0, 1 - c1, (1 - c0) / (1 - c1) if c1 < 1 else float('nan')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
