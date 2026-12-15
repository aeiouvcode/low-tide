"""termstats: which term carries the variance, the spectrum and the level - three statistics, one probe pass.

WHY. The frame's visible gaps are contrast (band 3 CV is 2.9 times the reference's) and colour (the sky is four times
too red-saturated). The water/sky per-channel ratio already showed the colour is the sky's, not the water's. The
contrast question is still open, and the parent's instruction is to answer it by measurement rather than by another
constant: remove one term at a time and read THREE statistics on the same renders - the band mean (level), the
coefficient of variation against the reference's own, and the horizontal power-spectrum slope in cycles per degree.

THE HYPOTHESIS UNDER TEST, stated before the run: if the contrast excess is the sky's saturation appearing as
variance, then the term that samples the sky - the reflection - will dominate the CV decomposition. If instead the
specular or the body dominates, the contrast is the water's own and the sky is a separate defect.

    python3 tests/termstats.py
"""
import base64, json, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, nearshare as N

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0 = F.W, F.H, F.R0
SEA = (1.472, 0.6897, 0.1222)
SKY = (368, 389)
OUR_DPP = 0.07827
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
REF_HZ, REF_FPX, REF_DPP = 1257, 3941.5, 0.01454


def draw(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('termstats: the probe did not run: %s' % b64)
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1]
    a = a[:, :, :3].astype(np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def grid(lin):
    g = np.zeros((H, W)); g[R0:] = lin
    return g


def stats(g):
    out = []
    for i in range(10):
        b = g[EDGES[i]:EDGES[i + 1]]
        out.append((float(b.mean()), float(b.std() / b.mean())))
    return out


def slope(g, i, dpp=OUR_DPP, lo=0.06, hi=6.0):
    rows = [g[r, :] for r in range(EDGES[i], EDGES[i + 1])]
    n = rows[0].size
    win = np.hanning(n)
    P = None
    for r in rows:
        x = r - r.mean()
        X = np.fft.rfft(x * win)
        p = X.real ** 2 + X.imag ** 2
        P = p if P is None else P + p
    P /= len(rows)
    f = np.fft.rfftfreq(n, d=dpp)
    m = (f >= lo) & (f <= hi)
    return float(np.polyfit(np.log10(f[m]), np.log10(P[m] + 1e-30), 1)[0])


def refstats():
    a = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    c = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    g = 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]
    out = []
    for i in range(5):
        a0 = EDGES[i] * 0 + [0.51, 4.50, 8.36, 12.22, 15.97][i]
        a1 = [4.50, 8.36, 12.22, 15.97, 19.59][i]
        r0 = int(REF_HZ + REF_FPX * np.tan(np.radians(a0))); r1 = int(REF_HZ + REF_FPX * np.tan(np.radians(a1)))
        b = g[r0:r1]
        out.append((float(b.mean()), float(b.std() / b.mean())))
    return out


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    for k in N.LINES:
        N.drop(base, k)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'ship': draw(s, vert, base)}
        for k in N.LINES:
            out[k] = draw(s, vert, N.drop(base, k))
        return out

    R = cdp.with_session(W, H, 3, go)
    S = {k: stats(grid(v)) for k, v in R.items()}
    SL = {k: [slope(grid(v), i) for i in range(5)] for k, v in R.items()}
    ref = refstats()

    print('REFERENCE, bands 1-5: mean and CV')
    for i in range(5):
        print('  band %d   mean %.4f   CV %.3f' % (i + 1, ref[i][0], ref[i][1]))

    print('\nCV PER BAND, leave one term out at a time, probe at t = 12, sea as the page')
    print('  build        b1     b2     b3     b4     b5    CV excess over the reference (b3)   CV delta b3')
    for k in ['ship'] + list(N.LINES):
        cv = [S[k][i][1] for i in range(5)]
        print('  %-10s %6.3f %6.3f %6.3f %6.3f %6.3f        %5.2fx                    %+6.1f per cent'
              % (k, cv[0], cv[1], cv[2], cv[3], cv[4], cv[2] / ref[2][1],
                 100 * (cv[2] - S['ship'][2][1]) / S['ship'][2][1]))

    print('\nMEAN LEVEL PER BAND')
    print('  build        b1     b2     b3     b4     b5    level delta b3')
    for k in ['ship'] + list(N.LINES):
        m = [S[k][i][0] for i in range(5)]
        print('  %-10s %6.4f %6.4f %6.4f %6.4f %6.4f      %+6.1f per cent'
              % (k, m[0], m[1], m[2], m[3], m[4], 100 * (m[2] - S['ship'][2][0]) / S['ship'][2][0]))

    print('\nSPECTRAL SLOPE PER BAND (reference: %s)' % ' '.join('%.2f' % x for x in [-1.32, -1.27, -1.12, -1.03, -0.85]))
    print('  build        b1     b2     b3     b4     b5')
    for k in ['ship'] + list(N.LINES):
        print('  %-10s %6.2f %6.2f %6.2f %6.2f %6.2f' % (k, SL[k][0], SL[k][1], SL[k][2], SL[k][3], SL[k][4]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
