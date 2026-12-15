"""skyambient: is there a second light path in bands 2 and 3, or does the reflection carry them alone?

WHY. tests/body-sensitivity.txt found that the reflection is the only term with authority over the level in bands 2
and 3, and that the body's authority is a tenth to a third - so one parameter is being asked for two statistics. The
question the parent posed is structural, not a matter of weight: WHAT ELSE CARRIES LIGHT THERE.

WHAT THE SHADER ACTUALLY HAS, read before anything is rendered:
  - refl = sky(r, rough) * fade        the Fresnel-weighted SKY COLOUR, but through sky(), which includes the sun's core
                                       and halo, so it is also where the bright pixels come from;
  - body = mix(deep, shallow, crest) * 0.16   smooth, sub-threshold, too weak (measured);
  - col += vec3(.020,.028,.033) * (.55+.45*n.y) * smoothstep(60.,4.,dist)   a FIXED constant, not sky-coloured and not
                                       Fresnel-weighted, gated to the NEAR FIELD (60 m to 4 m) so it contributes nothing
                                       in bands 2 and 3, which sit at roughly 12 to 25 m.

SO THE FRESNEL-WEIGHTED SKY-COLOUR AMBIENT, SEPARATE FROM THE SPECULAR LOBE, IS ABSENT - and absent is the answer the
parent wanted, because it is the second knob. This file adds it as a probe variant and measures whether it buys level
without buying bright pixels:

    col += skyGrad(normalize(vec3(r.x, max(r.y,.05), r.z))) * fres * A

The GRADIENT ONLY - skyGrad, not sky() - so it carries the sky's colour and none of the sun's core or halo. That is the
shape the band needs: smooth, sub-threshold, and with an authority set by A rather than by a scale bounded by 0.16.

The 0.70 reflection sweep runs in the same session because it is cheap and may close both statistics on its own.

    python3 tests/skyambient.py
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
BODY = 'vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;'
COL = 'col=mix(body,refl,fres);'
AMB = ('col=mix(body,refl,fres);col+=skyGrad(normalize(vec3(r.x,max(r.y,.05),r.z)))*fres*%.3f;')


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    # the shipped shader must still be the shape this file assumes
    P.keep(base, COL, 'the mix that builds the water colour')
    builds = {'ship': base}

    f70 = P.sub(base, FRES, 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*0.700;', 'fres 0.70')
    f70b = P.sub(f70, BODY, BODY.replace('*0.16;', '*0.45;'), 'body 0.45')
    builds['fres x0.70, body 0.45'] = f70b

    f50 = P.sub(base, FRES, 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*0.500;', 'fres 0.50')
    for a in (0.5, 1.5, 3.0):
        builds['fres x0.50, ambient %.1f' % a] = P.sub(f50, COL, AMB % a, 'sky ambient %.1f' % a)
    builds['fres x0.50, ambient 1.5, body 0.45'] = P.sub(
        P.sub(f50, BODY, BODY.replace('*0.16;', '*0.45;'), 'body 0.45'), COL, AMB % 1.5, 'sky ambient 1.5')

    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/skyambient-cache.npz'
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

    print('\nSHARE AND LEVEL PER BAND against the reference. The question: does the ambient raise the level in bands 2')
    print('and 3 while leaving the share where the reflection weight put it?')
    print('  build                                ' + ''.join('  b%d share/ratio/level' % (i + 1) for i in range(5)))
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells = []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            cells.append('%6.4f/%5.1fx/%4.2f' % (sh, sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        print('  %-34s %s' % (k, ''.join('  ' + c for c in cells)))
    print('  %-34s %s' % ('reference', ''.join('  %6.4f/    - /1.00' % rsh[i] for i in range(5))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
