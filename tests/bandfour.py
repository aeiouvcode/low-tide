"""bandfour: the structural read of band 4 before any render, then one measurement that tests it.

BAND 4 is 12.22 to 15.97 degrees below the horizon. With camH 2.2 and waveAmp .28*1.472, the eye sits at ro.y = 2.70,
so the band spans distances of about 2.70/tan(15.97) = 9.4 m to 2.70/tan(12.22) = 12.5 m.

WHAT CONTRIBUTES AT 9.4 TO 12.5 m, read off the shader and its distance gates:

  term                          gate at this distance                         live?
  refl = sky(r,rough)*fade      fade mix(1,.72,smoothstep(24,7,dist)) ~0.78    yes, 22 per cent down
  body * 0.16                   none                                          yes, but weak
  sss                           smoothstep(6,22,dist) ~0.12-0.25              marginal
  spec (sharp, exponent 4000)   bandBump 1 (its gates are 16-22 m and 30-40)   yes
  foam trail                    smoothstep(4,14,dist) ~0.5-0.85               YES
  ambient constant              smoothstep(60,4,dist) ~0.87-0.93              YES, near full
  RAKE                          rake=smoothstep(60,3,dist) ~0.87-0.93         YES, near full
  fog                           1-exp(-dist*.0078) ~7 per cent                small

THE PREDICTION, stated before the render: band 4's bright share is carried by the two terms that are near full strength
HERE and decay in the far bands - THE RAKE and THE AMBIENT CONSTANT - and by the foam trail, none of which is the
reflection. The rake is the largest: it adds sunCol * clamp(sl,-.35,.35) * (0.24+0.26*offPath) * rake, and sunCol at
dusk is (1.6, .67, .24), so it can add up to about 0.28 in linear light on its own - more than the 0.25 threshold, before
any reflection is counted. FALSIFIED IF switching the rake off leaves band 4's share near 4.6 times the reference.

    python3 tests/bandfour.py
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
RAKE = 'col+=sunCol*clamp(sl,-.35,.35)*(0.24+0.26*offPath)*rake*(1.-nightF*.7)*(1.-cloudCov*.45);'
AMB2 = 'col+=vec3(.020,.028,.033)*(.55+.45*n.y)*smoothstep(60.,4.,dist)*(1.-nightF*.45);'
TRAIL = 'float trail=crestF(tp)*smoothstep(.45,.85,fbm(tp*vec2(1.1,.3)+vec2(0.,t*.3)))*smoothstep(4.,14.,dist);'


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, RAKE, 'the rake term')
    P.keep(base, AMB2, 'the near-field ambient')
    P.keep(base, TRAIL, 'the foam trail')
    builds = {
        'ship': base,
        'rake off': P.sub(base, RAKE, 'col+=vec3(0.);', 'rake off'),
        'ambient off': P.sub(base, AMB2, 'col+=vec3(0.);', 'ambient off'),
        'trail off': P.sub(base, TRAIL, 'float trail=0.;', 'trail off'),
        'rake + ambient off': P.sub(P.sub(base, RAKE, 'col+=vec3(0.);', 'rake off'),
                                    AMB2, 'col+=vec3(0.);', 'ambient off'),
    }
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/bandfour-cache.npz'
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

    print('\nBAND 4, 12.22 to 15.97 degrees, about 9.4 to 12.5 m. Bright share and band mean against the reference,')
    print('per band, with the term switched off in each row:')
    print('  build                ' + ''.join('  b%d share/ratio/level' % (i + 1) for i in range(5)))
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells = []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            cells.append('%6.4f/%5.1fx/%4.2f' % (sh, sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        print('  %-20s %s' % (k, ''.join('  ' + c for c in cells)))
    print('  %-20s %s' % ('reference', ''.join('  %6.4f/    - /1.00' % rsh[i] for i in range(5))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
