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

    python3 tests/frameclock.py [--gap 2.0] [--bands 200-500,700-1000,1100-1400,1500-1800,1900-2200,2300-2600]
"""
import json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture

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
    base = 12.0

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        capture.grab(s, base, 0, '/tmp/fc-a.png')
        capture.grab(s, base + gap, 0, '/tmp/fc-b.png')
        return True

    cdp.with_session(412, 915, 3, go)
    A = capture.lum('/tmp/fc-a.png')
    B = capture.lum('/tmp/fc-b.png')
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
    return 0


if __name__ == '__main__':
    sys.exit(main())
