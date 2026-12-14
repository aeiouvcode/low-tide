"""farnormal: does the far field's normal move at all, and does relaxing the fades restore it?

THE PREDICTION THIS TESTS, stated before the arm: if the far normals are frozen beyond the fades in waveN,
then relaxing those fades should restore motion at distance, and the x-correlation peak between two frames two
seconds apart should fall below the near water's - while the foam and wave statistics stay unchanged, because
the change is in the normal field and not in the mask.

THE TWO FADES IN waveN:
  per-wave level of detail   mix(1., .12, lod)  - amplitude cut to 12 per cent with distance
  the detail gate            det = smoothstep(150., 30., d)  - chop switched off beyond 150 m

WHAT IS MEASURED, per band: the x-correlation peak over two seconds (the validated metric from pathpos.py,
which recovered every known displacement in its control), the displacement it reports, the band's width, and a
high-frequency energy figure for the guard.

    python3 tests/farnormal.py [--gap 2.0]
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, pathpos

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

BANDS = {
    'far/glitter rows 1100-1400': (slice(1100, 1400), slice(0, 1236)),
    'near water rows 2400-2600':  (slice(2400, 2600), slice(0, 1236)),
}


def hf_energy(b):
    """High-frequency energy of a band: the standard deviation of what a small blur removes."""
    import numpy as np
    x = b.astype(np.float64)
    blur = x.copy()
    for _ in range(3):
        blur = (blur + np.roll(blur, 1, 0) + np.roll(blur, -1, 0) + np.roll(blur, 1, 1)
                + np.roll(blur, -1, 1)) / 5.0
    return float((x - blur).std())


def main():
    argv = sys.argv[1:]
    gap = float(argv[argv.index('--gap') + 1]) if '--gap' in argv else 2.0

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {}
        for name in BANDS:
            tag = name.split()[0].replace('/', '-')
            a = '/tmp/fn-%s-a.png' % tag
            b = '/tmp/fn-%s-b.png' % tag
            capture.grab(s, 12.0, 0, a)
            capture.grab(s, 12.0 + gap, 0, b)
            out[name] = (a, b)
        return out

    shots = cdp.with_session(412, 915, 3, go)
    print('  band                            width px   xcorr peak   dx,dy      hf energy')
    for name, (rr, cc) in BANDS.items():
        a, b = shots[name]
        A = capture.lum(a)[rr, cc]
        B = capture.lum(b)[rr, cc]
        dx, dy, pk = pathpos.est_xcorr(A, B)
        w = pathpos.width(A - A.min())
        print('  %-30s  %7.1f   %10.3f   (%3d,%3d)   %9.5f'
              % (name, w, pk, dx, dy, hf_energy(A)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
