"""gradweight: is the far field's excess the reflection gradient's WEIGHT or its COLOUR?

WHY. tests/bisect-bands-1-2.txt: band 1 is the reflection's sky gradient - reflection off takes it to 1.04x the
reference, and of the 0.75 of ratio the reflection contributes, the gradient accounts for 0.63 and the sun's halo 0.12.
tests/fog-arm.txt: our far water carries too much light on the MEAN (+17.6 per cent against the sky) as well as on the
share (1.79 times), and fog adds light rather than removing it.

TWO HYPOTHESES, and the falsifier separates them instead of testing against the null:
  H1 THE WEIGHT: the gradient is at nearly full Fresnel in the far field because the view is grazing, and that weight is
     what is too high. Tested by scaling the gradient's weight in the reflection only, leaving the sun's terms at full.
  H2 THE COLOUR: the weight is right and the gradient is too warm, so it lands the far water higher in luminance for the
     same light. Tested by tinting the gradient's red channel down to the reference's own sky R/B, at full weight.
  H1 IS CONFIRMED IF scaling the weight moves band 1's share AND its mean toward the reference together, at a weight
  that leaves the far-water-to-sky ratio closer to the reference's 0.396 than the shipped 0.466.
  H2 IS CONFIRMED IF the tint alone moves the share toward the reference at full weight, with the mean essentially
  unchanged - the same share with less luminance is a hue effect, not a light effect.
  BOTH CAN FAIL, in which case the far field's excess is in neither the weight nor the colour of the gradient and the next
  place to look is what the gradient is being multiplied by.

    python3 tests/gradweight.py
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
REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
WEIGHTS = [0.75, 0.50, 0.25]
TINT = 3.881 / 16.648      # the reference's sky linear R/B over ours, measured in tests/sky-arm.txt


def grad(fa, w, tint=False):
    g = 'skyGrad(r)' if not tint else 'skyGrad(r)*vec3(%.4f,1.,1.)' % TINT
    new = ('vec3 refl=(%s*%.3f+(sky(r,rough)-skyGrad(r)))*mix(1.,.72,smoothstep(24.,7.,dist));' % (g, w)
           if not tint else
           'vec3 refl=(%s*%.3f+(sky(r,rough)-skyGrad(r)))*mix(1.,.72,smoothstep(24.,7.,dist));' % (g, w))
    return P.sub(fa, REFL, new, 'gradient weight %.2f tint %s' % (w, tint))


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, REFL, 'the reflection')
    builds = {'ship': base}
    for w in WEIGHTS:
        builds['weight %.2f' % w] = grad(base, w)
    builds['tint only (H2)'] = grad(base, 1.0, tint=True)
    builds['weight 0.50 + tint'] = grad(base, 0.50, tint=True)
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/gradweight-cache.npz'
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

    print('\n  build                 band 1 share  ratio   band 1 mean  ratio   far/sky   vs ref    band 2 ratio')
    for k in builds:
        Lfull = SD.lum(SD.lin(R[k]))
        L = Lfull[WATER]
        b1 = L[EDGES[0] - R0 - WATER.start:EDGES[1] - R0 - WATER.start]
        b2 = L[EDGES[1] - R0 - WATER.start:EDGES[2] - R0 - WATER.start]
        sky = float(np.median(Lfull[368 - R0:389 - R0]))
        sh = float((b1 > THR).mean()); mn = float(b1.mean())
        print('  %-20s %8.5f   %5.2fx   %8.5f  %5.2fx    %6.3f   %+6.1f%%     %5.2fx'
              % (k, sh, sh / rsh[0], mn, mn / rmn[0], mn / sky, 100 * (mn / sky - ref_ratio) / ref_ratio,
                 float((b2 > THR).mean()) / rsh[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
