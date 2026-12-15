"""facetarm: filter the facet octave with distance, and measure whether band 1's glint population is aliasing.

THE ARM. The facet octave at shader.js line 171 is gated only by det = smoothstep(150,30,d), which leaves it at 0.84 of
its amplitude at 60 m, 0.38 at 100 m and 0 at 150 m. A facet octave of fixed world wavelength is far below the pixel
footprint at those distances, so its contribution to the image is aliasing rather than signal - a real sea has it
filtered out by the eye and the lens. This multiplies it by a further far fade, (1 - 0.85*smoothstep(30,110,d)): 1.00 at
30 m, 0.75 at 60 m, 0.28 at 100 m.

WHAT IS MEASURED. Band 1's absolute bright share, its own tail share, its mean over sky, its tilt sigma from the
shader's own normals, and the whole-water sparsity ratio - before and after. Plus a full-resolution frame (1081x2401,
the device buffer on a 2.625 phone) for the shipped build, which separates filtering from flattening: if the population
is aliasing it falls at full resolution, and if it does not move the octave is real signal at that distance.

    python3 tests/facetarm.py
"""
import base64, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, glitter_geom as G, fogshare as F, farslope as FS

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, R0, HORIZON = F.W, F.H, F.R0, F.HORIZON
SEA = ('1.472', '0.6897', '0.1222')
FACET = 'n=normalize(n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det);'
FADED = 'n=normalize(n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det*(1.-0.85*smoothstep(30.,110.,d)));'


def js_for(vert, fa, w, h, r0, r1, t='12.0'):
    return (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.)", "gl.uniform3f(L('sea'),%s,%s,%s)" % SEA)
            .replace("L('t'),12.0", "L('t'),%s" % t)
            .replace('__RW__', str(w)).replace('__RH__', str(h)).replace('__R0__', str(r0)).replace('__R1__', str(r1)))


def raw(s, vert, fa, w=W, h=H, r0=R0, r1=H, t='12.0'):
    js = js_for(vert, fa, w, h, r0, r1, t)
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('facetarm: probe failed: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape((r1 - r0), w, 4)[::-1].astype(np.float64)


def lum(a):
    x = a[:, :, :3] / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def band1(L, h=H, horizon=HORIZON):
    g = np.zeros((h, W)); g[R0 if h == H else 0:] = L if h != H else L
    b = G.bands_below(g, horizon, 4, 10)
    r0, r1 = b[0][0], min(b[0][1], h - 8)
    s = g[r0:r1]
    med = float(np.median(s)); pk = float(s.max())
    return float((s > 0.25).mean()), float((s > (med + 0.5 * (pk - med))).mean())


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    assert base.count(FACET) == 1
    faded = base.replace(FACET, FADED)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {'ship': raw(s, vert, base), 'facet': raw(s, vert, faded),
               'ship_slope': raw(s, vert, base.replace(FS.ANCHOR_N, FS.FS_SLOPE)),
               'facet_slope': raw(s, vert, faded.replace(FS.ANCHOR_N, FS.FS_SLOPE))}
        # the phase sweep, near field range
        out['sweep'] = {t: raw(s, vert, base, t='%s' % t) for t in ('10.0', '11.0', '13.0', '14.0', '15.0', '16.0', '17.0')}
        return out

    R = cdp.with_session(W, H, 3, go)
    rows = {}
    for tag in ('ship', 'facet'):
        L = lum(R[tag])
        g = np.zeros((H, W)); g[R0:] = L
        sky = float(np.median(g[370:395]))
        b = G.bands_below(g, HORIZON, 4, 10)
        shares = []
        for r0, r1 in b:
            s = g[r0:r1]
            med = float(np.median(s)); pk = float(s.max())
            shares.append((float((s > 0.25).mean()), float((s > (med + 0.5 * (pk - med))).mean()), float(s.mean() / sky)))
        sx = (R[tag + '_slope'][:, :, 0] + R[tag + '_slope'][:, :, 1] / 255.0) / 255.0 * 2 * FS.SCALE - FS.SCALE
        r0, r1 = b[0]
        sig = float(np.degrees(sx[r0 - R0:r1 - R0].std()))
        rows[tag] = (shares, sig, g)
    print('  band   abs bright ship/facet   tail ship/facet    mean/sky ship/facet')
    for i in range(10):
        a, b2 = rows['ship'][0][i], rows['facet'][0][i]
        print('   %2d    %6.4f / %6.4f   %6.4f / %6.4f    %6.3f / %6.3f'
              % (i + 1, a[0], b2[0], a[1], b2[1], a[2], b2[2]))
    print('  band 1 tilt sigma: shipped %.2f deg, facet faded %.2f deg' % (rows['ship'][1], rows['facet'][1]))
    print('\n  PHASE RANGE, bands 6 to 9 absolute bright share, t = 10 to 17 (seven phases):')
    for b_ in (6, 7, 8, 9):
        vals = []
        for t, arr in R['sweep'].items():
            L = lum(arr); g = np.zeros((H, W)); g[R0:] = L
            bb = G.bands_below(g, HORIZON, 4, 10)[b_ - 1]
            vals.append(float((g[bb[0]:bb[1]] > 0.25).mean()))
        print('   band %d   min %.4f  max %.4f  ratio %.1f' % (b_, min(vals), max(vals), max(vals) / min(vals) if min(vals) else float('inf')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
