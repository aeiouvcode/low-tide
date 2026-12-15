"""seq: a short real-time sequence of the sea, to be looked at rather than measured.

WHY. Every instrument on this lane has been retired, corrected or withdrawn tonight, and the question the todo exists
for is not an instrument question: does this read as a living sea, or as a still image with noise in it. That needs a
thing to look at, at the size the product is judged at.

WHAT IT PRODUCES. Frames of the sea canvas alone - every page element hidden except #sea and the timestamp strip, so
the strip still proves each frame is the frame asked for - sampled every --step seconds of pinned clock and encoded at
1/step fps, so the playback runs at real time. The delivered crop removes the 8 px strip from the bottom.

    python3 tests/seq.py --out /downloads/seq --frames 40 --step 0.05
"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, pathpos, refdist

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    argv = sys.argv[1:]
    out = argv[argv.index('--out') + 1] if '--out' in argv else '/downloads/seq'
    n = int(argv[argv.index('--frames') + 1]) if '--frames' in argv else 40
    step = float(argv[argv.index('--step') + 1]) if '--step' in argv else 0.05
    t0 = float(argv[argv.index('--t0') + 1]) if '--t0' in argv else 12.0
    start = int(argv[argv.index('--start') + 1]) if '--start' in argv else 0
    dpr = int(argv[argv.index('--dpr') + 1]) if '--dpr' in argv else 1
    # the guard band must be in DEVICE rows for this dpr: the horizon is H*(1+camPitch)/2, not a row carried from a
    # 3x capture - that is the straddling error again, in the guard rather than in a statistic.
    H = 915 * dpr
    hz = int(refdist.computed_row(H, 0.0))
    band = (hz + 2, min(H - capture.CELL * dpr, hz + int(0.10 * (H - hz))))
    os.makedirs(out, exist_ok=True)
    times = [t0 + k * step for k in range(n)]
    assert max(times) <= capture.BASE_MS / 1000.0 + (1 << capture.NBITS) / 1000.0 - 0.01, 'sequence leaves the strip window'

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        s.evaluate(pathpos.SEA_ONLY)
        for k, t in enumerate(times):
            capture.grab(s, t, 0, os.path.join(out, 'seq-%03d.png' % (start + k)), band=band, dpr=dpr)
        return True

    print('band %d-%d of %d device rows' % (band[0], band[1], H))
    cdp.with_session(412, 915, dpr, go)
    print('%d frames, %.2f s of clock, step %.3f s' % (n, n * step, step))
    return 0


if __name__ == '__main__':
    sys.exit(main())
