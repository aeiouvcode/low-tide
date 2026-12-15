"""skyarm: the sky colour arm on the sea endpoint, and the population question it decides.

WHY. tests/mask-and-colour.txt found our water's red-to-blue ratio outside the bright region at 6.23 against the
reference's 1.21, and that scaling our RED ONLY down to the reference's R/B takes the bright share from 0.0135 to
0.0037 against the reference's 0.0076. The conclusion drawn there - that the population excess is a colour artefact -
rests on an operation that is not colour-neutral in luminance: it lowers red, leaves green and blue, and so lowers the
pixel's luminance. A bright threshold is a luminance threshold, so a red-only scale moves the count for the trivial
reason that it makes the frame darker.

THIS FILE BUILDS THE ARM THAT CLAIM NEEDS. Desaturate every sky colour toward its own Rec.709 luminance by k - a hue
change at CONSTANT luminance - and ask whether the bright population moves. If the share stays near the sea build's
own figure the colour-artefact claim is falsified and the population excess is real; if it collapses toward 0.0037 the
claim stands.

THE KNOB. One parameter applied to the whole sky colour axis: at the end of skyGrad() (which also feeds the fog colour
and the foam colour) and at the end of sky() (the gradient, the sun's core and halo, the cloud colour).

    col <- mix(col, vec3(dot(col, vec3(.2126,.7152,.0722))), k)

k = 0 is the shipped sky, k = 1 a fully grey sky of the same luminance at every point. NOT part of the knob: sunCol
where the shader adds it straight to the water - the specular lobe, the subsurface term, the rake term. That is the
sun's own colour, not the sky's. If the water is still orange at k = 1, that is where the orange lives.

THE SEA ARM IS REBUILT HERE, AND THE RECORD'S G IS NOT WHAT IT WAS DESCRIBED AS. The 10:41 build applied its detail
scale with four string replacements, one of which never matched the shader:

    f.replace('(n0-nz)*.16+(m0-nz)*.10', ...)     # the shader says (m0-mz), so this replacement did nothing

so the detail's Z component - the component that carries most of the tilt on a sea whose waves run along y - stayed at
FULL amplitude while its X component went to eight per cent. The record's G is therefore a half-scaled detail, not
"swell, smooth detail, facet octave and cap octave all at 0.08". Both builds are measured here: G_rec is the record's,
reproduced exactly to show the fault; G is the corrected one the record describes.

    python3 tests/skyarm.py             # tables
    python3 tests/skyarm.py --fresh     # re-render instead of reading the cache
    python3 tests/skyarm.py --pair      # tables plus the full-frame pair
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
THR = 0.25
BANDS = [(0.51, 4.50), (4.50, 8.36), (8.36, 12.22), (12.22, 15.97), (15.97, 19.59)]
EDGES = [400] + [400 + int(round((907 - 400) * i / 10.0)) for i in range(1, 11)]
WATER = slice(400 - R0, 907 - R0)


# --- the sea arm, exactly as the 10:41 build applied it (its own four replacements, one of which misses) ---
def g_record(fa):
    f = fa.replace('waveAmp*=sea.x;', 'waveAmp*=sea.x*%s;' % '0.08')
    f = f.replace('(n0-nx)*.16+(m0-mx)*.10', '(n0-nx)*%.4f+(m0-mx)*%.4f' % (0.16 * .08, 0.10 * .08))
    # THE MISS, REPRODUCED ON PURPOSE: the shader says (m0-mz), so this replacement never matched and the detail's z
    # component stayed at full amplitude. patchlib would refuse this; this function exists to reproduce the old build.
    assert f.count('(n0-nz)*.16+(m0-nz)*.10') == 0
    f = f.replace('(n0-nz)*.16+(m0-nz)*.10', '(n0-nz)*%.4f+(m0-nz)*%.4f' % (0.16 * .08, 0.10 * .08))
    assert f.count('(n0-nz)*.16+(m0-mz)*.10') == 1, 'the miss is no longer present: this is not the 12:00 build'
    f = f.replace('(f0-fx)*1.0*', '(f0-fx)*%.4f*' % .08)
    f = f.replace('*0.35*cap);', '*%.4f*cap);' % (0.35 * .08))
    f = f.replace('vec2 dq=vec2(p.x*.75,p.y*1.45)*2.2', 'vec2 dq=vec2(p.x*.75,p.y*1.45)*%.3f' % (2.2 * 3))
    f = f.replace('vec2 dq2=vec2(p.x*.45,p.y*.87)*5.5', 'vec2 dq2=vec2(p.x*.45,p.y*.87)*%.3f' % (5.5 * 3))
    f = f.replace('float K=1.80;', 'float K=%.3f;' % (1.80 * 3))
    f = f.replace('vec2 dq3=vec2(p.x*1.3,p.y*2.1)*9.0', 'vec2 dq3=vec2(p.x*1.3,p.y*2.1)*%.3f' % (9.0 * 3))
    return f


# --- the sea arm the record describes: all four amplitudes at 0.08, both horizontal components, frequency x3 ---
SEA_ANCHORS = [
    ('waveAmp*=sea.x;', 'waveAmp*=sea.x*.08;'),
    ('(n0-nx)*.16+(m0-mx)*.10', '(n0-nx)*.0128+(m0-mx)*.0080'),
    ('(n0-nz)*.16+(m0-mz)*.10', '(n0-nz)*.0128+(m0-mz)*.0080'),
    ('(f0-fx)*1.0*(1.-0.9*nightF)', '(f0-fx)*.08*(1.-0.9*nightF)'),
    ('*0.35*cap);', '*.0280*cap);'),
    ('vec2 dq=vec2(p.x*.75,p.y*1.45)*2.2', 'vec2 dq=vec2(p.x*.75,p.y*1.45)*6.6'),
    ('vec2 dq2=vec2(p.x*.45,p.y*.87)*5.5', 'vec2 dq2=vec2(p.x*.45,p.y*.87)*16.5'),
    ('float K=1.80;', 'float K=5.40;'),
    ('vec2 dq3=vec2(p.x*1.3,p.y*2.1)*9.0', 'vec2 dq3=vec2(p.x*1.3,p.y*2.1)*27.0'),
]

GRAD_RET = '  return mix(zn,hz*glowAz,g);'
SKY_TAIL = ('  if(rainF>0.01){\n'
            '    float fl=pow(max(0.,sin(t*.53+sin(t*1.7)*.9)),60.);\n'
            '    col+=vec3(.75,.82,1.)*fl*rainF*.9;\n'
            '  }\n'
            '  return col;')


def patch(fa, anchors):
    for old, new in anchors:
        assert fa.count(old) == 1, 'anchor is not the shape this harness expects: %r' % old[:60]
        fa = fa.replace(old, new)
    return fa


def sky_k(fa, k):
    assert fa.count(GRAD_RET) == 1 and fa.count(SKY_TAIL) == 1
    grad_new = ('  vec3 cG=mix(zn,hz*glowAz,g);\n'
                '  float Lg=dot(cG,vec3(.2126,.7152,.0722));\n'
                '  return mix(cG,vec3(Lg),%.6f);' % k)
    sky_new = ('  if(rainF>0.01){\n'
               '    float fl=pow(max(0.,sin(t*.53+sin(t*1.7)*.9)),60.);\n'
               '    col+=vec3(.75,.82,1.)*fl*rainF*.9;\n'
               '  }\n'
               '  float Lsk=dot(col,vec3(.2126,.7152,.0722));\n'
               '  return mix(col,vec3(Lsk),%.6f);' % k)
    return fa.replace(GRAD_RET, grad_new).replace(SKY_TAIL, sky_new)


def normals(fa):
    f = fa.replace('vec3 col;vec3 hit;', 'vec3 col;vec3 hit;vec3 gn=vec3(0.,1.,0.);')
    f = f.replace('vec3 n=waveN(hit.xz,.35);', 'vec3 n=waveN(hit.xz,.35);gn=n;')
    f = f.replace('frag=vec4(col+gr,1.);', 'frag=vec4(gn*0.5+0.5,1.);')
    return f


def render(s, vert, fa, r0=R0):
    js = (F.JS.replace('__VERT__', json.dumps(vert)).replace('__FS__', json.dumps(fa))
            .replace('__RW__', str(W)).replace('__RH__', str(H)).replace('__R0__', str(r0))
            .replace("gl.uniform3f(L('sea'),1.,1.,0.);", "gl.uniform3f(L('sea'),%s,%s,%s);" % SEA))
    b64 = s.evaluate('(function(){try{return (' + js + ')}catch(e){return "ERR "+(e&&e.message||e)}})()')
    if b64 is None or str(b64).startswith('ERR '):
        raise SystemExit('skyarm: the probe did not run: %s' % b64)
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(H - r0, W, 4)[::-1].astype(np.float32) / 255.0


def lin(a):
    a = a[..., :3].astype(np.float64)
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def lum(c):
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def core50(L):
    b = L > THR
    if b.sum() < 50:
        return float('nan')
    cols = np.repeat(np.arange(L.shape[1]), b.sum(axis=0))
    q25, q75 = np.percentile(cols, [25, 75])
    return (q75 - q25) * OUR_DPP


def water_stats(c, rows):
    r = c[rows]
    L = lum(r)
    b = L > THR
    nb = ~b
    out = {'share': float(b.mean()), 'core': core50(L), 'mean': float(L.mean())}
    out['rb'] = float(r[..., 0][nb].mean() / r[..., 2][nb].mean()) if nb.any() else float('nan')
    out['bands'] = []
    for i in range(10):
        a0, a1 = EDGES[i] - R0, EDGES[i + 1] - R0
        Lb = L[a0:a1]
        out['bands'].append((float(Lb.mean()), float(Lb.std() / Lb.mean())))
    return out


def ref_matched():
    """the reference at 412 px over 32.2 degrees, resized in linear light."""
    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    rc = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    Lref = lum(rc)
    half = int(round(32.2 / REF_DPP / 2))
    c0, c1 = ref.shape[1] // 2 - half, ref.shape[1] // 2 + half
    bands = []
    for a0, a1 in BANDS:
        r0 = int(REF_HZ + REF_FPX * math.tan(math.radians(a0)))
        r1 = int(REF_HZ + REF_FPX * math.tan(math.radians(a1)))
        crop = Lref[r0:r1, c0:c1].astype(np.float32)
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        bands.append((float(rr.mean()), float(rr.std() / rr.mean())))
    s0 = int(round(REF_HZ - REF_FPX * math.tan(math.radians(2.0))))
    s1 = int(round(REF_HZ - REF_FPX * math.tan(math.radians(0.35))))
    sky = ref[s0:s1]
    med = [float(np.median(sky[..., i])) for i in range(3)]          # encoded
    left = sky[:, :sky.shape[1] // 3]
    lmed = [float(np.median(left[..., i])) for i in range(3)]        # encoded
    skyl = rc[s0:s1]
    lin_med = [float(np.median(skyl[..., i])) for i in range(3)]     # linear
    lin_left = skyl[:, :skyl.shape[1] // 3]
    lin_lmed = [float(np.median(lin_left[..., i])) for i in range(3)]
    return {'bands': bands, 'sky_med': med, 'sky_rb': med[0] / med[2],
            'left_med': lmed, 'left_rb': lmed[0] / lmed[2], 'sky_rows': (s0, s1),
            'sky_lin': lin_med, 'sky_lin_rb': lin_med[0] / lin_med[2],
            'left_lin_rb': lin_lmed[0] / lin_lmed[2],
            'sky_lum': float(lum(np.array(lin_med)))}


def our_sky_rows(a0=0.35, a1=2.0, f=1.6, pitch=-0.14):
    def row(a):
        uv = f * math.tan(math.radians(a)) - pitch
        return (1.0 - uv) / 2.0 * 915.0
    return int(round(row(a1))), int(round(row(a0)))


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    grec = g_record(base)
    g = patch(base, SEA_ANCHORS)
    assert grec != g
    KS = [0.33, 0.37, 0.41, 1.0]          # the reference's own sky hue at the same band, and a fully grey sky
    builds = {'ship': base, 'G record': grec, 'G': g}
    for k in KS:
        builds['G record k=%.2f' % k] = sky_k(grec, k)
    for k in KS:
        builds['G k=%.2f' % k] = sky_k(g, k)
    builds['ship k=1.00'] = sky_k(base, 1.0)

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        out = {k: render(s, vert, v) for k, v in builds.items()}
        out['n_ship'] = render(s, vert, normals(base))
        out['n_Grec'] = render(s, vert, normals(grec))
        out['n_G'] = render(s, vert, normals(g))
        return out

    cache = '/tmp/skyarm-cache2.npz'
    if os.path.exists(cache) and '--fresh' not in sys.argv:
        z = np.load(cache)
        R = {k: z[k] for k in z.files}
    else:
        R = cdp.with_session(W, H, 3, go)
        np.savez(cache, **R)
    REF = ref_matched()

    def tilt(a):
        n = a[:, :, :3] * 2.0 - 1.0
        return np.degrees(np.arccos(np.clip(np.abs(n[:, :, 2]), -1, 1)))

    print('THE SKY ARM ON THE SEA ENDPOINT. Native 412x915, the page sea, t = 12, scene 0. Water rows 400-907,')
    print('threshold 0.25 linear. NOTE, and it governs every share below: 0.25 is a LUMINANCE threshold (21 per cent')
    print('red), so a bright share is partly a hue comparison. That is why the arm holds luminance and moves only hue.')
    print('\n  THE REFERENCE, same instrument:')
    print('    water R/B outside bright 1.210, bright share 0.0076, core50 1.02 deg')
    print('    sky 0.35-2.0 deg above the horizon, encoded medians %.3f %.3f %.3f, R/B %.3f (left third %.3f);'
          % (tuple(REF['sky_med']) + (REF['sky_rb'], REF['left_rb'])))
    print('    the same band in linear light: R/B %.3f (left third %.3f), median linear luminance %.4f'
          % (REF['sky_lin_rb'], REF['left_lin_rb'], REF['sky_lum']))

    print('\n  THE BUILDS:')
    print('  %-16s %8s %9s %8s %9s %9s %9s' % ('build', 'share', 'core50', 'R/B', 'mean L', 'sky R/B', 'sky L'))
    S = {}
    sr0, sr1 = our_sky_rows()
    for name in builds:
        c = lin(R[name])
        st = water_stats(c, WATER)
        sky = c[sr0 - R0:sr1 - R0]
        enc = R[name][sr0 - R0:sr1 - R0, :, :3].astype(np.float64)
        st['sky_rb'] = float(np.median(sky[..., 0]) / np.median(sky[..., 2]))
        st['sky_enc_rb'] = float(np.median(enc[..., 0]) / np.median(enc[..., 2]))
        st['sky_med'] = [float(np.median(sky[..., i])) for i in range(3)]
        st['sky_lum'] = float(lum(np.array(st['sky_med'])))
        S[name] = st
        print('  %-16s %8.4f %8.2f deg %8.3f %9.4f %9.3f %9.4f'
              % (name, st['share'], st['core'], st['rb'], st['mean'], st['sky_rb'], st['sky_lum']))

    print('\n  TILT SIGMA, bands 1-5 (the sky knob does not touch geometry):')
    for name, key in (('ship', 'n_ship'), ('G record', 'n_Grec'), ('G', 'n_G')):
        t = tilt(R[key])
        print('  %-10s %s' % (name, '  '.join('%.2f' % t[EDGES[i] - R0:EDGES[i + 1] - R0].std() for i in range(5))))

    print('\n  BAND MEANS AND CV AGAINST THE REFERENCE AT MATCHED RESOLUTION (bands 1-5 are the valid domain):')
    hdr = '  %-12s' % 'build' + ''.join(' band %d mean/CV ratio' % (i + 1) for i in range(5))
    print(hdr)
    for name in builds:
        row = ''.join(' %7.4f/%.2f %5.2f' % (S[name]['bands'][i][0], S[name]['bands'][i][1],
                                             S[name]['bands'][i][0] / REF['bands'][i][0]) for i in range(5))
        print('  %-12s%s' % (name, row))
    print('  %-12s%s' % ('reference', ''.join(' %7.4f/%.2f     -' % REF['bands'][i] for i in range(5))))

    # THE 10:44 OPERATION, RUN AS A CONTROL ON THIS BUILD: scale the rendered red channel alone so the water's R/B
    # lands on the reference's, and count. It lowers luminance, which is why it read as a population collapse.
    c = lin(R['G']).copy()
    w = c[WATER]
    nb = lum(w) <= THR
    f = 1.21 / float(w[..., 0][nb].mean() / w[..., 2][nb].mean())
    w[..., 0] *= f
    Lr = lum(w)
    print('\n  THE RED-ONLY SCALE OF 10:44, AS A CONTROL ON THIS SAME BUILD: red x%.3f puts the water R/B at 1.21 and')
    print('  the bright share reads %.4f against the constant-luminance arm\'s %.4f. The difference between those two'
          % (float((Lr > THR).mean()), S['G k=0.37']['share']))
    print('  numbers is the luminance the red-only scale removes, not a colour effect.')

    ks = [0.0] + KS
    rbs = [S['G' if k == 0.0 else 'G k=%.2f' % k]['rb'] for k in ks]
    print('\n  R/B OUTSIDE BRIGHT AGAINST k (corrected G): ' + ', '.join('%.2f -> %.3f' % (k, v) for k, v in zip(ks, rbs)))
    print("  and the SKY'S OWN linear R/B against k: " + ', '.join(
        '%.2f -> %.3f' % (k, S['G' if k == 0.0 else 'G k=%.2f' % k]['sky_rb']) for k in ks))
    print('  the reference sky at the same band: median %.3f, left third (no sun) %.3f' % (REF['sky_lin_rb'], REF['left_lin_rb']))
    kbest = None
    for j in range(len(ks) - 1):
        if rbs[j] > 1.21 >= rbs[j + 1]:
            kbest = ks[j] + (rbs[j] - 1.21) / (rbs[j] - rbs[j + 1]) * (ks[j + 1] - ks[j])
            break
    print('  k that hits the reference water R/B: %s' % ('%.2f' % kbest if kbest is not None else 'none in 0..1'))
    if kbest is None and rbs[-1] > 1.21:
        print('  NOT REACHABLE BY SKY DESATURATION: the water stays above the reference R/B with the sky fully grey,')
        print('  so the residual orange is carried by sunCol where it is added straight to the water - the specular')
        print('  lobe, the subsurface term and the rake - and not by the sky.')

    if '--pair' in sys.argv:
        kp = 0.37
        def go2(s):
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
            s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                           'BITS': json.dumps([0] * capture.NCELL)})
            return {'ship': render(s, vert, base, 0),
                    'Gsky': render(s, vert, sky_k(grec, kp), 0)}
        F2 = cdp.with_session(W, H, 3, go2)
        out = '/downloads/pair-sky-2026-12-15.png'
        compose(F2['ship'], F2['Gsky'], out, kp)
        print('\n  PAIR WRITTEN: %s (k = %.2f)' % (out, kp))
    return 0


def compose(a, b, path, k, scale=2):
    """shipped sea and sky on the left, the endpoint sea with the neutral sky on the right."""
    from PIL import ImageDraw
    h, w = a.shape[:2]
    out = Image.new('RGB', (w * 2 * scale + 12, h * scale + 34), (18, 18, 20))
    for i, f in enumerate((a, b)):
        im = Image.fromarray((np.clip(f[:, :, :3], 0, 1) * 255).astype(np.uint8))
        im = im.resize((w * scale, h * scale), Image.LANCZOS)
        out.paste(im, (i * (w * scale + 12), 34))
    d = ImageDraw.Draw(out)
    d.text((8, 12), 'SHIPPED SEA AND SKY', fill=(235, 235, 235))
    d.text((w * scale + 20, 12), 'ENDPOINT SEA, SKY HUE NEUTRALISED (k %.2f)' % k, fill=(235, 235, 235))
    out.save(path)


if __name__ == '__main__':
    sys.exit(main())
