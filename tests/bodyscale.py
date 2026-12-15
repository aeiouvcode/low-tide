"""bodyscale: what the body term IS, what magnitude its description implies, and what a scale sweep actually buys.

WHY. tests/band5.txt names the body term as 50.1 per cent of band 5's mean and the specular at 7.4, so the body is
where the far field's excess lives. But two things have to be settled before a number is written into the shader:

1. THE ARITHMETIC IS NOT LINEAR. col is not a sum: `col=mix(body,refl,fres)` mixes them, then the tonemap
   `col/(1+col*.22)` and `pow(col,.9)` compress it. So "remove 45.9 per cent of the mean" does not translate into a
   scale factor on the body by any formula. This sweeps the scale and measures what each one buys.

2. THE MAGNITUDE MUST COME FROM WHAT THE TERM IS, NOT FROM THE RATIO IT LANDS ON. `body=mix(deep,shallow,crest*.8)`
   is the water's own diffuse colour: deep (0.012,0.09,0.11) luminance 0.0749, shallow (0.03,0.22,0.24) luminance
   0.1810. Against the horizon sky of 0.2631 that is 0.28 to 0.69 of the sky. A Lambertian surface under a uniform sky
   radiance L returns a*L, and deep clear water's albedo in the visible is 0.02 to 0.10, so the body SHOULD sit at 0.05
   to 0.10 of the sky - a scale of 0.15 to 0.18 on the present constants. That is the number this file tests, and the
   ratio it lands on is a consequence to be reported, not a target to be hit.

3. AND THE RAKE, measured before and after the tonemap. Removing it RAISES the band mean by 14 to 20 per cent, which
   would be impossible for a zero-mean additive term unless the tonemap is doing it. clamp(sl,-.35,.35) has a mean of
   zero over a symmetric slope field, so its linear contribution should be zero and its tonemapped contribution
   negative, because a concave curve compresses the bright half of the variance more than it lifts the dark half.

    python3 tests/bodyscale.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F, nearshare as N

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0 = F.W, F.H, F.R0
SEA = (1.472, 0.6897, 0.1222)
SKY = (368, 389)
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
REF = [0.374, 0.239, 0.150, 0.100, 0.054]        # reference bands 1-5, matched sky, tests/angle-match.txt
BODY = 'vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.));'
RAKE = 'clamp(sl,-.35,.35)'
TONEMAP = ('col=col/(1.+col*.22);', 'col=pow(max(col,0.),vec3(.9));')


def sub(fa, pairs):
    out = fa
    for a, b in pairs:
        assert a in out, 'missing: %s' % a[:40]
        out = out.replace(a, b)
    return out


def draw(s, vert, fa, t='12.0'):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA)
            .replace("L('t'),12.0", "L('t'),%s" % t).replace("L('tg'),12.0", "L('tg'),%s" % t))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('bodyscale: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1]
    a = a[:, :, :3].astype(np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def bands(lin):
    g = np.zeros((H, W)); g[R0:] = lin
    sky = float(np.median(g[SKY[0]:SKY[1]]))
    return sky, [float(g[EDGES[i]:EDGES[i + 1]].mean()) / sky for i in range(10)]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]

    scales = ['1.0', '0.5', '0.25', '0.18', '0.16', '0.10', '0.0']
    builds = {'ship': base}
    for f in scales[1:]:
        builds['body' + f] = sub(base, [(BODY, BODY[:-1] + '*%s;' % f)])
    builds['rakeoff'] = sub(base, [(RAKE, '0.')])
    builds['body0.16rakeoff'] = sub(builds['body0.16'], [(RAKE, '0.')])
    builds['notm'] = sub(base, [(TONEMAP[0], ''), (TONEMAP[1], '')])
    builds['notm_rakeoff'] = sub(builds['rakeoff'], [(TONEMAP[0], ''), (TONEMAP[1], '')])
    builds['notm_body0.16'] = sub(builds['body0.16'], [(TONEMAP[0], ''), (TONEMAP[1], '')])

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: draw(s, vert, v) for k, v in builds.items()}

    R = cdp.with_session(W, H, 3, go)
    S = {k: bands(v) for k, v in R.items()}
    sky0, B0 = S['ship']

    print('BODY SCALE SWEEP, band mean-to-sky, tonemapped as shipped. Sky %.4f.' % sky0)
    print('  scale   band1   band2   band3   band4   band5   ratio5  ratio1   body share of band 5')
    for k in ['ship'] + ['body' + f for f in scales[1:]]:
        _, B = S[k]
        share = 100 * (B0[4] - B[4]) / B0[4]
        print('  %-6s %7.3f %7.3f %7.3f %7.3f %7.3f   %5.2f   %5.2f      %+6.1f per cent'
              % (k.replace('body', '') if k != 'ship' else '1.0', B[0], B[1], B[2], B[3], B[4],
                 B[4] / REF[4], B[0] / REF[0], share))

    print('\nTHE RAKE BEFORE AND AFTER THE TONEMAP, band 5 mean-to-sky:')
    for tag, ship, off in (('tonemapped', 'ship', 'rakeoff'), ('pre-tonemap', 'notm', 'notm_rakeoff')):
        _, a = S[ship]; _, b = S[off]
        print('  %-12s shipped %.4f   rake off %.4f   rake contributes %+.1f per cent'
              % (tag, a[4], b[4], 100 * (a[4] - b[4]) / a[4]))

    print('\nTHE BODY AT 0.16 BEFORE AND AFTER THE TONEMAP, band 5 mean-to-sky:')
    for tag, ship, off in (('tonemapped', 'ship', 'body0.16'), ('pre-tonemap', 'notm', 'notm_body0.16')):
        _, a = S[ship]; _, b = S[off]
        print('  %-12s shipped %.4f   body 0.16 %.4f   body contributes %+.1f per cent'
              % (tag, a[4], b[4], 100 * (a[4] - b[4]) / a[4]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
