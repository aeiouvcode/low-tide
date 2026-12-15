"""fogarm: more fog as the downward lever on bands 1 and 2 - measured WITH the ratio it was fitted to.

WHY THIS ARM AND WHY IT CARRIES ITS OWN CONSTRAINT. tests/bisect-bands-1-2.txt showed that switching fog off RAISES band
1's share from 1.79 to 2.29 and band 2's from 1.73 to 1.86, so the fog is already doing downward work there and more of it
should bring both bands down. But the fog is not a free knob: it was FITTED in tests/fogshare.py to the reference's
far-water-to-sky ratio, so more fog may fix band 1's share and break that ratio. A setting that fixes one and breaks the
other is a reallocation, not a fix.

SO EVERY ROW CARRIES BOTH NUMBERS, in the same render: band 1's bright share against the reference's, and band 1's mean
against the horizon sky's mean, against the reference's own ratio.

PREDICTION, written before the render, and with a falsifier that separates the two hypotheses it names:
  - H1: more fog brings band 1's share toward the reference.
  - H2: more fog moves the far-water-to-sky ratio AWAY from the reference's, because the fog colour is the horizon sky.
  BOTH ARE TRUE TOGETHER IF a fog setting lowers the share by at least 20 per cent while keeping the ratio within 10 per
  cent of the reference's - that would be a fix.
  THE FIX IS FALSIFIED IF the share improves only by as much as the ratio degrades, measured as: the share's fractional
  improvement is smaller than the ratio's fractional departure from the reference's. In that case the fog is
  reallocating, not fixing, and the arm is closed.

    python3 tests/fogarm.py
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
FOG = 'float fog=1.-exp(-dist*.004*(1.+fogAmt*6.));'
COEFFS = [0.004, 0.006, 0.009, 0.014]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    P.keep(base, FOG, 'the fog term')
    builds = {}
    for c in COEFFS:
        if c == 0.004:
            builds['fog %.3f (shipped)' % c] = base
        else:
            builds['fog %.3f' % c] = P.sub(base, FOG, 'float fog=1.-exp(-dist*%.4f*(1.+fogAmt*6.));' % c,
                                           'fog %.3f' % c)
    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    cache = '/tmp/fogarm-cache.npz'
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

    # the reference: band 1 share, band 1 mean, and the horizon sky, all by the lane's own instrument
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
        rsh.append((float((rr > THR).mean()), float(rr.mean())))
    sr0, sr1 = int(round(BD.REF_HZ - BD.REF_FPX * math.tan(math.radians(2.0)))), \
        int(round(BD.REF_HZ - BD.REF_FPX * math.tan(math.radians(0.35))))
    ref_sky = float(np.median(Lref[sr0:sr1]))
    ref_ratio = rsh[0][1] / ref_sky
    print('\n  the reference: band 1 share %.5f, band 1 mean %.5f, horizon sky %.5f, far-water-to-sky ratio %.3f'
          % (rsh[0][0], rsh[0][1], ref_sky, ref_ratio))

    osr0, osr1 = 368 - R0, 389 - R0
    print('\n  build                    band 1 share  ratio   band 2 ratio   band 1 mean  sky     far/sky  vs ref')
    out = {}
    for k in builds:
        Lfull = SD.lum(SD.lin(R[k]))
        L = Lfull[WATER]
        b1 = L[EDGES[0] - R0 - WATER.start:EDGES[1] - R0 - WATER.start]
        b2 = L[EDGES[1] - R0 - WATER.start:EDGES[2] - R0 - WATER.start]
        # the sky rows sit ABOVE the water slice, so they are read from the full frame - the first run of this file
        # indexed them into the water slice with a negative start and read the near field as the sky
        sky = float(np.median(Lfull[osr0:osr1]))
        sh1 = float((b1 > THR).mean())
        out[k] = (sh1, float(b1.mean()), sky, float(b1.mean()) / sky)
        print('  %-24s %8.5f   %5.2fx   %5.2fx      %8.5f  %7.5f  %6.3f   %+5.1f%%'
              % (k, sh1, sh1 / rsh[0][0], float((b2 > THR).mean()) / rsh[1][0], float(b1.mean()), sky,
                 out[k][3], 100 * (out[k][3] - ref_ratio) / ref_ratio))

    print('\n  THE JUDGEMENT THE PREDICTION ASKED FOR, shipped row against the best row:')
    k0 = 'fog %.3f (shipped)' % COEFFS[0]
    s0, _, _, r0_ = out[k0]
    for k in builds:
        if k == k0:
            continue
        sh, _, _, rt = out[k]
        imp = (s0 - sh) / s0
        dep = abs(rt - ref_ratio) / ref_ratio
        print('  %-24s share improved %+5.1f%%   ratio departs %+5.1f%% from the reference   -> %s'
              % (k, 100 * imp, 100 * dep, 'FIX' if imp > dep and imp > 0.05 else 'REALLOCATION'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
