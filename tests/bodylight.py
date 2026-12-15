"""bodylight: does the water's BODY raise the bright share, or only the level? The sensitivity that decides the pair.

WHY. tests/far-field-shares.txt showed the reflection weight moving the bright share in bands 1 to 3 the right way and
the level the wrong way: half weight takes band 2 from 1.17 to 0.71 times the reference's mean. The obvious pair is
reflection down for the share, body up for the level - but ONLY IF THE BODY DOES NOT ALSO RAISE THE SHARE. If both
levers push the share the same way the pair is not independent and the decomposition has to change. So this file asks
one question and nothing else: hold the reflection at half weight and move the body, and see whether the share moves.

THE POSITIVE CONTROL, which is now required at the top of every sweep: the builds' fragments must all hash differently
BEFORE anything is measured. Four identical builds once produced a tidy table showing that a term does nothing, and that
table was indistinguishable in shape from a real finding.

    python3 tests/bodylight.py
"""
import base64, json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD, banddist as BD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
THR = 0.25
EDGES, WATER = BD.EDGES, BD.WATER
FRES = 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);'
FRES_HALF = 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*0.500;'
BODY = 'vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;'
BODIES = [0.16, 0.30, 0.45]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    builds = {'ship': base, 'fres x0.50, body 0.16': P.sub(base, FRES, FRES_HALF, 'fresnel half')}
    for b in BODIES[1:]:
        f = P.sub(base, FRES, FRES_HALF, 'fresnel half')
        f = P.sub(f, BODY, BODY.replace('*0.16;', '*%.2f;' % b), 'body scale')
        builds['fres x0.50, body %.2f' % b] = f

    # THE POSITIVE CONTROL
    hashes = P.distinct(builds)
    print('POSITIVE CONTROL, before any number is measured: every build must be a different shader.')
    for k, h in hashes.items():
        print('  %-24s %s' % (k, h))

    cache = '/tmp/bodylight-cache.npz'
    if os.path.exists(cache):
        z = np.load(cache)
        R = {k: z[k] for k in z.files}
    else:
        def go(s):
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
            s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                           'BITS': json.dumps([0] * capture.NCELL)})
            return {k: SD.render(s, vert, v) for k, v in builds.items()}
        R = cdp.with_session(W, H, 3, go)
        np.savez(cache, **R)

    ref = np.asarray(Image.open('/downloads/ref-original.jpg').convert('RGB'), dtype=np.float64) / 255.0
    rl = np.where(ref <= 0.04045, ref / 12.92, ((ref + 0.055) / 1.055) ** 2.4)
    Lref = SD.lum(rl)
    half = int(round(32.2 / BD.REF_DPP / 2))
    c0, c1 = ref.shape[1] // 2 - half, ref.shape[1] // 2 + half
    rsh, rmn = [], []
    for i in range(5):
        a0 = float(BD.our_angle(np.array([float(EDGES[i])]))[0])
        a1 = float(BD.our_angle(np.array([float(EDGES[i + 1])]))[0])
        r0, r1 = BD.ref_rows(a0, a1)
        crop = Lref[r0:r1, c0:c1].astype(np.float32)
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        rsh.append(float((rr > THR).mean())); rmn.append(float(rr.mean()))

    print('\nTHE SENSITIVITY. Reflection held at half weight, body scale moved. Share per band, the ratio to the')
    print('reference, and the band mean against the reference\'s:')
    print('  build                     ' + ''.join('  b%d share/ratio/level' % (i + 1) for i in range(5)))
    out = {}
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells, vals = [], []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            vals.append((sh, mn))
            cells.append('%6.4f/%5.1fx/%4.2f' % (sh, sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        out[k] = vals
        print('  %-24s %s' % (k, ''.join('  ' + c for c in cells)))
    print('  %-24s %s' % ('reference',
          ''.join('  %6.4f/    - /1.00' % rsh[i] for i in range(5))))

    print('\n  DOES THE BODY MOVE THE SHARE? From body 0.16 to 0.45 at half reflection, per band:')
    a = out['fres x0.50, body 0.16']; b = out['fres x0.50, body 0.45']
    for i in range(5):
        dsh = b[i][0] - a[i][0]
        dmn = b[i][1] / a[i][1] if a[i][1] > 0 else float('nan')
        print('    band %d: share %6.4f -> %6.4f  (%+.4f, %+.0f per cent)   mean x%.3f'
              % (i + 1, a[i][0], b[i][0], dsh, 100 * dsh / a[i][0] if a[i][0] > 0 else float('nan'), dmn))
    print('\n  If the share is close to flat while the mean rises, the body buys level without buying bright pixels and')
    print('  the pair is independent. If the share rises with the mean, both levers push it the same way and the')
    print('  decomposition needs a different second term.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
