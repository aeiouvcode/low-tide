"""band1share: what the bright population of band 1 is made of, on the absolute statistic.

THE HORIZON IS PART OF THE INSTRUMENT NOW. Row 400 on a 412x915 capture, frame-detected by
glitter_geom.horizon_from_frame and cross-checked against the formula's 393.45 - the seven rows between them are the
wave crests at the horizon, and the frame is the measurement. Band edges, written down before the measurement:
offset 4 below the horizon, ten equal bands of the remaining rows, band 10 clipped to row 907 because the timestamp
strip occupies the bottom 8. Band 1 is rows 404-455.

WHAT IS MEASURED. The share of band 1's pixels above 0.25 linear luminance, and then the same share with one term of
the shader removed at a time. The drop, as a fraction of the shipped bright area, is that term's share of the bright
population. This is a different question from the earlier decomposition of band 1's MEAN, which the reflection owned
at 50.4 per cent - a bright area is a threshold statistic and the mean is not.

PREDICTION, stated before the render: the specular lobe owns most of band 1's bright area, because a bright pixel is
one where a facet lines up with the half-vector, while the reflection owns the band's mean. FALSIFIED IF removing the
reflection drops the bright area by more than half - that would mean the bright pixels are mirror pixels rather than
glints, and the band is bright because it is a mirror.

    python3 tests/band1share.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0 = F.W, F.H, F.R0
HORIZON = 400
THR = 0.25

LINES = {
    'spec':   ('float spec=pow(', 'float spec=0.;'),
    'refl':   ('float fres=.02+.98', 'float fres=0.;'),
    'foam':   ('col=mix(col,foamCol,foam*.8);', 'col=mix(col,foamCol,0.);'),
    'body':   ('vec3 body=mix(deep,shallow', 'vec3 body=vec3(0.);'),
    'sss':    ('body+=mix(sunCol,vec3(.05,.35,.3),.55)', ''),
    'rake':   ('clamp(sl,-.35,.35)', ''),
    'amb':    ('vec3(.020,.028,.033)', ''),
    'fog':    ('float fog=1.-exp(-dist*.004', 'float fog=0.;'),
}


def drop(fa, key):
    sub, new = LINES[key]
    out, n = [], 0
    for line in fa.split('\n'):
        if sub in line:
            n += 1
            if new:
                out.append(new)
            continue
        out.append(line)
    assert n == 1, '%s matched %d lines' % (key, n)
    return '\n'.join(out)


def bright(L, horizon=HORIZON):
    g = np.zeros((H, W)); g[R0:] = L
    b = G.bands_below(g, horizon, 4, 10)
    r0, r1 = b[0][0], min(b[0][1], 907)
    return float((g[r0:r1] > THR).mean()), (r0, r1)


def tail(L, horizon=HORIZON):
    """The band's own tail share: the fraction above median + 0.5*(peak - median) INSIDE BAND 1.

    LEVEL-INVARIANT BY CONSTRUCTION, and that is the point. An absolute threshold cannot separate "this term makes
    some pixels bright" from "this term makes the whole band brighter": a term that carries half the band's luminance
    will push pixels over a fixed threshold everywhere. This measure moves with the band's own level, so what it
    reports is the shape of the tail. It is used WITHIN one band of one image and never compared across images -
    that is what made the k-share invalid.
    """
    g = np.zeros((H, W)); g[R0:] = L
    b = G.bands_below(g, horizon, 4, 10)
    r0, r1 = b[0][0], min(b[0][1], 907)
    sub = g[r0:r1]
    med = float(np.median(sub)); pk = float(sub.max())
    return float((sub > (med + 0.5 * (pk - med))).mean())


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    for k in LINES:
        drop(base, k)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'ship': F.draw(s, vert, base)}
        for k in LINES:
            out[k] = F.draw(s, vert, drop(base, k))
        return out

    R = cdp.with_session(W, H, 3, go)
    b0, rows = bright(R['ship'][0])
    print('band 1 rows %d-%d at horizon row %d, threshold %.2f linear, shipped bright share %.4f'
          % (rows[0], rows[1], HORIZON, THR, b0))
    t0 = tail(R['ship'][0])
    print('  band 1 own tail share (level-invariant): %.4f' % t0)
    print('\n  term removed   abs bright  share of it   own tail  share of the tail')
    for k in ('spec', 'refl', 'foam', 'rake', 'body', 'sss', 'amb', 'fog'):
        v = bright(R[k][0])[0]; t = tail(R[k][0])
        print('  %-12s     %8.4f    %6.1f %%      %7.4f   %6.1f per cent'
              % (k, v, 100 * (b0 - v) / b0, t, 100 * (t0 - t) / t0))
    print('\n  THE BAND EDGE AS A RANGE. Band 1 re-measured with the horizon two rows either way:')
    for hz in (HORIZON - 2, HORIZON, HORIZON + 2):
        vals = {k: bright(R[k][0], hz)[0] for k in ('ship', 'spec', 'refl')}
        print('  horizon %d  shipped %.4f   spec off %.4f   refl off %.4f' % (hz, vals['ship'], vals['spec'], vals['refl']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
