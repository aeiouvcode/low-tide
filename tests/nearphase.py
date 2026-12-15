"""nearphase: the near field's excess light is real on average and swings 7x with phase, so decompose it at a BRIGHT phase.

WHY. Frame 000 reads band 9 at 0.639 of the horizon sky where water at 64.8 deg reflects 0.092. The probe pinned at
t = 12 reads the same band at 0.095 - a trough. Across twelve phases spanning the s60L set the near bands average
0.37 to 0.52 against reflectances of 0.05 to 0.11, so the excess is steady on average and phase is the variable that
was missing. This finds the bright phase and decomposes band 9 there, which is where the question can be answered.

    python3 tests/nearphase.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F, nearshare as N

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0, HORIZON, SKY = F.W, F.H, F.R0, F.HORIZON, F.SKY


def draw(s, vert, fa, t):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace("L('t'),12.0", "L('t'),%s" % t)
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0)))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('nearphase: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1]
    a = a[:, :, :3].astype(np.float32) / 255.0
    srgb = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return (0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]), srgb


def stats(L):
    lin, srgb = L
    g = np.zeros((H, W)); g[R0:] = lin
    gs = np.zeros((H, W)); gs[R0:] = srgb
    sky = float(np.median(g[SKY[0]:SKY[1]]))
    bl = G.bands_below(g, HORIZON, 4, 10)
    bs = G.bands_below(gs, HORIZON, 4, 10)
    out = {}
    for i, ((a, b), (c, d)) in enumerate(zip(bl, bs), 1):
        m = g[a:b].mean()
        out[i] = (m, m / sky, float(g[a:b].std() / m), float(np.mean(gs[c:d] > 0.5 * gs[c:d].max())))
    return out


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    ts = ['10.0', '11.0', '12.0', '13.0', '14.0', '15.0', '16.0']

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {'sweep': {t: draw(s, vert, base, t) for t in ts}}

    R = cdp.with_session(W, H, 3, go)
    print('  t      band 1 ratio   band 6    band 9    band 10')
    best, bv = None, -1
    for t in ts:
        S = stats(R['sweep'][t])
        print('  %-5s    %6.3f      %6.3f    %6.3f    %6.3f' % (t, S[1][1], S[6][1], S[9][1], S[10][1]))
        if S[9][1] > bv:
            best, bv = t, S[9][1]
    print('\n  the bright phase is t = %s, band 9 at %.3f of the sky; decomposing there' % (best, bv))

    def go2(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'ship': draw(s, vert, base, best)}
        for k in N.LINES:
            out[k] = draw(s, vert, N.drop(base, k), best)
        return out

    R2 = cdp.with_session(W, H, 3, go2)
    S0 = stats(R2['ship'])
    m0, r0, cv0, ah0 = S0[9]
    print('\n  DECOMPOSITION of band 9 at t = %s:' % best)
    print('  term removed   band 9 mean   ratio    CV      above half   share of the band')
    print('  (shipped)        %8.4f    %6.3f   %5.3f    %7.4f         -' % (m0, r0, cv0, ah0))
    for k in ('rake', 'foam', 'spec', 'body', 'sss', 'amb', 'refl'):
        S = stats(R2[k]); m, r, cv, ah = S[9]
        print('  %-12s     %8.4f    %6.3f   %5.3f    %7.4f     %+6.1f per cent'
              % (k, m, r, cv, ah, 100 * (m0 - m) / m0))
    print('\n  THE TWO FAILURE MODES:')
    print('  build        band   mean     ratio    CV      above half')
    for k in ('ship', 'rake', 'foam', 'spec'):
        S = stats(R2[k])
        for b in (1, 7, 8, 9, 10):
            m, r, cv, ah = S[b]
            print('  %-11s  %3d  %7.4f  %6.3f   %5.3f   %7.4f' % ('shipped' if k == 'ship' else k, b, m, r, cv, ah))
    return 0


if __name__ == '__main__':
    sys.exit(main())
