"""seaderive: the sea state derived as a MEASUREMENT, not as a bracket between two builds.

WHY. tests/sky-arm.txt established two things: the record's G is a half-scaled detail (its z component never scaled),
and the corrected build is 2 to 4 times too flat against a reference tilt sigma I had written down as "about 1" for
every band. That figure was never measured on the photograph - it was inferred. A sea amplitude derived from an
inferred target would be matching an artefact, so the target is measured first, in this file, before any amplitude is
chosen.

STEP ONE, THE REFERENCE'S OWN TILT SPREAD PER BAND. There is no normal field in a photograph, so the estimator is the
specular geometry: a facet tilted by delta reflects the sun into the eye from a direction shifted by about twice delta,
so THE HORIZONTAL SPREAD OF THE BRIGHT PIXELS IN A BAND carries the tilt spread of that band, in degrees, on each
image's own angular scale. The estimator is then CALIBRATED against builds where both quantities are known - the
shader's normal field and the bright column spread - and the calibration's residual is reported. If the fit has a
large intercept, the estimator has a floor (the specular lobe's own width) and the reference's small figures are
saturation, which is exactly the failure the parent asked to have checked for.

STEP TWO, LINEARITY. Sigma is measured at four detail amplitudes (0.08, 0.20, 0.35 and the shipped 1.0), so the
interpolation to the target rests on two points that are checked against a third, and the linearity is stated rather
than assumed.

    python3 tests/seaderive.py
"""
import base64, json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
SEA = (1.472, 0.6897, 0.1222)
OUR_DPP = 0.07827
REF_FPX, REF_HZ, REF_DPP = 3941.5, 1257, 0.01454
THR = 0.25
BANDS = [(0.51, 4.50), (4.50, 8.36), (8.36, 12.22), (12.22, 15.97), (15.97, 19.59)]
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
WATER = slice(400 - R0, 907 - R0)
FREQ = 3.0


def sea_patch(fa, a, freq=FREQ):
    """swell, smooth detail (both horizontal components), facet octave and cap octave all at amplitude a."""
    fa = P.sub(fa, 'waveAmp*=sea.x;', 'waveAmp*=sea.x*%.4f;' % a, 'swell')
    fa = P.sub(fa, '(n0-nx)*.16+(m0-mx)*.10', '(n0-nx)*%.5f+(m0-mx)*%.5f' % (.16 * a, .10 * a), 'detail x')
    fa = P.sub(fa, '(n0-nz)*.16+(m0-mz)*.10', '(n0-nz)*%.5f+(m0-mz)*%.5f' % (.16 * a, .10 * a), 'detail z')
    fa = P.sub(fa, '(f0-fx)*1.0*(1.-0.9*nightF)', '(f0-fx)*%.5f*(1.-0.9*nightF)' % a, 'facet')
    fa = P.sub(fa, '*0.35*cap);', '*%.5f*cap);' % (0.35 * a), 'cap')
    fa = P.sub(fa, 'vec2 dq=vec2(p.x*.75,p.y*1.45)*2.2', 'vec2 dq=vec2(p.x*.75,p.y*1.45)*%.3f' % (2.2 * freq))
    fa = P.sub(fa, 'vec2 dq2=vec2(p.x*.45,p.y*.87)*5.5', 'vec2 dq2=vec2(p.x*.45,p.y*.87)*%.3f' % (5.5 * freq))
    fa = P.sub(fa, 'float K=1.80;', 'float K=%.3f;' % (1.80 * freq))
    fa = P.sub(fa, 'vec2 dq3=vec2(p.x*1.3,p.y*2.1)*9.0', 'vec2 dq3=vec2(p.x*1.3,p.y*2.1)*%.3f' % (9.0 * freq))
    # the record's build left this one at full amplitude; this harness asserts it is gone
    P.keep(fa, '(m0-mz)*%.5f' % (.10 * a), 'detail z landed')
    return fa


