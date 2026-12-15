"""farfield: what moves the bright SHARE in bands 1 to 3, now that the sea is pinned by band 5.

WHY. tests/band-distribution.txt showed bands 2 and 3 carrying 5.8 to 22.6 times the reference's bright share at every
sea amplitude, and getting worse as the sea calms, so the excess there is not the glints - it is what remains above the
threshold when the glints are gone: the smooth reflection. This file turns the reflection term down and measures where
the share lands, and what it costs in level, because the level is already inside 1.5 times the reference's in those
bands and a fix that pays for the share with the level is not a fix.

THE KNOB. The Fresnel reflection weight, scaled by one factor: the reflection is the term that puts sky light on the
water between the glints, and the fog is fitted rather than removed because clear air is not vacuum.

    python3 tests/farfield.py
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
SCALES = [0.70, 0.50, 0.35, 0.20]


def main():
    src = open(os.path.join(ROOT, 'shader.js')).read()
    vert = src.split('const vertex=`', 1)[1].split('`;', 1)[0]
    base = src.split('const fragment=`', 1)[1].split('`;', 1)[0]
    builds = {'ship': base}
    for s in SCALES:
        # an EXPLICIT literal: a replacement built by transforming the anchor can be a silent no-op, which is exactly
        # what the first run of this file did - the anchor says '.98*', not '0.98*', so the inner replace changed
        # nothing and four builds rendered as one. patchlib now refuses a replacement that leaves the text unchanged.
        new = 'float fres=(.02+.98*pow(1.-max(dot(-rd,n),0.),5.))*%.3f;' % s
        builds['fres x%.2f' % s] = P.sub(base, FRES, new, 'fresnel scale')

    print('POSITIVE CONTROL: %s' % ', '.join('%s %s' % (k, h) for k, h in P.distinct(builds).items()))

    def go(s):
        s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.6)
        s.evaluate(capture.STRIP_JS % {'CELL': capture.CELL, 'NCELL': capture.NCELL,
                                       'BITS': json.dumps([0] * capture.NCELL)})
        return {k: SD.render(s, vert, v) for k, v in builds.items()}

    cache = '/tmp/farfield-cache.npz'
    if os.path.exists(cache):
        z = np.load(cache)
        R = {k: z[k] for k in z.files}
    else:
        R = cdp.with_session(W, H, 3, go)
        np.savez(cache, **R)

    # reference shares and band means at our pixel width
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

    print('THE FAR FIELD. Bright share per band and the band mean against the reference, one instrument.')
    print('  reference shares: %s' % '  '.join('%6.4f' % v for v in rsh))
    print('  reference means : %s' % '  '.join('%6.4f' % v for v in rmn))
    print('\n  build          ' + ''.join('  b%d share/ratio/level' % (i + 1) for i in range(5)))
    for k in builds:
        L = SD.lum(SD.lin(R[k]))[WATER]
        cells = []
        for i in range(5):
            Lb = L[EDGES[i] - R0 - WATER.start:EDGES[i + 1] - R0 - WATER.start]
            sh = float((Lb > THR).mean()); mn = float(Lb.mean())
            cells.append('%6.4f/%5.1fx/%4.2f' % (sh, sh / rsh[i] if rsh[i] > 0 else float('nan'), mn / rmn[i]))
        print('  %-14s %s' % (k, ''.join('  ' + c for c in cells)))
    print('\n  THE TARGET: bands 1 to 3 inside about 1.5 times the reference\'s share, with the level no worse than')
    print('  the 1.5 to 1.6 times it already carries. Nothing here is chosen: this is the sweep that says whether the')
    print('  reflection weight is the right knob for the mid and far field at all.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
