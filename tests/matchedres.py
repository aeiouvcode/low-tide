"""matchedres: the texture comparison at the resolution the product actually displays.

THE ERROR THIS FILE CORRECTS. Every texture statistic this lane measured on captured frames was measured on a
1.62-fold UPSCALE: at devicePixelRatio 1 the page's applyScale gives base = min(dpr,1.5)*0.62 = 0.62, so the canvas
buffer is 255x567 while the screenshot is 412x915. The blur of that upscale steepens the measured spectral slope by
0.4 to 0.9 and cuts the measured CV by a quarter to a half. And the reference was measured at its NATIVE 68 pixels
per degree against our 12.8, so the two spectra were never at the same resolution either.

WHAT THIS DOES. Puts both images at the same angular scale and the same pixel scale - 412 px over 32.2 degrees,
12.8 pixels per degree - and measures slope, CV and f50 per band on each. Ours comes from the probe, which renders
natively at the requested size; the reference is Lanczos-resampled from its central 2215 px.

    python3 tests/matchedres.py
"""
import base64, json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
SEA = (1.472, 0.6897, 0.1222)
OUR_DPP = 0.07827
REF_FPX, REF_HZ, REF_DPP = 3941.5, 1257, 0.01454
BANDS = [(0.51, 4.50), (4.50, 8.36), (8.36, 12.22), (12.22, 15.97), (15.97, 19.59)]
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]


def lum_arr(a):
    c = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def probe(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    a = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1]
    a = a[:, :, :3].astype(np.float32) / 255.0
    return lum_arr(a)


def f50_slope(rows, dpp, lo=0.06, hi=6.0):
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
    ff, pp = f[m], P[m]
    c = np.cumsum(pp) / pp.sum()
    return float(ff[int(np.searchsorted(c, 0.5))]), float(np.polyfit(np.log10(ff), np.log10(pp + 1e-30), 1)[0])


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return probe(s, vert, base)

    lin = cdp.with_session(W, H, 3, go)
    g = np.zeros((H, W)); g[R0:] = lin

    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    RW = ref.shape[1]
    half = int(round(32.2 / REF_DPP / 2))
    c0, c1 = RW // 2 - half, RW // 2 + half

    print('MATCHED RESOLUTION: 412 px over 32.2 degrees, 12.8 px/deg, both images')
    print('  band   ours f50   ref f50   ratio    ours slope   ref slope   ours CV   ref CV   CV ratio')
    for i, (a0, a1) in enumerate(BANDS):
        o = g[EDGES[i]:EDGES[i + 1]]
        of, osl = f50_slope([o[j, :] for j in range(o.shape[0])], OUR_DPP)
        ocv = float(o.std() / o.mean())
        r0 = int(REF_HZ + REF_FPX * math.tan(math.radians(a0)))
        r1 = int(REF_HZ + REF_FPX * math.tan(math.radians(a1)))
        crop = ref[r0:r1, c0:c1]
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        # RESIZE IN LINEAR LIGHT. The first version resized through an 8-bit gamma round trip, which brightened the
        # reference by 30 per cent and pushed a quarter of its water over the 0.25 threshold. A resize averages light,
        # so it is done on the linear values in float with no encoding step at all.
        Lc = lum_arr(crop).astype(np.float32)
        rr = np.asarray(Image.fromarray(Lc, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        rf, rsl = f50_slope([rr[j, :] for j in range(rr.shape[0])], OUR_DPP)
        rcv = float(rr.std() / rr.mean())
        print('  %d      %6.3f    %6.3f    %5.2f      %6.2f      %6.2f    %6.3f  %6.3f    %5.2f'
              % (i + 1, of, rf, of / rf, osl, rsl, ocv, rcv, ocv / rcv))
    return 0


if __name__ == '__main__':
    sys.exit(main())