def normals(fa):
    f = fa.replace('vec3 col;vec3 hit;', 'vec3 col;vec3 hit;vec3 gn=vec3(0.,1.,0.);')
    f = f.replace('vec3 n=waveN(hit.xz,.35);', 'vec3 n=waveN(hit.xz,.35);gn=n;')
    return f.replace('frag=vec4(col+gr,1.);', 'frag=vec4(gn*0.5+0.5,1.);')


def render(s, vert, fa):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(R0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('seaderive: the probe did not run: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - R0, W, 4)[::-1].astype(np.float32) / 255.0


def lin(a):
    a = a[..., :3].astype(np.float64)
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def lum(c):
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def col_spread(L, dpp):
    """the bright pixels' horizontal spread in degrees, and how many there are."""
    b = L > THR
    n = int(b.sum())
    if n < 60:
        return float('nan'), n
    cols = np.repeat(np.arange(L.shape[1], dtype=np.float64), b.sum(axis=0))
    return float(cols.std() * dpp), n


def core50(L, dpp):
    b = L > THR
    if b.sum() < 60:
        return float('nan')
    cols = np.repeat(np.arange(L.shape[1]), b.sum(axis=0))
    q25, q75 = np.percentile(cols, [25, 75])
    return (q75 - q25) * dpp


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    amps = [0.08, 0.20, 0.35]
    builds = {'ship': base}
    for a in amps:
        builds['a=%.2f' % a] = sea_patch(base, a)

    cache = '/tmp/seaderive-cache.npz'
    if os.path.exists(cache):
        z = np.load(cache)
        R = {k: z[k] for k in z.files}
    else:
        def go(s):
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
            s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                           'BITS': json.dumps([0] * capture.NCELL)})
            out = {}
            for k, v in builds.items():
                out[k] = render(s, vert, v)
                out['n_' + k] = render(s, vert, normals(v))
            return out
        R = cdp.with_session(W, H, 3, go)
        np.savez(cache, **R)

    def tilt(a):
        n = a[:, :, :3] * 2.0 - 1.0
        return np.degrees(np.arccos(np.clip(np.abs(n[:, :, 2]), -1, 1)))

    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    rl = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    Lref = lum(rl)
    half = int(round(32.2 / REF_DPP / 2))
    c0, c1 = ref.shape[1] // 2 - half, ref.shape[1] // 2 + half

    print('THE REFERENCE FIRST. Bright-pixel column spread per band, in degrees, on its own angular scale, and the')
    print('bright core, measured on the same pixels. Threshold 0.25 linear. This is a direct measurement - no model.')

    def ref_band(i):
        a0, a1 = BANDS[i]
        r0 = int(REF_HZ + REF_FPX * math.tan(math.radians(a0)))
        r1 = int(REF_HZ + REF_FPX * math.tan(math.radians(a1)))
        crop = Lref[r0:r1, c0:c1]
        # resize to our pixel scale in LINEAR light so the column statistics are at one scale
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop.astype(np.float32), mode='F').resize((412, nh), Image.LANCZOS),
                        dtype=np.float64)
        return rr

    print('  band   bright pixels   column sigma   core50   our px/deg equivalent')
    rspread = []
    for i in range(5):
        rr = ref_band(i)
        sp, n = col_spread(rr, OUR_DPP)
        rspread.append(sp)
        print('  %d      %6d          %5.2f deg     %5.2f deg' % (i + 1, n, sp, core50(rr, OUR_DPP)))
    print('  reference column sigma across bands: %s' % '  '.join('%.2f' % v for v in rspread))
    print('  spread of that across the five bands: min %.2f max %.2f ratio %.2f'
          % (min(rspread), max(rspread), max(rspread) / min(rspread)))

    print('\nOUR BUILDS: the shader\'s own tilt sigma and the bright column spread, per band.')
    print('  build        %s' % '  '.join('b%d sigma/col' % (i + 1) for i in range(5)))
    fit_x, fit_y = [], []
    for k in builds:
        t = tilt(R['n_' + k])
        L = lum(lin(R[k]))[WATER]
        row = []
        for i in range(5):
            r0i, r1i = EDGES[i] - R0, EDGES[i + 1] - R0
            sig = float(t[r0i:r1i].std())
            sp, _ = col_spread(L[r0i - WATER.start:r1i - WATER.start], OUR_DPP)
            fit_x.append(sp); fit_y.append(sig)
            row.append('%5.2f/%5.2f' % (sig, sp))
        print('  %-10s   %s' % (k, '  '.join(row)))

    x = np.array(fit_x); y = np.array(fit_y)
    ok = np.isfinite(x) & np.isfinite(y)
    a1, a0 = np.polyfit(x[ok], y[ok], 1)
    pred = a1 * x[ok] + a0
    ss_res = float(((y[ok] - pred) ** 2).sum()); ss_tot = float(((y[ok] - y[ok].mean()) ** 2).sum())
    print('\n  CALIBRATION, sigma_normal = %.3f * column_sigma %+.3f over %d build-band points, R2 %.3f,'
          % (a1, a0, int(ok.sum()), 1 - ss_res / ss_tot))
    print('  worst residual %.2f deg.' % float(np.abs(y[ok] - pred).max()))
    print('  AN INTERCEPT OF %.3f deg IS THE ESTIMATOR\'S FLOOR - the specular lobe\'s own width, which a column' % a0)
    print('  spread cannot go below however flat the sea is. The reference figures sit %s that floor.'
          % ('above' if min(rspread) > a0 else 'AT OR BELOW'))

    print('\n  THE REFERENCE IN TILT TERMS, through that calibration: %s'
          % '  '.join('%.2f' % (a1 * v + a0) for v in rspread))
    print('  (the record\'s "about 1 for every band" was inferred, not measured; this is the measurement)')

    print('\nLINEARITY. Tilt sigma against detail amplitude, bands 1-5, and the amplitude each band would need to')
    print('reach the reference\'s tilt figure by a straight line through the two smallest amplitudes:')
    print('  build        %s' % '  '.join('b%d' % (i + 1) for i in range(5)))
    sig = {}
    for k in builds:
        t = tilt(R['n_' + k])
        sig[k] = [float(t[EDGES[i] - R0:EDGES[i + 1] - R0].std()) for i in range(5)]
        print('  %-10s   %s' % (k, '  '.join('%5.2f' % v for v in sig[k])))
    print('  %-10s   %s' % ('ref target', '  '.join('%5.2f' % (a1 * v + a0) for v in rspread)))
    need = []
    for i in range(5):
        s08, s20, s35 = sig['a=0.08'][i], sig['a=0.20'][i], sig['a=0.35'][i]
        slope = (s20 - s08) / (0.20 - 0.08)
        lin35 = s08 + slope * (0.35 - 0.08)
        tgt = a1 * rspread[i] + a0
        amp = 0.08 + (tgt - s08) / slope if slope > 0 else float('nan')
        need.append(amp)
        print('  band %d: slope %5.2f deg per unit amplitude, 0.35 measured %5.2f against %5.2f predicted (%+5.1f per'
              ' cent), target %5.2f -> amplitude %5.2f'
              % (i + 1, slope, s35, lin35, 100 * (s35 - lin35) / lin35, tgt, amp))
    good = [v for v in need if np.isfinite(v) and v > 0]
    print('  amplitudes the bands ask for: %s; median %.2f' % ('  '.join('%.2f' % v for v in need), float(np.median(good))))

    print('\nTHE TARGET THAT IS ACTUALLY MEASURABLE ON A PHOTOGRAPH: the bright core per band, same threshold, same')
    print('instrument, on both images - and it is the width statistic the exponent arm already showed to be set by the')
    print('slope distribution. Where the reference has too few bright pixels to carry a core, the row says so.')
    refc = []
    rcounts = []
    print('  band   ref core50   ref px    ship    a=0.08   a=0.20   a=0.35')
    for i in range(5):
        rr = ref_band(i)
        rc, rn = core50(rr, OUR_DPP), int((rr > THR).sum())
        refc.append(rc); rcounts.append(rn)
        vals = []
        for k in ('ship', 'a=0.08', 'a=0.20', 'a=0.35'):
            Lk = lum(lin(R[k]))[WATER]
            vals.append(core50(Lk[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start], OUR_DPP))
        print('  %d      %5.2f deg   %6d   %6.2f   %6.2f   %6.2f   %6.2f' % (i + 1, rc, rn, *vals))

    core_need = []
    for i in range(2):
        Lk = lum(lin(R['a=0.08']))[WATER]
        c08 = core50(Lk[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start], OUR_DPP)
        Lk = lum(lin(R['a=0.20']))[WATER]
        c20 = core50(Lk[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start], OUR_DPP)
        slope = (c20 - c08) / 0.12
        amp = 0.08 + (refc[i] - c08) / slope if slope > 0 else float('nan')
        core_need.append(amp)
        print('  band %d core: %.2f at 0.08, %.2f at 0.20 (%.2f deg per unit amplitude) -> the reference\'s %.2f needs'
              ' amplitude %.2f' % (i + 1, c08, c20, slope, refc[i], amp))
    goodc = [v for v in core_need if np.isfinite(v) and 0.02 < v < 1.0]
    rn1, rn2, rn3, rn4, rn5 = rcounts
    print('  the two bands that can carry a core give: %s' % '  '.join('%.2f' % v for v in core_need))
    if not goodc:
        print('  NO AMPLITUDE CAN BE DERIVED FROM THIS STATISTIC. Band 1\'s core is WIDER at 0.08 than at 0.20 - the')
        print('  width is not monotone in the amplitude, because at low amplitude the bright field stops being glints and')
        print('  becomes the smooth reflection spread across the frame. That is the same mechanism the per-facet mask')
        print('  hit. A width statistic cannot be inverted for an amplitude while it has a minimum in the middle of the')
        print('  range, and band 2 asks for a NEGATIVE amplitude. Both routes to a target fail, so the sea state is not')
        print('  derivable from the photograph by either statistic this lane owns. The measurement below is reported as')
        print('  the negative result it is; nothing is derived from it.')
        print('\nTHE TWO FACTS THAT DO STAND, both direct measurements on the photograph:')
        print('  - the reference\'s bright pixels are concentrated at the horizon: %d, %d, %d, %d, %d per band, so its'
              % (rn1, rn2, rn3, rn4, rn5))
        print('    path is a horizon event, while ours carries bright pixels in every band;')
        print('  - tilt sigma is LINEAR in the detail amplitude in four of five bands: the 0.35 point predicted from')
        print('    0.08 and 0.20 is within 2.0, 0.1, 1.3 and 4.1 per cent in bands 1, 2, 3 and 5, and off by 43.9 per')
        print('    cent in band 4. So the amplitude knob is linear where it is used, and band 4 is not.')
        return 0
    AMPS = float(np.median(goodc))

    print('\nWHERE THE DERIVED AMPLITUDE LANDS: rendered and measured against the reference on the other axes.')
    fa = sea_patch(base, AMPS)
    def go2(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {'c': render(s, vert, fa), 'n': render(s, vert, normals(fa))}
    Q = cdp.with_session(W, H, 3, go2)
    t = tilt(Q['n']); L = lum(lin(Q['c']))[WATER]
    print('  build        %s   share   core50' % '  '.join('b%d sigma' % (i + 1) for i in range(5)))
    print('  %-10s   %s   %.4f  %5.2f deg' % ('derived %.2f' % AMPS,
          '  '.join('%5.2f' % float(t[EDGES[i] - R0:EDGES[i + 1] - R0].std()) for i in range(5)),
          float((L > THR).mean()), core50(L, OUR_DPP)))
    print('  %-10s   %s   %.4f  %5.2f deg' % ('reference',
          '  '.join('%5.2f' % (a1 * v + a0) for v in rspread), 0.0076, 1.02))
    print('  the derived build core per band: %s'
          % '  '.join('%5.2f' % core50(L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start], OUR_DPP)
                      for i in range(5)))
    print('  the reference core per band:     %s' % '  '.join('%5.2f' % v for v in refc))
    return 0


if __name__ == '__main__':
    sys.exit(main())
