"""bisect12: bands 1 and 2 are the worst remaining and they barely moved under the two knobs that fixed band 4.

WHAT THE TABLES ALREADY SAY. Across the whole peak sweep band 1 moved 1.82 to 1.57 times the reference and band 2 1.70 to
1.66, while band 4 moved 5.56 to 1.38. So either a third term drives them or they are not the same kind of measurement.

WHAT THIS FILE DOES: the bisect, watching the SHARE and not the mean, one term at a time, on the SHIPPED build. The ocean
lane spent hours eliminating terms against a metric that could not see the thing it was chasing; the share is the metric
here because the share is the defect.

TERMS ALREADY ELIMINATED ON THE SHARE, from tests/band-4.txt: the rake (band 1 unmoved at 1.8, band 2 at 1.7), the
near-field ambient (1.8, 1.5) and the foam trail (1.8, 1.7). What is left is what this file switches off.

PREDICTION, written before the render: band 1 and band 2 are carried by the REFLECTION, and specifically by the SUN'S
HALO inside sky() rather than by the sky gradient - at 34 metres the reflection is at full weight, the sun sits inside the
reflected direction's halo, and the halo is sunCol-coloured at three times the sky's own brightness. FALSIFIED IF
replacing the reflection with the gradient alone leaves band 1 within 10 per cent of where it is, which would put the
share in the gradient or in a term not yet switched off.

    python3 tests/bisect12.py
"""
import json, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD, banddist as BD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
THR = 0.25
EDGES, WATER = BD.EDGES, BD.WATER
REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
SPEC = 'col+=sunCol*spec*bandBump*(1.-cloudCov*.5);'
BUMP = 'float bandBump=mix(1.,4.5,smoothstep(16.,22.,dist)*smoothstep(40.,30.,dist));'
FOG = 'float fog=1.-exp(-dist*.004*(1.+fogAmt*6.));'
BODY = 'vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;'
SSS = 'body+=mix(sunCol,vec3(.05,.35,.3),.55)*sss*.3*(1.-nightF*.6);'
FOAM = 'col=mix(col,foamCol,foam*.8);'


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    for a in (REFL, SPEC, BUMP, FOG, BODY, SSS, FOAM):
        P.keep(base, a, a[:40])
    builds = {
        'ship': base,
        'reflection off': P.sub(base, REFL, 'vec3 refl=vec3(0.);', 'reflection off'),
        'reflection: gradient only': P.sub(base, REFL, 'vec3 refl=skyGrad(r)*mix(1.,.72,smoothstep(24.,7.,dist));',
                                           'no sun halo in the reflection'),
        'specular off': P.sub(base, SPEC, 'col+=vec3(0.);', 'specular off'),
        'bump off': P.sub(base, BUMP, 'float bandBump=1.;', 'bump off'),
        'fog off': P.sub(base, FOG, 'float fog=0.;', 'fog off'),
        'body off': P.sub(base, BODY, 'vec3 body=vec3(0.);', 'body off'),
        'sss off': P.sub(base, SSS, 'body+=vec3(0.);', 'sss off'),
        'foam off': P.sub(base, FOAM, 'col=col;', 'foam off'),
    }
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/bisect12-cache.npz'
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
    rsh = []
    for i in range(5):
        a0 = float(BD.our_angle(np.array([float(EDGES[i])]))[0])
        a1 = float(BD.our_angle(np.array([float(EDGES[i + 1])]))[0])
        r0, r1 = BD.ref_rows(a0, a1)
        crop = Lref[r0:r1, c0:c1].astype(np.float32)
        nh = max(2, int(round((r1 - r0) * 412.0 / (c1 - c0))))
        rr = np.asarray(Image.fromarray(crop, mode='F').resize((412, nh), Image.LANCZOS), dtype=np.float64)
        rsh.append(float((rr > THR).mean()))

    print('\nTHE BISECT ON THE SHARE. Ratio to the reference with one term switched off at a time:')
    print('  build                       band 1   band 2   band 3   band 4   band 1 change')
    base_sh = None
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells = []
        for i in range(4):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            cells.append(float((Lb > THR).mean()) / rsh[i])
        if base_sh is None:
            base_sh = cells
        print('  %-26s %6.2fx  %6.2fx  %6.2fx  %6.2fx      %+6.1f%%'
              % (k, cells[0], cells[1], cells[2], cells[3], 100 * (cells[0] - base_sh[0]) / base_sh[0]))
    print('\n  anything within about 10 per cent of the shipped row is not carrying that band.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
