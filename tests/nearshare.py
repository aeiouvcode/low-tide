"""nearshare: what puts light into the near field, and whether removing it costs the near water its structure.

WHY. Band 9 is seen at 64.83 degrees where water reflects 9.2 per cent of what it faces, and it measures 63.9 per cent
of the horizon sky - SEVEN TIMES ITS OWN REFLECTANCE. Band 1 is a faithful mirror (0.531 predicted, 0.552 measured),
so the far field is physics and the near field is not. This removes one term at a time and reads, for each, the band's
mean, its ratio to the sky, its CV and its above-half fraction.

THE TWO FAILURE MODES THIS HAS TO CATCH, both named before the run:
  1. a near field that is correctly dark and completely featureless - so the CV must not collapse with the mean;
  2. a dark that arrives as a uniform dim rather than as contrast - so the above-half fraction must stay roughly where
     it is while the mean falls, because the water should darken in its troughs and keep its highlights.

    python3 tests/nearshare.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0, HORIZON, SKY = F.W, F.H, F.R0, F.HORIZON, F.SKY

# each entry: a substring that identifies one line of the shader, and what that line becomes
LINES = {
    'foam':  ('col=mix(col,foamCol,foam*.8);', 'col=mix(col,foamCol,0.);'),
    'rake':  ('clamp(sl,-.35,.35)', ''),
    'sss':   ('body+=mix(sunCol,vec3(.05,.35,.3),.55)', ''),
    'amb':   ('vec3(.020,.028,.033)', ''),
    'spec':  ('float spec=pow(', 'float spec=0.;'),
    'body':  ('vec3 body=mix(deep,shallow', 'vec3 body=vec3(0.);'),
    'refl':  ('float fres=.02+.98', 'float fres=0.;'),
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
    assert n == 1, 'the line for %s matched %d times' % (key, n)
    return '\n'.join(out)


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

    def bands(tag):
        lin, srgb = R[tag]
        g = np.zeros((H, W)); g[R0:] = lin
        gs = np.zeros((H, W)); gs[R0:] = srgb
        sky = float(np.median(g[SKY[0]:SKY[1]]))
        bl = G.bands_below(g, HORIZON, 4, 10)
        bs = G.bands_below(gs, HORIZON, 4, 10)
        res = {}
        for i, ((a, b), (c, d)) in enumerate(zip(bl, bs), 1):
            m = g[a:b].mean()
            res[i] = (m, m / sky, float(g[a:b].std() / m) if m > 0 else float('nan'),
                      float(np.mean(gs[c:d] > 0.5 * gs[c:d].max())))
        return sky, res

    sky0, B = bands('ship')
    print('nearshare  horizon sky %.4f  (band 9 is seen at 64.8 deg where water reflects 0.092)' % sky0)
    print('\n  DECOMPOSITION of band 9, one term removed at a time:')
    print('  term removed   band 9 mean   ratio to sky   CV     above half   share of the band')
    m0, r0, cv0, ah0 = B[9]
    print('  (shipped)        %8.4f      %6.3f      %5.3f    %7.4f          -' % (m0, r0, cv0, ah0))
    for k in ('rake', 'foam', 'spec', 'body', 'sss', 'amb', 'refl'):
        _, Bk = bands(k)
        m, r, cv, ah = Bk[9]
        print('  %-12s     %8.4f      %6.3f      %5.3f    %7.4f      %+6.1f per cent'
              % (k, m, r, cv, ah, 100 * (m0 - m) / m0))

    print('\n  THE TWO FAILURE MODES, for the two largest terms and for the far field:')
    print('  build        band   mean     ratio    CV      above half')
    for k in ('ship', 'rake', 'foam'):
        _, Bk = bands(k)
        for b in (1, 8, 9, 10):
            m, r, cv, ah = Bk[b]
            print('  %-11s  %3d  %7.4f  %6.3f   %5.3f   %7.4f' % ('shipped' if k == 'ship' else k, b, m, r, cv, ah))
    return 0


if __name__ == '__main__':
    sys.exit(main())
