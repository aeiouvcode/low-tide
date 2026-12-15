"""skylevel: is the last 0.3 of band 1's ratio in the sky's own gradient level, or in what the gradient is multiplied by?

FROM tests/grad-weight.txt. Band 1 plateaus at 1.34 to 1.40 times the reference however far the reflection gradient's
weight or its tint is pushed, while the floor with the reflection switched off is 1.04. So about 0.3 of the ratio is in
neither. Two candidates, and they separate in one arm:

  C1 THE SKY'S OWN GRADIENT LEVEL - the reflection has been faithfully reporting a sky that is too bright;
  C2 THE MULTIPLIER - the Fresnel term times the distance fade.

THIS FILE TESTS C1 ALONE: the sky's gradient is scaled, and the reflection's weight and tint are left exactly as shipped.
Nothing else is touched.

PREDICTION, with a falsifier that separates the two candidates rather than testing against the null:
  - C1 IS CONFIRMED IF band 1's share falls with the sky's level, at a rate that would explain 0.3 of the ratio: a
    15 per cent sky cut should take band 1 from 1.79 toward about 1.6 or lower.
  - C2 IS CONFIRMED IF band 1's share stays within 5 per cent of the shipped row at every sky level tried - the gradient
    would then be a multiplier's problem, not a level's.
  - BOTH CAN FAIL: if band 1 moves only slightly and the far-water-to-sky ratio collapses, the sky's level is not the
    0.3 either and the multiplier is the only candidate left.

    python3 tests/skylevel.py
"""
import json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp, capture, fogshare as F, patchlib as P, seaderive as SD, banddist as BD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, R0 = F.W, F.H, F.R0
THR = 0.25
EDGES, WATER = BD.EDGES, BD.WATER
GRAD = '  return mix(zn,hz*glowAz,g);'
LEVELS = [1.0, 0.85, 0.70, 0.55]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, GRAD, 'the sky gradient return')
    builds = {}
    for lv in LEVELS:
        if lv == 1.0:
            builds['sky x%.2f (shipped)' % lv] = base
        else:
            builds['sky x%.2f' % lv] = P.sub(
                base, GRAD, '  return mix(zn,hz*glowAz,g)*%.3f;' % lv, 'sky level %.2f' % lv)
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/skylevel-cache.npz'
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
    sr0 = int(round(BD.REF_HZ - BD.REF_FPX * math.tan(math.radians(2.0))))
    sr1 = int(round(BD.REF_HZ - BD.REF_FPX * math.tan(math.radians(0.35))))
    ref_ratio = rmn[0] / float(np.median(Lref[sr0:sr1]))

    print('\n  reference: band 1 share %.5f, mean %.5f, far/sky %.3f' % (rsh[0], rmn[0], ref_ratio))
    print('\n  build                  band 1 share  ratio   band 1 mean  ratio   sky      far/sky   band 2 ratio')
    s0 = None
    for k in builds:
        Lfull = SD.lum(SD.lin(R[k]))
        L = Lfull[WATER]
        b1 = L[EDGES[0] - R0 - WATER.start:EDGES[1] - R0 - WATER.start]
        b2 = L[EDGES[1] - R0 - WATER.start:EDGES[2] - R0 - WATER.start]
        sky = float(np.median(Lfull[368 - R0:389 - R0]))
        sh = float((b1 > THR).mean()); mn = float(b1.mean())
        if s0 is None:
            s0 = sh
        print('  %-22s %8.5f   %5.2fx   %8.5f  %5.2fx   %7.5f  %6.3f    %5.2fx  (%+5.1f%% share)'
              % (k, sh, sh / rsh[0], mn, mn / rmn[0], sky, mn / sky, float((b2 > THR).mean()) / rsh[1],
                 100 * (sh - s0) / s0))
    print('\n  C1 is confirmed if the share falls with the sky level and the fall is large enough to explain 0.3 of the')
    print('  ratio; C2 if the share stays within 5 per cent at every level.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
