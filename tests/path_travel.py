"""path_travel: how far the sun's path travels in two seconds, in pixels and in fractions of its own width.

THE ACCEPTANCE THIS MEASURES. The earlier acceptance - the glitter's correlation half-life must be shorter
than the near water's - was a category error: a correlation half-life scales with the size of the feature
being tracked, and the near water's features are a few pixels across while the path is 182 px wide. The
restated acceptance is in the band's own terms: THE PATH MUST TRAVEL AT LEAST A THIRD OF ITS OWN WIDTH OVER
TWO SECONDS, about 60 px. A third is the point at which a viewer sees the path having moved rather than
merely shimmering in place.

AND IT IS A PROXY, which is stated here rather than discovered later: the reference for this lane is a single
frame, so its temporal behaviour cannot be measured at all. We do not know whether a real photograph's glitter
path also sits still; the path's overall position is set by the sun's azimuth, which does not change over
seconds in reality either. What changes in a real sea is the fine structure inside the path. So the number is
a proxy for "a viewer sees the path move", the reference cannot adjudicate it, and if the frame still looks
static at the restated target then the proxy is wrong rather than the frame.

    python3 tests/path_travel.py [--gap 2.0]
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, pathcentroid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    argv = sys.argv[1:]
    gap = float(argv[argv.index('--gap') + 1]) if '--gap' in argv else 2.0
    t0 = 12.0

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        a = '/tmp/travel-a.png'
        b = '/tmp/travel-b.png'
        ra = capture.grab(s, t0, 0, a)
        rb = capture.grab(s, t0 + gap, 0, b)
        return a, b, ra + rb

    a, b, rej = cdp.with_session(412, 915, 3, go)
    ca, wa = pathcentroid.centroid(capture.lum(a), slice(1100, 1400))
    cb, wb = pathcentroid.centroid(capture.lum(b), slice(1100, 1400))
    if ca is None or cb is None:
        print('REFUSED: no path found in one of the frames')
        return 4
    travel = abs(cb - ca)
    width = 0.5 * (wa + wb)
    print('captures rejected and retried: %d' % rej)
    print('  centroid at t=%.1f s: %.1f px   at t=%.1f s: %.1f px   width %.1f px'
          % (t0, ca, t0 + gap, cb, width))
    print('  travel over %.1f s: %.1f px = %.2f of the path width' % (gap, travel, travel / width))
    print('  ACCEPTANCE (a third of the width, %.0f px): %s'
          % (width / 3.0, 'PASS' if travel >= width / 3.0 else 'FAIL'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
